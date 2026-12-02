#!/usr/bin/env python3
"""Bridge corrected AOSP wired-HV metadata to Samsung's basic fast-charge flag."""

import argparse
import difflib
import hashlib
import importlib.util
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
BASE_SHA256 = "d1f7631240697e43471d43a7837202bd0393ae6330d7e25b7893844850f078ab"
CALLBACK = "com/android/server/BatteryService$AospHealthCallback.smali"
HEALTH_CHANGED = "public healthInfoChanged(Landroid/hardware/health/HealthInfo;)V"
HELPER = "public static getXmsromWiredHighVoltage(Landroid/hardware/health/HealthInfo;)I"
support_path = ROOT.parent / "app-launch-policy/patch_services.py"
spec = importlib.util.spec_from_file_location("launch_build_support", support_path)
support = importlib.util.module_from_spec(spec)
spec.loader.exec_module(support)


def patch_callback(original):
    anchor = "    :cond_16\n    iput-object p1, v2, Lvendor/samsung/hardware/health/SehHealthInfo;->aospHealthInfo:Landroid/hardware/health/HealthInfo;\n"
    insertion = """
    # Reset the classification on every callback, including unplug and 5 V USB.
    invoke-static {p1}, Lcom/android/server/BatteryService$AospHealthCallback;->getXmsromWiredHighVoltage(Landroid/hardware/health/HealthInfo;)I
    move-result p0
    iput p0, v2, Lvendor/samsung/hardware/health/SehHealthInfo;->batteryHighVoltageCharger:I
"""
    if "getXmsromWiredHighVoltage" in original:
        raise ValueError("Callback already contains the bridge")
    return support.replace_once(original, anchor, anchor + insertion) + "\n" + (ROOT / "smali/high-voltage.smali").read_text()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "output", "classpath-file", "work-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve() or args.output.exists():
        raise ValueError("Output must be a new file distinct from the input")
    if hashlib.sha256(args.input.read_bytes()).hexdigest() != BASE_SHA256:
        raise ValueError("Expected the audited native launch-policy services.jar baseline")
    work = args.work_dir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    cp = args.classpath_file.read_text().strip()
    java = ["java", "-Xmx2g", "-cp", cp]
    base_dex, overlay_dex, final_dex = [work / n for n in ("base.dex", "overlay.dex", "patched.dex")]
    before, overlay, after = [work / n for n in ("original", "overlay", "verified")]
    with zipfile.ZipFile(args.input) as archive:
        base_dex.write_bytes(archive.read("classes.dex"))
    support.run(java + ["com.android.tools.smali.baksmali.Main", "disassemble", "-j", "2", "-o", str(before), str(base_dex)], work / "01-disassemble.log")
    original = (before / CALLBACK).read_text()
    patched = patch_callback(original)
    destination = overlay / CALLBACK
    destination.parent.mkdir(parents=True)
    destination.write_text(patched)
    (work / "callback.patch").write_text("".join(difflib.unified_diff(original.splitlines(True), patched.splitlines(True), fromfile="original/" + CALLBACK, tofile="patched/" + CALLBACK)))
    support.run(java + ["com.android.tools.smali.smali.Main", "assemble", "-a", "28", "-j", "2", "-o", str(overlay_dex), str(overlay)], work / "02-assemble.log")
    if not overlay_dex.is_file():
        raise RuntimeError("Assembler produced no overlay DEX")
    support.run(["javac", "-cp", cp, "-d", str(work), str(ROOT / "ChargeDexOverlay.java")], work / "03-javac.log")
    support.run(["java", "-Xmx2g", "-cp", cp + ":" + str(work), "ChargeDexOverlay", str(base_dex), str(overlay_dex), str(final_dex)], work / "04-overlay.log")
    support.run(java + ["com.android.tools.smali.baksmali.Main", "disassemble", "-j", "2", "-o", str(after), str(final_dex)], work / "05-disassemble-verify.log")
    old_hashes, new_hashes = support.file_hashes(before), support.file_hashes(after)
    if old_hashes.keys() != new_hashes.keys():
        raise RuntimeError("Class inventory changed")
    changed = {p for p in old_hashes if old_hashes[p] != new_hashes[p]}
    if changed != {CALLBACK}:
        raise RuntimeError(f"Unexpected class changes: {changed}")
    old_methods = support.normalized_methods(original)
    new_methods = support.normalized_methods((after / CALLBACK).read_text())
    modified = {k for k in old_methods if old_methods[k] != new_methods.get(k)}
    if modified != {HEALTH_CHANGED} or set(new_methods) - set(old_methods) != {HELPER}:
        raise RuntimeError("Unexpected method edits")
    expected = support.normalized_methods(patched)
    if expected != new_methods:
        raise RuntimeError("Assembled callback differs from intended code")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".building")
    with zipfile.ZipFile(args.input) as source, zipfile.ZipFile(temporary, "w") as target:
        target.comment = source.comment
        for info in source.infolist():
            target.writestr(info, final_dex.read_bytes() if info.filename == "classes.dex" else source.read(info.filename))
    with zipfile.ZipFile(args.input) as source, zipfile.ZipFile(temporary) as target:
        if source.namelist() != target.namelist() or target.testzip() is not None:
            raise RuntimeError("Archive inventory or CRC changed")
        changed_entries = [n for n in source.namelist() if source.read(n) != target.read(n)]
        if changed_entries != ["classes.dex"]:
            raise RuntimeError(f"Unexpected archive modifications: {changed_entries}")
        policy_dex = hashlib.sha256(target.read("classes2.dex")).hexdigest()
    temporary.replace(args.output)
    report = {
        "input_sha256": BASE_SHA256,
        "output_sha256": hashlib.sha256(args.output.read_bytes()).hexdigest(),
        "changed_jar_entries": changed_entries,
        "changed_classes": sorted(changed),
        "preserved_class_count": len(old_hashes),
        "untouched_methods_verified": True,
        "native_launch_policy_classes2_dex_sha256": policy_dex,
        "wired_high_voltage_threshold_microvolts": 6000000,
        "samsung_classification": "Basic high-voltage only (1); never fabricates super-fast enum 3/4/5",
        "runtime_tested": False,
    }
    (work / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
