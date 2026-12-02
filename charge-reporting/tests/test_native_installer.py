"""Execute the real installer with isolated filesystem and command fixtures."""

import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "integrate_native.sh"
OLD = {
    "health": "50da9d2fdd1ccde4ecbaa5cbbfe45296ba7271a440a4d04f336be978d8e3b62f",
    "services": "d1f7631240697e43471d43a7837202bd0393ae6330d7e25b7893844850f078ab",
}
NEW = {
    "health": "6d28a9ef041e59eb5181ed6ac8718cb9d17032a31bf8f7b5a867d61c78375c3f",
    "services": "8f74b35d2fc6011b73055dd2eb0a26621ed06cd265b2693e351a10e45ae13a65",
}


class NativeInstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="xms-charge-installer-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for directory in ("bin", "staged", "system-root/system/framework", "vendor-root/bin/hw"):
            (self.root / directory).mkdir(parents=True)
        self.targets = {
            "services": self.root / "system-root/system/framework/services.jar",
            "health": self.root / "vendor-root/bin/hw/android.hardware.health-service.qti",
        }
        self.sources = {
            "services": self.root / "staged/services.jar",
            "health": self.root / "staged/android.hardware.health-service.qti",
        }
        source = SCRIPT.read_text()
        for kind in OLD:
            self.targets[kind].write_bytes((kind + " original\n").encode())
            self.sources[kind].write_bytes((kind + " patched\n").encode())
            source = source.replace(OLD[kind], self.digest(self.targets[kind]))
            source = source.replace(NEW[kind], self.digest(self.sources[kind]))
            (self.root / (kind + ".ro")).write_text("1\n")
        paths = {
            "/data/adb/ksu/bin/busybox": str(self.root / "bin/busybox"),
            "/data/adb/xmsrom_charge_reporting": str(self.root / "state"),
            "/data/local/tmp/xmsrom-charge-reporting-20261202": str(self.root / "staged"),
            "/data/local/tmp/xmsrom-charge-native-20261202": str(self.root / "views"),
            "/dev/block/mapper/system_b": str(self.root / "services.dev"),
            "/dev/block/mapper/vendor_b": str(self.root / "health.dev"),
            "/proc/self/ns/mnt": str(self.root / "self-ns"),
            "/proc/1/ns/mnt": str(self.root / "init-ns"),
            "/proc/self/mountinfo": str(self.root / "self-mountinfo"),
            "/proc/1/mountinfo": str(self.root / "init-mountinfo"),
            "/proc/sys/kernel/random/boot_id": str(self.root / "boot-id"),
        }
        for old, new in paths.items():
            source = source.replace(old, new)
        source = source.replace("ORIGIN=/vendor\n", f"ORIGIN={self.root}/vendor-root\n")
        source = source.replace("ORIGIN=/\n", f"ORIGIN={self.root}/system-root\n")
        self.script = self.root / "installer.sh"
        self.script.write_text(source)
        (self.root / "self-ns").symlink_to("private-namespace")
        (self.root / "init-ns").symlink_to("init-namespace")
        (self.root / "boot-id").write_text("11111111-1111-4111-8111-111111111111\n")
        for name in ("self-mountinfo", "init-mountinfo"):
            (self.root / name).write_text("23 1 254:1 / / ro - ext4 /dev/dm-1 ro\n")
        self.stub("getprop", 'case "$1" in ro.product.device) echo marble;; ro.build.version.sdk) echo 37;; ro.boot.slot_suffix) echo _b;; *) exit 1;; esac')
        self.stub("getenforce", "echo Enforcing")
        self.stub("chown", ":")
        self.stub("chcon", ":")
        self.stub("sync", ":")
        self.stub("ls", 'if [ "$XMS_KIND" = health ]; then echo u:object_r:hal_health_default_exec:s0; else echo u:object_r:system_file:s0; fi')
        self.stub("stat", '''if [ "$2" = '%u:%g:%a' ]; then
  if [ "$XMS_KIND" = health ]; then echo 0:2000:755; else echo 0:0:644; fi
else /usr/bin/stat "$@"; fi''')
        self.stub("cp", '''case "$1" in */staged/*) [ "$XMS_FAIL" != copy ] || exit 19;; esac
exec /bin/cp "$@"''')
        self.stub("blockdev", '''kind="${2##*/}"; kind="${kind%.dev}"; file="$XMS_ROOT/$kind.ro"
printf 'blockdev %s %s\n' "$1" "$kind" >> "$XMS_ROOT/events"
case "$1" in
 --getro) cat "$file";;
 --setrw) echo 0 > "$file";;
 --setro) [ "$XMS_FAIL" != setro ] || exit 20; echo 1 > "$file";;
 *) exit 2;;
esac''')
        self.stub("busybox", '''printf 'busybox %s\n' "$*" >> "$XMS_ROOT/events"
command="$1"; shift
case "$command" in
 mount)
  if [ "$1" = --bind ]; then
   [ "$XMS_FAIL" != bind ] || exit 21
   rmdir "$3"; ln -s "$2" "$3"
  else
   [ "$1" = -o ] || exit 2
   if [ "$2" = remount,rw ]; then [ "$XMS_FAIL" != rw ] || exit 22; fi
   if [ "$2" = remount,ro ]; then [ "$XMS_FAIL" != ro ] || exit 23; fi
  fi;;
 umount)
  [ "$XMS_FAIL" != unmount ] || exit 24
  rm "$1"; mkdir "$1";;
 df)
  echo 'Filesystem 1024-blocks Used Available Capacity Mounted on'
  if [ "$XMS_FAIL" = space ]; then echo 'fixture 100 100 0 100% /'; else echo 'fixture 500000 1 499999 1% /'; fi;;
 *) exit 2;;
esac''')

    def stub(self, name, body):
        path = self.root / "bin" / name
        path.write_text("#!/bin/sh\nset -eu\n" + body + "\n")
        path.chmod(0o755)

    @staticmethod
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def run_installer(self, kind="services", mode="install", fail=""):
        env = dict(os.environ, PATH=str(self.root / "bin") + ":" + os.environ["PATH"],
                   XMS_ROOT=str(self.root), XMS_KIND=kind, XMS_FAIL=fail)
        result = subprocess.run(["sh", str(self.script), kind, mode], env=env,
                                capture_output=True, text=True, timeout=5)
        return result

    def test_both_install_and_finalize_after_new_boot(self):
        for kind in ("health", "services"):
            with self.subTest(kind=kind):
                original = self.targets[kind].read_bytes()
                result = self.run_installer(kind)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(self.targets[kind].read_bytes(), self.sources[kind].read_bytes())
                retained = Path(str(self.targets[kind]) + ".xmsrom-charge.pre-native")
                self.assertEqual(retained.read_bytes(), original)
                self.assertEqual(self.run_installer(kind, "verify").returncode, 0)
                self.assertNotEqual(self.run_installer(kind, "finalize").returncode, 0)
                self.assertTrue(retained.exists())
                (self.root / "boot-id").write_text("22222222-2222-4222-8222-222222222222\n")
                result = self.run_installer(kind, "finalize")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertFalse(retained.exists())
                self.assertEqual((self.root / (kind + ".ro")).read_text(), "1\n")
                (self.root / "boot-id").write_text("11111111-1111-4111-8111-111111111111\n")

    def test_rollback_atomically_retains_candidate_until_later_boot(self):
        original = self.targets["services"].read_bytes()
        self.assertEqual(self.run_installer().returncode, 0)
        result = self.run_installer(mode="rollback")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.targets["services"].read_bytes(), original)
        rejected = Path(str(self.targets["services"]) + ".xmsrom-charge.rejected")
        self.assertEqual(rejected.read_bytes(), self.sources["services"].read_bytes())
        self.assertNotEqual(self.run_installer(mode="finalize").returncode, 0)
        (self.root / "boot-id").write_text("33333333-3333-4333-8333-333333333333\n")
        self.assertEqual(self.run_installer(mode="finalize").returncode, 0)
        self.assertFalse(rejected.exists())

    def test_foreign_input_is_rejected_before_unlock(self):
        self.sources["services"].write_bytes(b"foreign")
        result = self.run_installer()
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("--setrw", (self.root / "events").read_text())

    def test_space_failure_does_not_unlock(self):
        result = self.run_installer(fail="space")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("--setrw", (self.root / "events").read_text())

    def test_copy_failure_removes_owned_temporary_and_restores_ro(self):
        original = self.targets["services"].read_bytes()
        result = self.run_installer(fail="copy")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.targets["services"].read_bytes(), original)
        self.assertFalse(Path(str(self.targets["services"]) + ".xmsrom-charge.new").exists())
        self.assertEqual((self.root / "services.ro").read_text(), "1\n")

    def test_rw_failure_still_restores_block_ro(self):
        result = self.run_installer(fail="rw")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.root / "services.ro").read_text(), "1\n")

    def test_unmount_failure_occurs_after_block_ro_restored(self):
        result = self.run_installer(fail="unmount")
        self.assertEqual(result.returncode, 93, result.stdout + result.stderr)
        self.assertEqual((self.root / "services.ro").read_text(), "1\n")
        events = (self.root / "events").read_text()
        self.assertLess(events.index("--setro"), events.index("busybox umount"))

    def test_failed_remount_ro_preserves_recovery_access(self):
        result = self.run_installer(fail="ro")
        self.assertEqual(result.returncode, 91, result.stdout + result.stderr)
        self.assertEqual((self.root / "services.ro").read_text(), "0\n")
        self.assertNotIn("--setro", (self.root / "events").read_text())

    def test_failed_block_ro_does_not_claim_cleanup_success(self):
        result = self.run_installer(fail="setro")
        self.assertEqual(result.returncode, 92, result.stdout + result.stderr)
        self.assertNotIn("CLEANUP", result.stdout)

    def test_shared_vendor_is_rejected_before_any_view_mount(self):
        with (self.root / "self-mountinfo").open("a") as stream:
            stream.write("24 23 254:2 / /vendor ro shared:9 - ext4 /dev/dm-2 ro\n")
        result = self.run_installer()
        self.assertNotEqual(result.returncode, 0)
        events = (self.root / "events").read_text()
        self.assertNotIn("busybox mount", events)
        self.assertNotIn("--setrw", events)

    def test_interrupted_pre_rename_state_can_be_rolled_back_without_boot(self):
        target = self.targets["services"]
        original = target.read_bytes()
        retained = Path(str(target) + ".xmsrom-charge.pre-native")
        temporary = Path(str(target) + ".xmsrom-charge.new")
        os.link(target, retained)
        temporary.write_bytes(self.sources["services"].read_bytes())
        result = self.run_installer(mode="rollback")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(target.read_bytes(), original)
        self.assertFalse(retained.exists())
        self.assertFalse(temporary.exists())
        self.assertEqual((self.root / "services.ro").read_text(), "1\n")

    def test_partial_unknown_temporary_is_not_deleted_during_recovery(self):
        target = self.targets["services"]
        temporary = Path(str(target) + ".xmsrom-charge.new")
        temporary.write_bytes(b"incomplete unknown payload")
        result = self.run_installer(mode="rollback")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(temporary.read_bytes(), b"incomplete unknown payload")
        self.assertNotIn("--setrw", (self.root / "events").read_text())


if __name__ == "__main__":
    unittest.main()
