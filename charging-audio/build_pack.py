#!/usr/bin/env python3
"""Stage the verified audio APK and build only its existing Add-ons pack."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", type=Path, default=ROOT / "dist/SystemUI.apk")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    report = json.loads(args.report.read_text())
    digest = hashlib.sha256(args.apk.read_bytes()).hexdigest()
    if digest != report["output_sha256"] or report["changed_apk_entries"] != ["classes3.dex"]:
        raise ValueError("Candidate does not match the verified builder report")
    spec = importlib.util.spec_from_file_location(
        "addons_build", ROOT.parent / "addons/scripts/build_all.py"
    )
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    staging = build.EXTRA_DIR / "system_ext/priv-app/SystemUI"
    staging.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(args.apk, staging / "SystemUI.apk")
    (staging / ".xmsrom-charging-audio.sha256").write_text(digest + "\n")
    build.build_packs(build.DEFAULT_DUMP, 3, {"charging-audio"})
    build.build_module_zip()


if __name__ == "__main__":
    main()
