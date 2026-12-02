#!/usr/bin/env python3
"""Overlay the parent-owned Now Bar patch on the exact installed audio candidate."""

import argparse
import difflib
import hashlib
import json
from pathlib import Path
import re
import zipfile

from patch_systemui import SOUND_CLASS, replace_stored_dex, support

ROOT = Path(__file__).resolve().parent
BASE_SHA256 = "7c0c7165b7d4662562ce288fc384bcaec29b13b101fe5f94b6991bd40993d45e"
METHOD = re.compile(r"^\.method (.+?)\n.*?^\.end method$", re.M | re.S)


def descriptor(text):
    matches = re.findall(r"^\.class [^\n]*? (L[^\s;]+;)[ \t]*$", text, re.M)
    if len(matches) != 1:
        raise ValueError("Expected exactly one class descriptor")
    return matches[0]


def methods(text):
    result = support.normalized_methods(text)
    if len(METHOD.findall(text)) != len(result):
        raise ValueError("Duplicate method signatures")
    return result


def without_payload_alignment_nop(body):
    """Remove only the proven single, unreachable array-data alignment nop."""
    matches = list(re.finditer(
        r"^goto/16 :[A-Za-z_][A-Za-z_0-9]*\n(?P<padding>nop\n)"
        r"(?P<payload>:[A-Za-z_][A-Za-z_0-9]*)\n\.array-data 4$", body, re.M))
    if len(matches) != 1:
        return body
    match = matches[0]
    label = match.group("payload")
    token = re.compile(r"(?<![A-Za-z_0-9$/;])" + re.escape(label) + r"(?![A-Za-z_0-9])")
    uses = [line for line in body.splitlines() if token.search(line)]
    # Conservatively retain the nop for any other occurrence, even in a string.
    # The payload must have one declaration and exactly one data-only reference.
    if (len(uses) != 2 or uses.count(label) != 1
            or sum(bool(re.fullmatch(r"fill-array-data [vp][0-9]+, " + re.escape(label), line))
                   for line in uses) != 1):
        return body
    return body[:match.start("padding")] + body[match.end("padding"):]


def intended_methods_match(actual, intended):
    """Allow one guarded padding line per differing method, only at final comparison."""
    actual_methods, intended_methods = methods(actual), methods(intended)
    if actual_methods.keys() != intended_methods.keys():
        return False
    for signature, body in actual_methods.items():
        expected = intended_methods[signature]
        if (body != expected and without_payload_alignment_nop(body) != expected
                and without_payload_alignment_nop(expected) != body):
            return False
    return True


def structure(text):
    """Compare headers and complete field blocks, independent of field order."""
    lines = [line.strip() for line in METHOD.sub("", text).splitlines()
             if line.strip() and not line.lstrip().startswith("#")]
    header, fields = [], {}
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith((".method ", ".end method")):
            raise ValueError("Unrecognized method boundary")
        i += 1
        if not line.startswith(".field "):
            header.append(line)
            continue
        block = [line]
        if i < len(lines) and (lines[i].startswith(".annotation ")
                               or lines[i] == ".end field"):
            while i < len(lines) and lines[i] != ".end field":
                block.append(lines[i])
                i += 1
            if i == len(lines):
                raise ValueError("Unterminated field annotation")
            block.append(lines[i])
            i += 1
        if line in fields:
            raise ValueError("Duplicate field declaration")
        fields[line] = tuple(block)
    return tuple(header), fields


def whitelist(value, label):
    if (not isinstance(value, list)
            or any(not isinstance(item, str) or not item for item in value)
            or len(value) != len(set(value))):
        raise ValueError(f"Invalid {label} whitelist")
    return set(value)


def verify_class(original, candidate, method_spec, added_fields, name):
    old, new = methods(original), methods(candidate)
    modified = {signature for signature in old if old[signature] != new.get(signature)}
    added = set(new) - set(old)
    if (set(old) - set(new) or modified != set(method_spec["modified"])
            or added != set(method_spec["added"])):
        raise ValueError(f"Unexpected method changes: {name}")
    old_header, old_fields = structure(original)
    new_header, new_fields = structure(candidate)
    for field in added_fields:
        if field in old_fields or new_fields.pop(field, None) != (field,):
            raise ValueError(f"Unexpected added field or annotation: {name}: {field}")
    if old_header != new_header or old_fields != new_fields:
        raise ValueError(f"Unexpected non-method structure changes: {name}")


