#!/usr/bin/env python3
"""Build an exact-baseline, class-preserving XMSROM activity launch restriction."""

import argparse
import difflib
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parent
BASE_SHA256 = "a53829c8bb9b865b2c73d318edd6ca40c32d9e606d314624e312b972e1351acb"
CLASSES = {
    "com/android/server/wm/ActivityStarter.smali",
    "com/android/server/wm/ActivityTaskManagerService.smali",
    "com/android/server/wm/ActivityTaskSupervisor.smali",
}
STARTER = "com/android/server/wm/ActivityStarter.smali"
ATMS = "com/android/server/wm/ActivityTaskManagerService.smali"
SUPERVISOR = "com/android/server/wm/ActivityTaskSupervisor.smali"


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Expected exactly one source anchor: {old[:100]!r}")
    return text.replace(old, new, 1)


def patch_starter(text):
    start = text.index(".method public final checkStartActivityAllowedByEDM(")
    end = text.index(".end method", start)
    body = text[start:end]
    anchor = "    invoke-static {}, Landroid/os/StrictMode;->getThreadPolicy()Landroid/os/StrictMode$ThreadPolicy;"
    guard = """    # XMSROM: check the resolved package before changing StrictMode.
    if-eqz v2, :xms_launch_allowed
    iget-object v5, v2, Landroid/content/pm/ActivityInfo;->packageName:Ljava/lang/String;
    invoke-static {v5}, Lcom/android/server/wm/ActivityStarter;->isXmsromLaunchBlocked(Ljava/lang/String;)Z
    move-result v5
    if-eqz v5, :xms_launch_allowed
    const/16 v5, 0x66
    return v5

    :xms_launch_allowed
"""
    body = replace_once(body, anchor, guard + anchor)
    return text[:start] + body + text[end:] + "\n" + (ROOT / "smali/ActivityStarter-xmsrom.smali").read_text()


def patch_supervisor(text):
    start = text.index(".method public final startActivityFromRecents(")
    end = text.index(".end method", start)
    body = text[start:end]
    anchor = "    if-eqz v5, :cond_d1\n"
    guard = """
    # XMSROM: reject before task callbacks/layout deferral; v7 stays zero.
    invoke-static {v5}, Lcom/android/server/wm/ActivityStarter;->isXmsromTaskLaunchBlocked(Lcom/android/server/wm/Task;)Z
    move-result v6
    if-eqz v6, :xms_recents_allowed
    invoke-static/range {p4 .. p4}, Lcom/android/server/wm/SafeActivityOptions;->abort(Lcom/android/server/wm/SafeActivityOptions;)V
    monitor-exit v12
    :try_end_xms_recents
    .catchall {:try_start_2a .. :try_end_xms_recents} :catchall_4e

    # The WM monitor has been released; do not run the lock-held handler here.
    invoke-static {}, Lcom/android/server/wm/WindowManagerService;->resetPriorityAfterLockedSection()V
    invoke-static {}, Lcom/android/server/wm/WindowManagerService;->traceAfterWmsUnlock()V
    const/16 v0, 0x66
    return v0

    :xms_recents_allowed
    :try_start_xms_recents_resume
"""
    body = replace_once(body, anchor, anchor + guard)
    body = replace_once(
        body,
        ".catchall {:try_start_2a .. :try_end_f5} :catchall_4e",
        ".catchall {:try_start_xms_recents_resume .. :try_end_f5} :catchall_4e",
    )
    return text[:start] + body + text[end:]


def patch_atms(text):
    signature = ".method public final moveTaskToFrontLocked(Landroid/app/IApplicationThread;Ljava/lang/String;IILcom/android/server/wm/SafeActivityOptions;)V"
    start = text.index(signature)
    end = text.index(".end method", start)
    body = text[start:end]
    anchor = "    :cond_94\n    :try_start_94\n"
    guard = """    # XMSROM: share the resolved-task policy and native identity cleanup.
    invoke-static {v8}, Lcom/android/server/wm/ActivityStarter;->isXmsromTaskLaunchBlocked(Lcom/android/server/wm/Task;)Z
    move-result v1
    if-nez v1, :goto_8d
"""
    body = replace_once(body, anchor, anchor + guard)
    return text[:start] + body + text[end:]


def run(command, log_path):
    result = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    log_path.write_text(result.stdout)
    if result.returncode:
        raise RuntimeError(f"Command exited {result.returncode}: {command[0]}; see {log_path}")


