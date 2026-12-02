#!/usr/bin/env python3
"""Exercise the shipped boot helper in an isolated, rewritten filesystem."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
BASE = b"fixture native JAR"
PATCH = b"fixture candidate JAR"


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="hotspot-guard-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.mod = self.root / "data/adb/modules/xmsrom_selinux_enforce"
        self.state = self.root / "data/adb/xmsrom_selinux/hotspot-compat"
        self.state.mkdir(parents=True)
        self.target = self.root / "system/framework/semwifi-service.jar"
        self.target.parent.mkdir(parents=True)
        self.target.write_bytes(BASE)
        self.payload = self.mod / "payloads/hotspot/semwifi-service.jar"
        self.payload.parent.mkdir(parents=True)
        self.payload.write_bytes(PATCH)
        self.proc = self.root / "proc"
        (self.proc / "sys/kernel/random").mkdir(parents=True)
        (self.proc / "sys/kernel/random/boot_id").write_text("1111-2222\n")
        (self.proc / "self").mkdir()
        (self.proc / "self/mountinfo").write_text("")
        pid = str(os.getpid())
        process = self.proc / pid
        process.mkdir()
        (process / "comm").write_text("system_server\n")
        (process / "stat").write_text(" ".join([pid, "(system_server)"] + ["0"] * 19 + ["12345"]) + "\n")
        namespace_target = process / "root" / str(self.target).lstrip("/")
        namespace_target.parent.mkdir(parents=True)
        namespace_target.write_bytes(PATCH)
        self.namespace_target = namespace_target
        self.env = dict(os.environ, PATH=str(self.bin) + ":" + os.environ["PATH"],
                        FIXTURE_ROOT=str(self.root), FIXTURE_TARGET=str(self.target),
                        FIXTURE_GUARD=str(self.state / "boot_guard"), FIXTURE_PID=pid,
                        BOOT_COMPLETED="0", SERVER_PRESENT="0", FAIL_MOUNT="", API="37")
        text = (ROOT / "hotspot_compat.sh").read_text()
        text = text.replace("/data/adb", str(self.root / "data/adb"))
        text = text.replace('TARGET="/system/framework/semwifi-service.jar"', f'TARGET="{self.target}"')
        text = text.replace("/proc/", str(self.proc) + "/")
        text = text.replace("532299da56c2bf307f1edde5a880aed4d8576166f95e3a0f52812baa00f6cd43", hashlib.sha256(BASE).hexdigest())
        text = text.replace("ccf19611aed94dbe9469d29b7ce90babd0ac301db7c6c81d918138baf91f5753", hashlib.sha256(PATCH).hexdigest())
        self.script = self.root / "helper.sh"
        self.script.write_text(text)
        self.stub("getprop", '''case "$1" in sys.boot_completed) echo "$BOOT_COMPLETED";; ro.build.version.sdk) echo "$API";; esac''')
        self.stub("pidof", '''[ "$SERVER_PRESENT" = 1 ] && echo "$FIXTURE_PID"''')
        for name in ("chown", "chcon", "sync", "sleep"):
            self.stub(name, "exit 0")
        busybox = self.root / "data/adb/ksu/bin/busybox"
        busybox.parent.mkdir(parents=True)
        busybox.write_text('''#!/bin/sh
printf '%s guard=%s\n' "$*" "$(cat "$FIXTURE_GUARD" 2>/dev/null)" >> "$FIXTURE_ROOT/events"
case "$1:$3" in
  mount:bind)
    [ "$FAIL_MOUNT" != bind ] || exit 1
    cp "$4" "$5" || exit 1
    printf '1 0 0:1 / %s rw - none none rw\n' "$5" > "$FIXTURE_ROOT/proc/self/mountinfo"
    ;;
  mount:remount,bind,ro)
    [ "$FAIL_MOUNT" != ro ] || exit 1
    printf '1 0 0:1 / %s ro - none none ro\n' "$5" > "$FIXTURE_ROOT/proc/self/mountinfo"
    ;;
  umount:*)
    printf 'fixture native JAR' > "$FIXTURE_TARGET"
    : > "$FIXTURE_ROOT/proc/self/mountinfo"
    ;;
  *) exit 2;;
esac
''')
        busybox.chmod(0o755)

    def stub(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o755)

    def run_helper(self, action):
        result = subprocess.run(["sh", str(self.script), action, str(self.mod)],
                                env=self.env, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def mount_ok(self):
        self.run_helper("post-fs-data")
        self.assertEqual((self.state / "boot_guard").read_text(), "mounted:1111-2222\n")
        self.assertEqual(self.target.read_bytes(), PATCH)

    def assert_skipped(self):
        self.run_helper("post-fs-data")
        self.assertFalse((self.root / "events").exists())
        self.assertEqual(self.target.read_bytes(), BASE)
        self.assertTrue((self.state / "disabled").exists())

    def test_guard_precedes_bind_and_accepts_healthy_namespace(self):
        self.mount_ok()
        events = (self.root / "events").read_text()
        self.assertIn("guard=pending:1111-2222", events)
        self.env.update(BOOT_COMPLETED="1", SERVER_PRESENT="1")
        self.run_helper("service")
        self.assertFalse((self.state / "boot_guard").exists())
        self.assertIn("BOOT_OK:", (self.state / "boot.log").read_text())

    def test_failed_previous_boot_disables_only_candidate(self):
        (self.state / "boot_guard").write_text("mounted:previous-boot")
        self.assert_skipped()
        self.assertFalse((self.mod / "disable").exists())

    def test_disabled_feature_does_not_mount(self):
        (self.state / "disabled").touch()
        self.assert_skipped()

    def test_addons_and_pending_and_disabled_owners_refused(self):
        for root, module, disabled in (("modules", "xmsrom_oneui95_addons", False),
                                       ("modules_update", "xmsrom_oneui95_addons", False),
                                       ("modules", "other_framework_module", True)):
            with self.subTest(root=root, module=module, disabled=disabled):
                owner = self.root / "data/adb" / root / module
                path = owner / "system/framework/semwifi-service.jar"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"other jar")
                if disabled:
                    (owner / "disable").touch()
                self.assert_skipped()
                path.unlink()
                (self.state / "disabled").unlink()

    def test_wrong_baseline_refused(self):
        self.target.write_bytes(b"unsupported baseline")
        self.run_helper("post-fs-data")
        self.assertFalse((self.root / "events").exists())
        self.assertTrue((self.state / "disabled").exists())

    def test_wrong_payload_refused(self):
        self.payload.write_bytes(b"damaged payload")
        self.assert_skipped()

    def test_existing_file_mount_refused(self):
        (self.proc / "self/mountinfo").write_text(f"1 0 0:1 / {self.target} ro - none none ro\n")
        self.assert_skipped()

    def test_mount_inventory_unreadable_refused(self):
        (self.proc / "self/mountinfo").unlink()
        self.assert_skipped()

    def test_bind_failure_keeps_guard(self):
        self.env["FAIL_MOUNT"] = "bind"
        self.run_helper("post-fs-data")
        self.assertTrue((self.state / "boot_guard").exists())
        self.assertTrue((self.state / "disabled").exists())
        self.assertEqual(self.target.read_bytes(), BASE)

    def test_ro_failure_undoes_only_owned_mount_and_keeps_guard(self):
        self.env["FAIL_MOUNT"] = "ro"
        self.run_helper("post-fs-data")
        self.assertTrue((self.state / "boot_guard").exists())
        self.assertTrue((self.state / "disabled").exists())
        self.assertEqual(self.target.read_bytes(), BASE)
        self.assertIn("umount", (self.root / "events").read_text())

    def test_namespace_mismatch_keeps_guard(self):
        self.mount_ok()
        self.namespace_target.write_bytes(BASE)
        self.env.update(BOOT_COMPLETED="1", SERVER_PRESENT="1")
        self.run_helper("service")
        self.assertTrue((self.state / "boot_guard").exists())
        self.assertTrue((self.state / "disabled").exists())

    def test_old_activation_cannot_be_accepted(self):
        (self.state / "boot_guard").write_text("mounted:older-boot\n")
        self.env.update(BOOT_COMPLETED="1", SERVER_PRESENT="1")
        self.run_helper("service")
        self.assertTrue((self.state / "boot_guard").exists())
        self.assertFalse((self.state / "boot.log").exists())

    def test_health_timeout_keeps_guard(self):
        self.mount_ok()
        self.run_helper("service")
        self.assertTrue((self.state / "boot_guard").exists())
        self.assertTrue((self.state / "disabled").exists())

    def test_live_framework_mount_refused(self):
        self.env.update(BOOT_COMPLETED="1", SERVER_PRESENT="1")
        self.assert_skipped()

    def test_wrong_api_refused(self):
        self.env["API"] = "36"
        self.assert_skipped()


if __name__ == "__main__":
    unittest.main(verbosity=2)
