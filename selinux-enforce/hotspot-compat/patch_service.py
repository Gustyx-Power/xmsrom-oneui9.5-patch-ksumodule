#!/usr/bin/env python3
"""Patch and audit the exact native semwifi JAR; all outputs must be new."""
import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
BASE_SHA = "532299da56c2bf307f1edde5a880aed4d8576166f95e3a0f52812baa00f6cd43"
EXPECTED_SHA = "ccf19611aed94dbe9469d29b7ce90babd0ac301db7c6c81d918138baf91f5753"
CLASS = "com/samsung/android/server/wifi/ap/SemWifiApConfigStore.smali"
DESCRIPTOR = "Lcom/samsung/android/server/wifi/ap/SemWifiApConfigStore;"
METHOD = r"^\.method public final getMacAddressLastDigits\(I\)Ljava/lang/String;\n.*?^\.end method"
METHOD_SHA = "d03ccc5e9e94b7edf5f2526846d21a0b264c80cb373af681552d1d1ec19c6526"
OLD = '''    :cond_84
    const-string p0, "SemWifiApConfigStore"

    const-string p1, "MAC read fail , generating random digits"

    invoke-static {p0, p1}, Landroid/util/Log;->e(Ljava/lang/String;Ljava/lang/String;)I

    const/4 p0, 0x0

    return-object p0'''
NEW = '''    :cond_84
    const-string v0, "SemWifiApConfigStore"

    const-string v1, "MAC read fail , generating random digits"

    invoke-static {v0, v1}, Landroid/util/Log;->e(Ljava/lang/String;Ljava/lang/String;)I

    const-wide/16 v0, 0x0

    invoke-virtual {p0, p1, v0, v1}, Lcom/samsung/android/server/wifi/ap/SemWifiApConfigStore;->getRandomDigits(IJ)Ljava/lang/String;

    move-result-object p0

    return-object p0'''


def default_values(text):
    # DEX serialization can omit trailing static zero/null initial values.
    return re.sub(r"(?m)^(\.field [^\n]+) = (?:false|null|0x0L)$", r"\1", text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "output", "work-dir", "classpath-file"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink() or args.work_dir.exists():
        raise ValueError("Output and work directory must be new")
    if hashlib.sha256(args.input.read_bytes()).hexdigest() != BASE_SHA:
        raise ValueError("Unsupported baseline; Quick Share variant is not supported by this candidate")
    cp = args.classpath_file.read_text().strip()
    if not cp:
        raise ValueError("Empty toolchain classpath")
    work = args.work_dir.absolute()
    work.mkdir(parents=True)
    commands = []

    def run(command, label):
        result = subprocess.run(command, capture_output=True, text=True, timeout=120)
        log = work / (label + ".log")
        log.write_text(result.stdout + result.stderr)
        commands.append({"command": command, "exit": result.returncode, "log": str(log)})
        if result.returncode:
            raise RuntimeError(f"{label} failed; inspect {log}")

    java = ["java", "-Xmx512m", "-cp", cp]
    with zipfile.ZipFile(args.input) as archive:
        assert len(archive.namelist()) == len(set(archive.namelist()))
        (work / "base.dex").write_bytes(archive.read("classes.dex"))
    run(java + ["com.android.tools.smali.baksmali.Main", "disassemble", "-j", "2", "-o", str(work / "before"), str(work / "base.dex")], "01-disassemble")
    before = {str(p.relative_to(work / "before")): p.read_text() for p in (work / "before").rglob("*.smali")}
    assert len(before) == 5077
    matches = re.findall(METHOD, before[CLASS], re.M | re.S)
    assert len(matches) == 1 and hashlib.sha256(matches[0].encode()).hexdigest() == METHOD_SHA
    original = matches[0]
    assert original.count(OLD) == 1
    candidate = original.replace(OLD, NEW)
    selected = work / "selected" / CLASS
    selected.parent.mkdir(parents=True)
    selected.write_text(before[CLASS].replace(original, candidate))
    (work / "method.patch").write_text("".join(difflib.unified_diff(original.splitlines(True), candidate.splitlines(True), fromfile="original-method", tofile="candidate-method")))
    run(java + ["com.android.tools.smali.smali.Main", "assemble", "-a", "28", "-j", "1", "-o", str(work / "overlay.dex"), str(work / "selected")], "02-assemble")
    # Reuse the existing audited inventory-preserving overlay. Its writer is
    # pinned to valid standalone DEX 039: smali 3.0.9's API-35 standalone output
    # advertises DEX 041 with an unusable container header in this environment.
    helper = (REPO / "charging-audio/NowBarDexOverlay.java").read_text()
    assert helper.count("new ImmutableDexFile(base.getOpcodes(), classes)") == 1
    helper = helper.replace("new ImmutableDexFile(base.getOpcodes(), classes)",
                            "new ImmutableDexFile(com.android.tools.smali.dexlib2.Opcodes.forApi(28), classes)")
    (work / "NowBarDexOverlay.java").write_text(helper)
    run(["javac", "-cp", cp, "-d", str(work), str(work / "NowBarDexOverlay.java")], "03-javac")
    run(["java", "-Xmx512m", "-cp", cp + os.pathsep + str(work), "NowBarDexOverlay", str(work / "base.dex"), str(work / "overlay.dex"), str(work / "patched.dex"), DESCRIPTOR], "04-overlay")
    run(java + ["com.android.tools.smali.baksmali.Main", "disassemble", "-j", "2", "-o", str(work / "after"), str(work / "patched.dex")], "05-verify")
    after = {str(p.relative_to(work / "after")): p.read_text() for p in (work / "after").rglob("*.smali")}
    assert before.keys() == after.keys()
    changed = [name for name in before if default_values(before[name]) != default_values(after[name])]
    assert changed == [CLASS]
    actual = re.findall(METHOD, after[CLASS], re.M | re.S)
    assert len(actual) == 1
    assert default_values(before[CLASS].replace(original, "TARGET_METHOD")) == default_values(after[CLASS].replace(actual[0], "TARGET_METHOD"))
    normalize_labels = lambda text: re.sub(r":(?:cond|goto)_[0-9a-f]+", ":BRANCH", text)
    assert normalize_labels(actual[0]) == normalize_labels(candidate)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.input) as src, zipfile.ZipFile(args.output, "x") as dst:
        dst.comment = src.comment
        for item in src.infolist():
            dst.writestr(item, (work / "patched.dex").read_bytes() if item.filename == "classes.dex" else src.read(item))
    with zipfile.ZipFile(args.input) as src, zipfile.ZipFile(args.output) as dst:
        assert src.namelist() == dst.namelist() and dst.testzip() is None
        assert [name for name in src.namelist() if src.read(name) != dst.read(name)] == ["classes.dex"]
    digest = hashlib.sha256(args.output.read_bytes()).hexdigest()
    assert digest == EXPECTED_SHA, "Candidate differs from the ART-tested artifact"
    report = {"input_sha256": BASE_SHA, "output_sha256": digest, "class_count": len(before),
              "changed_classes": changed, "changed_methods": ["getMacAddressLastDigits(I)Ljava/lang/String;"],
              "added_methods": [], "added_fields": [], "dex_version": "039",
              "serialization_changed_classes": [name for name in before if before[name] != after[name]],
              "serialization_note": "Trailing static default values may be implicit; all other class content checked",
              "commands": commands}
    (work / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: value for key, value in report.items() if key != "commands"}, indent=2))


if __name__ == "__main__":
    main()