def validate_spec(originals, spec):
    if not isinstance(spec, dict) or set(spec) != {"classes", "methods", "added_fields"}:
        raise ValueError("Expected classes, methods and added_fields in patch specification")
    classes, method_specs, field_specs = (spec[key] for key in ("classes", "methods", "added_fields"))
    if (not isinstance(classes, dict) or not classes or not set(classes) <= set(originals)
            or SOUND_CLASS in classes):
        raise ValueError("Patch classes must be nonempty, known and exclude ChargingSound")
    if not isinstance(method_specs, dict) or set(method_specs) != set(classes):
        raise ValueError("Method whitelists must cover exactly the changed classes")
    if not isinstance(field_specs, dict) or not set(field_specs) <= set(classes):
        raise ValueError("Unknown class in added-field whitelists")
    for name, text in classes.items():
        if not isinstance(text, str) or not text or text == originals[name]:
            raise ValueError(f"Empty or unchanged patch class: {name}")
        if descriptor(text) != descriptor(originals[name]):
            raise ValueError(f"Class descriptor changed: {name}")
        method_spec = method_specs[name]
        if not isinstance(method_spec, dict) or set(method_spec) != {"modified", "added"}:
            raise ValueError(f"Invalid method specification: {name}")
        modified = whitelist(method_spec["modified"], "modified method")
        added = whitelist(method_spec["added"], "added method")
        fields = whitelist(field_specs.get(name, []), "added field")
        if modified & added or not (modified or added or fields):
            raise ValueError(f"Overlapping or empty change whitelist: {name}")
        if any(not field.startswith(".field ") or "\n" in field
               or "\r" in field or field != field.strip() for field in fields):
            raise ValueError(f"Expected exact field declaration lines: {name}")
        verify_class(originals[name], text, method_spec, fields, name)
    return classes, method_specs, {name: sorted(field_specs.get(name, [])) for name in classes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "output", "classpath-file", "work-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    source, output = args.input.resolve(), args.output.absolute()
    if output.exists() or output.is_symlink() or source == output.resolve():
        raise ValueError("Output must be new and distinct from the audio candidate")
    if hashlib.sha256(source.read_bytes()).hexdigest() != BASE_SHA256:
        raise ValueError("Expected the exact installed audio candidate SHA256")
    cp = args.classpath_file.read_text().strip()
    if not cp:
        raise ValueError("Empty build classpath")
    work = args.work_dir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    java = ["java", "-Xmx2g", "-cp", cp]
    base, overlay, final = [work / name for name in ("base.dex", "overlay.dex", "patched.dex")]
    before, selected, after = [work / name for name in ("original", "overlay", "verified")]
    with zipfile.ZipFile(source) as archive:
        if archive.namelist().count("classes3.dex") != 1:
            raise ValueError("Expected exactly one classes3.dex entry")
        base.write_bytes(archive.read("classes3.dex"))
    support.run(java + ["com.android.tools.smali.baksmali.Main", "disassemble", "-j", "2",
                        "-o", str(before), str(base)], work / "01-disassemble.log")
    old_hashes = support.file_hashes(before)
    originals = {name: (before / name).read_text() for name in sorted(old_hashes)}
    if SOUND_CLASS not in originals:
        raise ValueError("ChargingSound missing from input class inventory")
    from nowbar_patch import patch_classes
    classes, method_specs, field_specs = validate_spec(originals, patch_classes(dict(originals)))
    expected = [descriptor(classes[name]) for name in sorted(classes)]
    if len(set(expected)) != len(expected):
        raise ValueError("Duplicate overlay class descriptors")
    diff = []
    for name in sorted(classes):
        destination = selected / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(classes[name])
        diff.extend(difflib.unified_diff(
            originals[name].splitlines(True), classes[name].splitlines(True),
            fromfile="original/" + name, tofile="patched/" + name))
    (work / "nowbar.patch").write_text("".join(diff))
    support.run(java + ["com.android.tools.smali.smali.Main", "assemble", "-a", "28", "-j", "2",
                        "-o", str(overlay), str(selected)], work / "02-assemble.log")
    if not overlay.is_file():
        raise RuntimeError("Assembler produced no overlay")
    support.run(["javac", "-cp", cp, "-d", str(work), str(ROOT / "NowBarDexOverlay.java")],
                work / "03-javac.log")
    support.run(["java", "-Xmx2g", "-cp", cp + ":" + str(work), "NowBarDexOverlay",
                 str(base), str(overlay), str(final), *expected], work / "04-overlay.log")
    support.run(java + ["com.android.tools.smali.baksmali.Main", "disassemble", "-j", "2",
                        "-o", str(after), str(final)], work / "05-disassemble-verify.log")
    new_hashes = support.file_hashes(after)
    if old_hashes.keys() != new_hashes.keys():
        raise RuntimeError("Complete class inventory changed")
    changed = {name for name in old_hashes if old_hashes[name] != new_hashes[name]}
    if changed != set(classes):
        raise RuntimeError(f"Unexpected changed classes: {sorted(changed)}")
    for name in sorted(classes):
        actual = (after / name).read_text()
        verify_class(originals[name], actual, method_specs[name], field_specs[name], name)
        if not intended_methods_match(actual, classes[name]):
            raise RuntimeError(f"Final methods differ from intended patched text: {name}")
    if methods((after / SOUND_CLASS).read_text()) != methods(originals[SOUND_CLASS]):
        raise RuntimeError("ChargingSound normalized methods changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".building")
    with temporary.open("xb"):
        pass
    sig_hash = replace_stored_dex(source, temporary, final.read_bytes())
    if output.exists() or output.is_symlink():
        raise ValueError("Output appeared during build; refusing to overwrite it")
    temporary.replace(output)
    report = {
        "input_sha256": BASE_SHA256,
        "output_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "changed_apk_entries": ["classes3.dex"],
        "class_inventory_count": len(old_hashes),
        "preserved_class_count": len(old_hashes),
        "changed_classes": sorted(changed),
        "modified_methods": {name: sorted(method_specs[name]["modified"]) for name in sorted(classes)},
        "added_methods": {name: sorted(method_specs[name]["added"]) for name in sorted(classes)},
        "added_fields": {name: field_specs[name] for name in sorted(classes)},
        "preserved_audio": True,
        "original_signing_block_sha256": sig_hash,
        "signature_note": "Original signer metadata retained; modified content is NOT freshly signed",
        "runtime_tested": False,
    }
    (work / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