def file_hashes(directory):
    return {str(p.relative_to(directory)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in directory.rglob("*.smali")}


def normalized_methods(text):
    # Bytecode offsets and address-derived labels may shift after DEX writing.
    result = {}
    for match in re.finditer(r"^\.method (.+?)\n(.*?)^\.end method$", text, re.M | re.S):
        signature, body = match.groups()
        body = re.sub(r"^\s*#.*\n", "", body, flags=re.M)
        # Only actual label declarations/references may be normalized. Preserve
        # strings, field types and every other semantic token verbatim.
        declarations = re.findall(r"^\s*(:[A-Za-z_][A-Za-z_0-9]*)\s*$", body, re.M)
        labels = {name: f":label_{i}" for i, name in enumerate(declarations)}
        pieces = re.split(r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')', body)
        for i in range(0, len(pieces), 2):
            pieces[i] = re.sub(
                r"(?<![A-Za-z_0-9$/;]):[A-Za-z_][A-Za-z_0-9]*",
                lambda m: labels.get(m.group(0), m.group(0)), pieces[i])
        body = "".join(pieces)
        body = "\n".join(line.strip() for line in body.splitlines() if line.strip())
        result[signature] = body
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--classpath-file", required=True, type=Path,
                        help="Classpath containing Google smali/baksmali/dexlib2 3.0.9 and dependencies")
    parser.add_argument("--work-dir", required=True, type=Path)
    args = parser.parse_args()
    source = args.input.resolve()
    output = args.output.resolve()
    if source == output:
        raise ValueError("Input and output must differ; preserve the original services.jar")
    if hashlib.sha256(source.read_bytes()).hexdigest() != BASE_SHA256:
        raise ValueError("Input services.jar does not match the audited live ROM baseline")
    work = args.work_dir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    cp = args.classpath_file.read_text().strip()
    java = ["java", "-Xmx2g", "-cp", cp]
    base_smali, patched_smali = work / "original", work / "patched-classes"
    base_dex, overlay_dex, final_dex = (work / n for n in ("original.dex", "overlay.dex", "patched.dex"))
    with zipfile.ZipFile(source) as archive:
        base_dex.write_bytes(archive.read("classes2.dex"))
    # Disassemble the full source DEX for inventory and unchanged-class proof.
    run(java + ["com.android.tools.smali.baksmali.Main", "disassemble", "-j", "2", "-o",
                str(base_smali), str(base_dex)], work / "01-disassemble.log")
    for relative, patcher in ((STARTER, patch_starter), (SUPERVISOR, patch_supervisor),
                              (ATMS, patch_atms)):
        original = (base_smali / relative).read_text()
        patched = patcher(original)
        destination = patched_smali / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(patched)
        (work / (Path(relative).stem + ".patch")).write_text("".join(difflib.unified_diff(
            original.splitlines(keepends=True), patched.splitlines(keepends=True),
            fromfile="original/" + relative, tofile="patched/" + relative)))
    run(java + ["com.android.tools.smali.smali.Main", "assemble", "-a", "28", "-j", "2",
                "-o", str(overlay_dex), str(patched_smali)], work / "02-assemble.log")
    if not overlay_dex.is_file():
        raise RuntimeError("Assembler produced no overlay DEX; inspect its log")
    run(["javac", "-cp", cp, "-d", str(work), str(ROOT / "DexOverlay.java")], work / "03-javac.log")
    run(["java", "-Xmx2g", "-cp", cp + ":" + str(work), "DexOverlay", str(base_dex),
         str(overlay_dex), str(final_dex)], work / "04-overlay.log")
    final_smali = work / "verified"
    run(java + ["com.android.tools.smali.baksmali.Main", "disassemble", "-j", "2", "-o",
                str(final_smali), str(final_dex)], work / "05-verify-disassemble.log")
    before, after = file_hashes(base_smali), file_hashes(final_smali)
    if before.keys() != after.keys():
        raise RuntimeError("Class inventory changed")
    changed = {name for name in before if before[name] != after[name]}
    if changed != CLASSES:
        raise RuntimeError(f"Unexpected changed classes: {changed - CLASSES}")
    expected_methods = {
        STARTER: {"public final checkStartActivityAllowedByEDM(Landroid/content/Intent;Landroid/content/pm/ActivityInfo;ILcom/android/server/wm/SafeActivityOptions;Landroid/content/ComponentName;Ljava/lang/String;)I"},
        SUPERVISOR: {"public final startActivityFromRecents(IIILcom/android/server/wm/SafeActivityOptions;Z)I"},
        ATMS: {"public final moveTaskToFrontLocked(Landroid/app/IApplicationThread;Ljava/lang/String;IILcom/android/server/wm/SafeActivityOptions;)V"},
    }
    for relative in CLASSES:
        old = normalized_methods((base_smali / relative).read_text())
        new = normalized_methods((final_smali / relative).read_text())
        changed_methods = {key for key in old if old[key] != new.get(key)}
        if changed_methods != expected_methods[relative]:
            raise RuntimeError(f"Unexpected original method changes in {relative}: {changed_methods}")
        added = set(new) - set(old)
        expected_added = {
            "public static isXmsromLaunchBlocked(Ljava/lang/String;)Z",
            "public static isXmsromTaskLaunchBlocked(Lcom/android/server/wm/Task;)Z",
        } if relative == STARTER else set()
        if added != expected_added:
            raise RuntimeError(f"Unexpected added methods: {added}")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".building")
    with zipfile.ZipFile(source) as original, zipfile.ZipFile(temporary, "w") as target:
        target.comment = original.comment
        for info in original.infolist():
            target.writestr(info, final_dex.read_bytes() if info.filename == "classes2.dex"
                            else original.read(info.filename))
    with zipfile.ZipFile(source) as original, zipfile.ZipFile(temporary) as target:
        if original.namelist() != target.namelist() or target.testzip() is not None:
            raise RuntimeError("JAR entries or CRC verification failed")
        changed_entries = [name for name in original.namelist()
                           if original.read(name) != target.read(name)]
        if changed_entries != ["classes2.dex"]:
            raise RuntimeError(f"Unexpected JAR modifications: {changed_entries}")
    temporary.replace(output)
    report = {
        "base_sha256": BASE_SHA256,
        "output_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "changed_jar_entries": changed_entries,
        "preserved_class_count": len(before),
        "changed_classes": sorted(changed),
        "untouched_original_methods_verified": True,
        "blocked_package": "gr.nikolasspyr.integritycheck",
        "toast": "Aplikasi ini diblokir oleh kebijakan XMSROM.",
        "runtime_tested": False,
    }
    (work / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
