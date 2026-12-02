#!/usr/bin/env python3
"""Build the exact-baseline AC/USB sound preference without charger spoofing."""

import argparse
import difflib
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import zipfile
import zlib

ROOT = Path(__file__).resolve().parent
BASE_SHA256 = "e9e37a86708e0ff57723d62da515167f7e30f4561fb5be8f7fff1e0f9645fb00"
SOUND_CLASS = "com/android/systemui/power/sound/ChargingSound.smali"
PLAY = "public final playSoundAndVibration()V"
HELPER = "public static getXmsromChargingSound(Landroid/content/Context;I)I"
spec = importlib.util.spec_from_file_location(
    "launch_build_support", ROOT.parent / "app-launch-policy/patch_services.py"
)
support = importlib.util.module_from_spec(spec)
spec.loader.exec_module(support)


def patch_sound(text):
    if "getXmsromChargingSound" in text:
        raise ValueError("Audio helper already present")
    start = text.index(".method " + PLAY)
    end = text.index(".end method", start)
    body = text[start:end]
    anchor = "    :goto_58\n    invoke-virtual {v6, v3}, Landroid/os/Handler;->obtainMessage(I)Landroid/os/Message;"
    replacement = """    :goto_58
    # p0 now holds mContext; v3 is only the selected sound message.
    invoke-static {p0, v3}, Lcom/android/systemui/power/sound/ChargingSound;->getXmsromChargingSound(Landroid/content/Context;I)I
    move-result v3
    invoke-virtual {v6, v3}, Landroid/os/Handler;->obtainMessage(I)Landroid/os/Message;"""
    body = support.replace_once(body, anchor, replacement)
    return text[:start] + body + text[end:] + "\n" + (ROOT / "smali/select-sound.smali").read_text()


