#!/usr/bin/env python3
"""Package the guarded native hotspot candidate without changing the release module."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
MODULE = ROOT.parent / "module"
PAYLOAD_SHA = "ccf19611aed94dbe9469d29b7ce90babd0ac301db7c6c81d918138baf91f5753"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--payload", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("Output must be new")
    payload = args.payload.read_bytes()
    if hashlib.sha256(payload).hexdigest() != PAYLOAD_SHA:
        raise ValueError("Expected the audited native candidate JAR")
    entries = {}
    for path in sorted(MODULE.rglob("*")):
        if path.is_file():
            entries[path.relative_to(MODULE).as_posix()] = path.read_bytes()
    assert entries["module.prop"].decode().count("version=v1.0.4\n") == 1
    entries["module.prop"] = entries["module.prop"].replace(b"version=v1.0.4\n", b"version=v1.0.5-hotspot1\n").replace(b"versionCode=104\n", b"versionCode=105\n")
    entries["module.prop"] += b"\n# Candidate: native baseline only; SSID persistence and radio acceptance pending.\n"
    hook = b'\n# Separately guarded native hotspot candidate; payload remains outside system/.\nif [ -f "$MODDIR/scripts/hotspot_compat.sh" ]; then\n  sh "$MODDIR/scripts/hotspot_compat.sh" post-fs-data "$MODDIR"\nfi\n'
    anchor = b'\nmode="enforcing"\n'
    assert entries["post-fs-data.sh"].count(anchor) == 1
    entries["post-fs-data.sh"] = entries["post-fs-data.sh"].replace(anchor, hook + anchor)
    hook = b'MODDIR="${0%/*}"\nif [ -f "$MODDIR/scripts/hotspot_compat.sh" ]; then\n  sh "$MODDIR/scripts/hotspot_compat.sh" service "$MODDIR" >/dev/null 2>&1 &\nfi\n'
    assert entries["service.sh"].startswith(b"#!/system/bin/sh\n")
    entries["service.sh"] = entries["service.sh"].replace(b"#!/system/bin/sh\n", b"#!/system/bin/sh\n" + hook, 1)
    entries["scripts/hotspot_compat.sh"] = (ROOT / "hotspot_compat.sh").read_bytes()
    entries["payloads/hotspot/semwifi-service.jar"] = payload
    entries["payloads/hotspot/CANDIDATE.txt"] = (
        "Native Samsung MAC-null fallback candidate, 2026-12-03.\n"
        "No SSID/password/store reset, band/country changes or SELinux relaxation.\n"
        "Quick Share and other semwifi overlays cause a safe compatibility skip.\n"
        "SSID persistence and client radio/connectivity still require acceptance.\n"
        "Disable candidate only: create /data/adb/xmsrom_selinux/hotspot-compat/disabled then reboot.\n"
        "An uncleared candidate guard disables only this feature at next boot.\n"
    ).encode()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in sorted(entries.items()):
            info = zipfile.ZipInfo(name)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o755 if name.endswith(".sh") else 0o644) << 16
            archive.writestr(info, data)
    with zipfile.ZipFile(args.output) as archive:
        assert archive.testzip() is None
        assert len(archive.namelist()) == len(set(archive.namelist()))
        assert archive.read("sepolicy.rule") == (MODULE / "sepolicy.rule").read_bytes()
        for name in entries:
            if name.startswith("system/"):
                assert archive.read(name) == (MODULE / name).read_bytes()
        assert archive.read("customize.sh") == (MODULE / "customize.sh").read_bytes()
        assert not any(name.startswith("system/framework/") for name in archive.namelist())
    report = {"artifact": str(args.output.resolve()), "bytes": args.output.stat().st_size,
              "sha256": hashlib.sha256(args.output.read_bytes()).hexdigest(),
              "payload_sha256": PAYLOAD_SHA, "module_id": "xmsrom_selinux_enforce",
              "version": "v1.0.5-hotspot1", "version_code": 105,
              "existing_policy_and_system_assets_preserved": True,
              "existing_installer_preserved": True, "release_source_module_modified": False,
              "functional_acceptance_pending": True}
    args.output.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
