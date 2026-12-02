#!/usr/bin/env python3
"""Correct two charger-metadata paths in the audited marble QTI health binary."""

import argparse
import hashlib
import json
from pathlib import Path
import struct

BASE_SHA256 = "50da9d2fdd1ccde4ecbaa5cbbfe45296ba7271a440a4d04f336be978d8e3b62f"
SLOTS = (
    (0x5793, b"/sys/class/power_supply/battery/current_now\0",
     b"/sys/class/power_supply/usb/current_max\0"),
    (0x5E2D, b"/sys/class/power_supply/battery/voltage_now\0",
     b"/sys/class/power_supply/usb/voltage_max\0"),
)


def sections(data):
    if data[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<H", data, 18)[0] != 183:
        raise ValueError("Expected an ELF64 little-endian AArch64 executable")
    offset = struct.unpack_from("<Q", data, 40)[0]
    size, count, names_index = struct.unpack_from("<HHH", data, 58)
    if size != 64 or not 0 < names_index < count or offset + size * count > len(data):
        raise ValueError("Unexpected section table")
    entries = [struct.unpack_from("<IIQQQQIIQQ", data, offset + i * size)
               for i in range(count)]
    names = entries[names_index]
    strings = data[names[4]:names[4] + names[5]]
    return [(strings[e[0]:].split(b"\0", 1)[0].decode("ascii"), e[2], e[4], e[5])
            for e in entries]


def patch(data):
    if hashlib.sha256(data).hexdigest() != BASE_SHA256 or len(data) != 210072:
        raise ValueError("Health binary does not match the audited device baseline")
    inventory = sections(data)
    rodata = [s for s in inventory if s[0] == ".rodata"]
    if len(rodata) != 1:
        raise ValueError("Expected exactly one .rodata section")
    _, flags, start, length = rodata[0]
    if flags & 4:
        raise ValueError("Metadata strings unexpectedly lie in executable memory")
    result = bytearray(data)
    allowed = set()
    for offset, old, new in SLOTS:
        if not start <= offset < offset + len(old) <= start + length:
            raise ValueError("Path lies outside .rodata")
        if data.count(old) != 1 or data[offset:offset + len(old)] != old or len(new) > len(old):
            raise ValueError("Unexpected path content or size")
        result[offset:offset + len(old)] = new.ljust(len(old), b"\0")
        allowed.update(range(offset, offset + len(old)))
    changed = {i for i, (a, b) in enumerate(zip(data, result)) if a != b}
    if not changed or not changed <= allowed or len(result) != len(data):
        raise ValueError("Unexpected binary modifications")
    code_hashes = {}
    for name, flags, offset, length in inventory:
        if flags & 4:
            if data[offset:offset + length] != result[offset:offset + length]:
                raise ValueError(f"Executable section changed: {name}")
            code_hashes[name] = hashlib.sha256(data[offset:offset + length]).hexdigest()
    return bytes(result), {
        "input_sha256": BASE_SHA256,
        "output_sha256": hashlib.sha256(result).hexdigest(),
        "length_bytes": len(result),
        "changed_byte_count": len(changed),
        "changed_offsets": sorted(changed),
        "unchanged_executable_sections": code_hashes,
        "scope": "Charger maxima metadata only; no charging-control or battery-telemetry code edits",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve() or args.output.exists():
        raise ValueError("Output must be a new file distinct from the input")
    result, report = patch(args.input.read_bytes())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(result)
    args.output.with_suffix(args.output.suffix + ".report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
