#!/usr/bin/env python3
"""Prepare the source maximum helper and fixture harness for a separate ART run."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys


TESTS = Path(__file__).resolve().parent
SOURCE = TESTS.parent / "smali" / "flashlight-compat.smali"
HARNESS = TESTS / "FlashlightMaximumHarness.java"
SIGNATURE = (
    b"getXmsromTorchStrengthMaximum("
    b"Landroid/hardware/camera2/CameraManager;Ljava/lang/String;)I"
)
ART_COMMAND = (
    "CLASSPATH=/data/local/tmp/flashlight-maximum/harness.dex "
    "/system/bin/app_process /system/bin FlashlightMaximumHarness "
    "/data/local/tmp/flashlight-maximum/maximum.dex"
)


def extract_helper(source):
    pattern = (
        rb"^\.method[ \t]+[^\r\n]*" + re.escape(SIGNATURE)
        + rb"[ \t]*\r?\n.*?^\.end method[ \t]*(?:\r?\n|\Z)"
    )
    matches = list(re.finditer(pattern, source, re.MULTILINE | re.DOTALL))
    if len(matches) != 1:
        raise ValueError("Expected exactly one source maximum helper")
    helper = matches[0].group()
    if len(re.findall(rb"^\.method\b", helper, re.MULTILINE)) != 1:
        raise ValueError("Maximum helper has no matching .end method")
    return helper


def fixture_helper(helper):
    # Change only the two camera fixture type roots, including Characteristics$Key.
    replacements = {
        b"CameraManager": b"Manager",
        b"CameraCharacteristics": b"Characteristics",
    }
    return re.sub(
        rb"Landroid/hardware/camera2/(CameraManager|CameraCharacteristics)(?=[;$])",
        lambda match: b"LFlashlightMaximumHarness$" + replacements[match[1]],
        helper,
    )


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command, work, report, log_name):
    log = work / log_name
    record = {"argv": command, "command": shlex.join(command), "log": str(log)}
    report["commands"].append(record)
    try:
        result = subprocess.run(command, cwd=work, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, check=False)
    except OSError as failure:
        record["exit_code"] = None
        log.write_text(str(failure) + "\n", encoding="utf-8")
        raise
    log.write_bytes(result.stdout)
    record["exit_code"] = result.returncode
    if result.returncode:
        raise RuntimeError(f"Command exited {result.returncode}; see {log}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("classpath-file", "android-jar", "d8", "work-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    classpath_file = args.classpath_file.resolve(strict=True)
    android_jar = args.android_jar.resolve(strict=True)
    d8 = args.d8.resolve(strict=True)
    classpath = classpath_file.read_text(encoding="utf-8").strip()
    if not classpath:
        raise ValueError("Empty smali classpath")
    work = args.work_dir.absolute()
    if work.exists() or work.is_symlink():
        raise ValueError("Work directory must be new")
    helper = extract_helper(SOURCE.read_bytes())
    adapted = fixture_helper(helper)
    work.mkdir(parents=True, exist_ok=False)
    work = work.resolve()
    report = {
        "status": "failed",
        "invocation": shlex.join([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]]),
        "source": str(SOURCE),
        "source_helper_sha256": hashlib.sha256(helper).hexdigest(),
        "harness_source_sha256": digest(HARNESS),
        "classpath_file": str(classpath_file),
        "commands": [],
        "runtime_tested": False,
        "art_command": ART_COMMAND,
        "art_note": "Run separately after copying both dex files to the shown device directory.",
    }
    try:
        (work / "source-helper.smali").write_bytes(helper)
        smali_dir = work / "maximum-smali"
        smali_dir.mkdir()
        standalone = smali_dir / "TestMaximum.smali"
        standalone.write_bytes(
            b".class public LTestMaximum;\n.super Ljava/lang/Object;\n\n" + adapted
        )
        maximum_dex = work / "maximum.dex"
        run(["java", "-Xmx512m", "-cp", classpath,
             "com.android.tools.smali.smali.Main", "assemble", "-a", "28", "-j", "1",
             "-o", str(maximum_dex), str(smali_dir)], work, report, "01-smali.log")
        if not maximum_dex.is_file():
            raise RuntimeError("Smali assembler produced no maximum.dex")

        classes = work / "classes"
        classes.mkdir()
        run(["javac", "--release", "8", "-classpath", str(android_jar),
             "-d", str(classes), str(HARNESS)], work, report, "02-javac.log")
        class_files = sorted(classes.rglob("*.class"))
        required_classes = {
            "FlashlightMaximumHarness.class", "FlashlightMaximumHarness$Manager.class",
            "FlashlightMaximumHarness$Characteristics.class",
            "FlashlightMaximumHarness$Characteristics$Key.class",
        }
        if not required_classes.issubset({path.name for path in class_files}):
            raise RuntimeError("Missing compiled harness or nested fixture classes")

        dex_dir = work / "harness-dex"
        dex_dir.mkdir()
        run([str(d8), "--min-api", "28", "--lib", str(android_jar),
             "--output", str(dex_dir), *map(str, class_files)], work, report, "03-d8.log")
        dex_files = sorted(dex_dir.glob("*.dex"))
        if [path.name for path in dex_files] != ["classes.dex"]:
            raise RuntimeError("Expected one harness classes.dex")
        harness_dex = work / "harness.dex"
        dex_files[0].rename(harness_dex)
        report["prepared"] = {
            "maximum_dex": str(maximum_dex), "maximum_dex_sha256": digest(maximum_dex),
            "harness_dex": str(harness_dex), "harness_dex_sha256": digest(harness_dex),
            "source_helper": str(work / "source-helper.smali"),
            "standalone_smali": str(standalone),
            "fixture_classes": [str(path.relative_to(classes)) for path in class_files],
        }
        report["status"] = "prepared"
    except Exception as failure:
        report["error"] = str(failure)
        raise
    finally:
        (work / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