def replace_stored_dex(source, output, dex):
    """Splice one stored DEX, retaining all other entry bytes and signer metadata.

    Keeping the original signing block DOES NOT make modified content's APK
    signature valid. This output is exclusively for the audited modified ROM;
    it is not a normally installable, freshly signed APK.
    """
    data = source.read_bytes()
    eocd = data.rfind(b"PK\x05\x06")
    if eocd < 0:
        raise ValueError("Missing ZIP trailer")
    count = struct.unpack_from("<H", data, eocd + 10)[0]
    cd_size, cd = struct.unpack_from("<II", data, eocd + 12)
    comment_size = struct.unpack_from("<H", data, eocd + 20)[0]
    if cd + cd_size != eocd or eocd + 22 + comment_size != len(data):
        raise ValueError("Unexpected ZIP layout")
    if data[cd - 16:cd] != b"APK Sig Block 42":
        raise ValueError("Missing original signing block")
    sig_start = cd - struct.unpack_from("<Q", data, cd - 24)[0] - 8
    if sig_start < 0:
        raise ValueError("Invalid signing block length")
    with zipfile.ZipFile(source) as archive:
        info = archive.getinfo("classes3.dex")
        if info.compress_type != zipfile.ZIP_STORED or info.flag_bits & 8:
            raise ValueError("Expected stored DEX without data descriptor")
        local = info.header_offset
        name_len, extra_len = struct.unpack_from("<HH", data, local + 26)
        payload = local + 30 + name_len + extra_len
        old_end = payload + info.compress_size
        if old_end > sig_start or len(dex) % 4:
            raise ValueError("Unexpected DEX size or location")
        crc = zlib.crc32(dex) & 0xffffffff
        delta = len(dex) - info.file_size
    prefix = bytearray(data[:payload] + dex + data[old_end:sig_start])
    struct.pack_into("<III", prefix, local + 14, crc, len(dex), len(dex))
    padding = (-len(prefix)) % 4096
    prefix.extend(b"\0" * padding)
    signing_block = data[sig_start:cd]
    directory = bytearray(data[cd:eocd])
    offset = 0
    changed = 0
    for _ in range(count):
        if directory[offset:offset + 4] != b"PK\x01\x02":
            raise ValueError("Invalid central directory record")
        n, x, c = struct.unpack_from("<HHH", directory, offset + 28)
        relative = struct.unpack_from("<I", directory, offset + 42)[0]
        name = bytes(directory[offset + 46:offset + 46 + n]).decode("utf-8")
        if name == "classes3.dex":
            struct.pack_into("<III", directory, offset + 16, crc, len(dex), len(dex))
            changed += 1
        if relative >= old_end:
            struct.pack_into("<I", directory, offset + 42, relative + delta)
        offset += 46 + n + x + c
    if changed != 1 or offset != len(directory):
        raise ValueError("Unexpected central directory inventory")
    trailer = bytearray(data[eocd:])
    struct.pack_into("<I", trailer, 16, len(prefix) + len(signing_block))
    output.write_bytes(prefix + signing_block + directory + trailer)
    with zipfile.ZipFile(source) as before, zipfile.ZipFile(output) as after:
        if before.namelist() != after.namelist() or after.testzip() is not None:
            raise ValueError("ZIP inventory or CRC validation failed")
        changed_entries = [name for name in before.namelist()
                           if before.read(name) != after.read(name)]
        if changed_entries != ["classes3.dex"]:
            raise ValueError(f"Unexpected changed entries: {changed_entries}")
        for entry in after.infolist():
            if entry.filename.startswith("classes") and entry.filename.endswith(".dex"):
                n, x = struct.unpack_from("<HH", output.read_bytes(), entry.header_offset + 26)
                if (entry.header_offset + 30 + n + x) % 4:
                    raise ValueError("DEX alignment lost")
    return hashlib.sha256(signing_block).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "output", "classpath-file", "work-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists() or args.input.resolve() == args.output.resolve():
        raise ValueError("Output must be new and distinct from the baseline")
    if hashlib.sha256(args.input.read_bytes()).hexdigest() != BASE_SHA256:
        raise ValueError("Expected the exact audited SystemUI baseline")
    work = args.work_dir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    cp = args.classpath_file.read_text().strip()
    java = ["java", "-Xmx2g", "-cp", cp]
    base, overlay, final = [work / n for n in ("base.dex", "overlay.dex", "patched.dex")]
    before, selected, after = [work / n for n in ("original", "overlay", "verified")]
    with zipfile.ZipFile(args.input) as archive:
        base.write_bytes(archive.read("classes3.dex"))
    support.run(java + ["com.android.tools.smali.baksmali.Main", "disassemble", "-j", "2",
                       "-o", str(before), str(base)], work / "01-disassemble.log")
    original = (before / SOUND_CLASS).read_text()
    patched = patch_sound(original)
    destination = selected / SOUND_CLASS
    destination.parent.mkdir(parents=True)
    destination.write_text(patched)
    (work / "sound.patch").write_text("".join(difflib.unified_diff(
        original.splitlines(True), patched.splitlines(True),
        fromfile="original/" + SOUND_CLASS, tofile="patched/" + SOUND_CLASS)))
    support.run(java + ["com.android.tools.smali.smali.Main", "assemble", "-a", "28", "-j", "2",
                       "-o", str(overlay), str(selected)], work / "02-assemble.log")
    if not overlay.is_file():
        raise RuntimeError("Assembler produced no overlay")
    support.run(["javac", "-cp", cp, "-d", str(work), str(ROOT / "SoundDexOverlay.java")],
                work / "03-javac.log")
    support.run(["java", "-Xmx2g", "-cp", cp + ":" + str(work), "SoundDexOverlay",
                 str(base), str(overlay), str(final)], work / "04-overlay.log")
    support.run(java + ["com.android.tools.smali.baksmali.Main", "disassemble", "-j", "2",
                       "-o", str(after), str(final)], work / "05-disassemble-verify.log")
    old, new = support.file_hashes(before), support.file_hashes(after)
    if old.keys() != new.keys():
        raise RuntimeError("Class inventory changed")
    changed = {name for name in old if old[name] != new[name]}
    if changed != {SOUND_CLASS}:
        raise RuntimeError(f"Unexpected changed classes: {changed}")
    old_methods = support.normalized_methods(original)
    new_methods = support.normalized_methods((after / SOUND_CLASS).read_text())
    modified = {name for name in old_methods if old_methods[name] != new_methods.get(name)}
    if modified != {PLAY} or set(new_methods) - set(old_methods) != {HELPER}:
        raise RuntimeError("Unexpected method changes")
    if new_methods != support.normalized_methods(patched):
        raise RuntimeError("Assembled sound class differs from intended code")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(".building.apk")
    sig_hash = replace_stored_dex(args.input, temporary, final.read_bytes())
    temporary.replace(args.output)
    report = {
        "input_sha256": BASE_SHA256,
        "output_sha256": hashlib.sha256(args.output.read_bytes()).hexdigest(),
        "changed_apk_entries": ["classes3.dex"],
        "preserved_class_count": len(old),
        "changed_classes": sorted(changed),
        "modified_methods": sorted(modified),
        "added_methods": [HELPER],
        "original_signing_block_sha256": sig_hash,
        "signature_note": "Original signer metadata retained; modified content is NOT freshly signed",
        "plug_rule": {"AC (1)": "Fast message 2", "USB (2)": "Ordinary message 1",
                      "other, null or query failure": "original sound message"},
        "vibration_settings_and_reporting_preserved": True,
        "runtime_tested": False,
    }
    (work / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
