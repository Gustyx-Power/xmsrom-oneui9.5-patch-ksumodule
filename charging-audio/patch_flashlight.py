#!/usr/bin/env python3
"""Overlay the parent-owned flashlight patch on the exact combined SystemUI APK."""

import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import zipfile

from patch_nowbar import descriptor, intended_methods_match, methods, validate_spec, verify_class
from patch_systemui import SOUND_CLASS, replace_stored_dex, support

ROOT = Path(__file__).resolve().parent
BASE_SHA256 = "5fd32e6436aa26af5f4f455cd7d7d4047b4653349fc33c41b1679f4bf1ba896f"
BASE_DEX_SHA256 = "3abdb43795ce98f61da54c85556e9b3384b7e731914761796fd01b99ad7ca5fb"
CLASS_INVENTORY_COUNT = 16168
PRESERVED_NOWBAR_CLASSES = (
    "com/android/systemui/power/utils/ChargerAnimationUtils.smali",
    "com/android/systemui/power/view/ChargerNowBarView.smali",
    "com/android/systemui/power/view/ChargerCoverNowBarView.smali",
    "com/android/systemui/power/feature/charginganimation/ChargingAnimationController$start$3.smali",
)
PRESERVED_CLASSES = (SOUND_CLASS, *PRESERVED_NOWBAR_CLASSES)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "output", "classpath-file", "work-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()

    # 1. Require the exact combined APK/DEX and new build destinations.
    source, output = args.input.resolve(), args.output.absolute()
    if output.exists() or output.is_symlink() or source == output.resolve():
        raise ValueError("Output must be new and distinct from the combined candidate")
    if hashlib.sha256(source.read_bytes()).hexdigest() != BASE_SHA256:
        raise ValueError("Expected the exact combined audio/Now Bar candidate SHA256")
    cp = args.classpath_file.read_text().strip()
    if not cp:
        raise ValueError("Empty build classpath")
    work = args.work_dir.absolute()
    if work.exists() or work.is_symlink():
        raise ValueError("Work directory must be new")
    with zipfile.ZipFile(source) as archive:
        if archive.namelist().count("classes3.dex") != 1:
            raise ValueError("Expected exactly one classes3.dex entry")
        base_bytes = archive.read("classes3.dex")
    if hashlib.sha256(base_bytes).hexdigest() != BASE_DEX_SHA256:
        raise ValueError("Expected the exact combined classes3.dex SHA256")
    work.mkdir(parents=True, exist_ok=False)
    work = work.resolve()
    java = ["java", "-Xmx512m", "-cp", cp]
    base, overlay, final = [work / name for name in ("base.dex", "overlay.dex", "patched.dex")]
    before, selected, after = [work / name for name in ("original", "overlay", "verified")]
    base.write_bytes(base_bytes)

    # 2. Disassemble the complete baseline and validate the parent-owned patch contract.
    support.run(java + ["com.android.tools.smali.baksmali.Main", "disassemble", "-j", "1",
                        "-o", str(before), str(base)], work / "01-disassemble.log")
    old_hashes = support.file_hashes(before)
    if len(old_hashes) != CLASS_INVENTORY_COUNT:
        raise ValueError("Expected the complete 16168-class baseline inventory")
    originals = {name: (before / name).read_text() for name in sorted(old_hashes)}
    if not set(PRESERVED_CLASSES) <= set(originals):
        raise ValueError("ChargingSound or a preserved Now Bar class is missing")
    from flashlight_patch import patch_classes
    classes, method_specs, field_specs = validate_spec(originals, patch_classes(dict(originals)))
    if set(classes) & set(PRESERVED_CLASSES):
        raise ValueError("Flashlight patch must exclude ChargingSound and all prior Now Bar classes")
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
    (work / "flashlight.patch").write_text("".join(diff))

    # 3. Assemble only the selected classes and compile the existing overlay helper locally.
    support.run(java + ["com.android.tools.smali.smali.Main", "assemble", "-a", "28", "-j", "1",
                        "-o", str(overlay), str(selected)], work / "02-assemble.log")
    if not overlay.is_file():
        raise RuntimeError("Assembler produced no overlay")
    support.run(["javac", "-cp", cp, "-d", str(work), str(ROOT / "NowBarDexOverlay.java")],
                work / "03-javac.log")
    support.run(["java", "-Xmx512m", "-cp", cp + os.pathsep + str(work), "NowBarDexOverlay",
                 str(base), str(overlay), str(final), *expected], work / "04-overlay.log")

    # 4. Verify the full inventory, exact change whitelists and preserved features.
    support.run(java + ["com.android.tools.smali.baksmali.Main", "disassemble", "-j", "1",
                        "-o", str(after), str(final)], work / "05-disassemble-verify.log")
    new_hashes = support.file_hashes(after)
    if len(new_hashes) != CLASS_INVENTORY_COUNT or old_hashes.keys() != new_hashes.keys():
        raise RuntimeError("Complete class inventory changed")
    changed = {name for name in old_hashes if old_hashes[name] != new_hashes[name]}
    if changed != set(classes):
        raise RuntimeError(f"Unexpected changed classes: {sorted(changed)}")
    for name in sorted(classes):
        actual = (after / name).read_text()
        verify_class(originals[name], actual, method_specs[name], field_specs[name], name)
        if not intended_methods_match(actual, classes[name]):
            raise RuntimeError(f"Final methods differ from intended patched text: {name}")
    for name in PRESERVED_CLASSES:
        if old_hashes[name] != new_hashes[name]:
            raise RuntimeError(f"Preserved class file changed: {name}")
        if methods((after / name).read_text()) != methods(originals[name]):
            raise RuntimeError(f"Preserved class methods changed: {name}")

    # 5. Reuse the byte-preserving APK splice and publish without overwriting any output.
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".building")
    with temporary.open("xb"):
        pass
    final_bytes = final.read_bytes()
    sig_hash = replace_stored_dex(source, temporary, final_bytes)
    os.link(temporary, output)
    temporary.unlink()
    report = {
        "input_sha256": BASE_SHA256,
        "input_classes3_sha256": BASE_DEX_SHA256,
        "output_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "output_classes3_sha256": hashlib.sha256(final_bytes).hexdigest(),
        "changed_apk_entries": ["classes3.dex"],
        "class_inventory_count": len(old_hashes),
        "preserved_class_count": len(old_hashes),
        "changed_classes": sorted(changed),
        "modified_methods": {name: sorted(method_specs[name]["modified"]) for name in sorted(classes)},
        "added_methods": {name: sorted(method_specs[name]["added"]) for name in sorted(classes)},
        "added_fields": {name: field_specs[name] for name in sorted(classes)},
        "preserved_audio": True,
        "preserved_nowbar": True,
        "preserved_classpaths": sorted(PRESERVED_CLASSES),
        "original_signing_block_sha256": sig_hash,
        "signature_note": "Original signer metadata retained; modified content is NOT freshly signed",
        "runtime_tested": False,
    }
    (work / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
