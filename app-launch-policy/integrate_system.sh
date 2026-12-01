#!/system/bin/sh
# Run in a PRIVATE mount namespace on the audited device after a raw backup.
# Writes through the ext4 kernel driver, never debugfs against a mounted FS.
set -eu
umask 077
BB=/data/adb/ksu/bin/busybox
DEV=/dev/block/mapper/system_b
VIEW=/data/local/tmp/xmsrom-app-policy-system/root
STATE=/data/adb/xmsrom_app_policy_system
SOURCE="${1:?Pass the staged audited services.jar path}"
MODE="${2:-install}"
TARGET="$VIEW/system/framework/services.jar"
TEMP="$VIEW/system/framework/.services.jar.xmsrom-app-policy.new"
RETAINED="$VIEW/system/framework/.services.jar.xmsrom-app-policy.pre-native"
ORIGINAL=a53829c8bb9b865b2c73d318edd6ca40c32d9e606d314624e312b972e1351acb
PATCHED=d1f7631240697e43471d43a7837202bd0393ae6330d7e25b7893844850f078ab
MOUNTED=0
UNLOCKED=0
OWN_TEMP=0
ORIGINAL_RO="$(blockdev --getro "$DEV")"
mkdir -p "$STATE"
chmod 0700 "$STATE"
digest() { sha256sum "$1" | cut -d ' ' -f 1; }
log() { printf '%s %s\n' "$(date +%H:%M:%S)" "$*" | tee -a "$STATE/integration.log"; }

cleanup() {
  result=$?
  trap - EXIT HUP INT TERM
  set +e
  if [ "$OWN_TEMP" = 1 ] && [ -e "$TEMP" ]; then rm -f "$TEMP"; fi
  if [ "$UNLOCKED" = 1 ] && [ "$MOUNTED" = 1 ]; then
    sync
    if "$BB" mount -o remount,ro "$VIEW"; then
      log 'Kernel remount-ro completed'
    else
      log 'CRITICAL: remount-ro failed; block device deliberately left writable for recovery'
      exit 91
    fi
  fi
  # Restore block RO before unmount, so an unmount failure cannot skip it.
  # This runs only after the kernel remount-ro above has succeeded.
  if [ "$UNLOCKED" = 1 ] && [ "$ORIGINAL_RO" = 1 ]; then
    if ! blockdev --setro "$DEV"; then
      log 'CRITICAL: block read-only restoration failed'
      exit 93
    fi
    if [ "$(blockdev --getro "$DEV")" != "$ORIGINAL_RO" ]; then
      log 'CRITICAL: block read-only restoration did not persist'
      exit 93
    fi
  fi
  if [ "$MOUNTED" = 1 ]; then
    if ! "$BB" umount "$VIEW"; then
      log 'CRITICAL: private view unmount failed'
      exit 92
    fi
    rmdir "$VIEW"
  fi
  log "Cleanup complete: block_ro=$(blockdev --getro "$DEV") result=$result"
  exit "$result"
}
trap cleanup EXIT
trap 'exit 94' HUP INT TERM

[ "$(getprop ro.boot.slot_suffix)" = _b ]
[ "$(getprop ro.build.version.sdk)" = 37 ]
[ "$MODE" = install ] || [ "$MODE" = finalize ]
[ "$(readlink /proc/self/ns/mnt)" != "$(readlink /proc/1/ns/mnt)" ]
[ "$(digest "$SOURCE")" = "$PATCHED" ]
[ "$ORIGINAL_RO" = 1 ]
if grep -q ' /system/framework/services.jar ' /proc/self/mountinfo; then
  log 'REFUSED: retire the services.jar test overlay and reboot first'
  exit 1
fi
mkdir -p "$VIEW"
"$BB" mount --bind / "$VIEW"
MOUNTED=1
physical="$(digest "$TARGET")"
log "Physical original hash=$physical"
ls -lZ "$TARGET"
if [ "$MODE" = finalize ]; then
  [ "$physical" = "$PATCHED" ]
  saved_boot_id="$(cat "$STATE/install-boot-id")"
  current_boot_id="$(cat /proc/sys/kernel/random/boot_id)"
  [ -n "$saved_boot_id" ]
  [ -n "$current_boot_id" ]
  printf '%s\n' "$saved_boot_id" | grep -Eq '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
  printf '%s\n' "$current_boot_id" | grep -Eq '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
  [ "$saved_boot_id" != "$current_boot_id" ]
  if [ -e "$RETAINED" ]; then
    [ "$(digest "$RETAINED")" = "$ORIGINAL" ]
    UNLOCKED=1
    blockdev --setrw "$DEV"
    "$BB" mount -o remount,rw "$VIEW"
    rm "$RETAINED"
    sync
  fi
  [ ! -e "$RETAINED" ]
  log 'NATIVE_FINALIZED: retained original removed after a subsequent boot'
  exit 0
fi
if [ "$physical" = "$PATCHED" ]; then
  log 'ALREADY_NATIVE: audited payload is already in system_b'
  exit 0
fi
[ "$physical" = "$ORIGINAL" ]
[ "$(stat -c '%u:%g:%a' "$TARGET")" = 0:0:644 ]
[ ! -e "$TEMP" ]
[ ! -e "$RETAINED" ]
if [ ! -e "$STATE/services.original.jar" ]; then
  cp "$TARGET" "$STATE/services.original.jar"
  chmod 0600 "$STATE/services.original.jar"
fi
[ "$(digest "$STATE/services.original.jar")" = "$ORIGINAL" ]
available_kb="$("$BB" df -Pk "$TARGET" | tail -n 1 | awk '{print $4}')"
source_bytes="$(stat -c '%s' "$SOURCE")"
# Use allocatable space, retaining 2 MiB beyond the single temporary JAR.
[ "$((available_kb * 1024))" -ge "$((source_bytes + 2097152))" ]
log "Atomic replacement preflight: available_kb=$available_kb payload_bytes=$source_bytes"
cat /proc/sys/kernel/random/boot_id > "$STATE/install-boot-id"
UNLOCKED=1
blockdev --setrw "$DEV"
"$BB" mount -o remount,rw "$VIEW"
OWN_TEMP=1
cp "$SOURCE" "$TEMP"
chown 0:0 "$TEMP"
chmod 0644 "$TEMP"
chcon u:object_r:system_file:s0 "$TEMP"
[ "$(digest "$TEMP")" = "$PATCHED" ]
[ "$(stat -c '%u:%g:%a' "$TEMP")" = 0:0:644 ]
ls -lZ "$TEMP" | grep -q 'u:object_r:system_file:s0'
# Keep the mapped original inode linked until the native boot is verified.
# This adds a directory entry, not another 31 MB copy on the system partition.
ln "$TARGET" "$RETAINED"
[ "$(digest "$RETAINED")" = "$ORIGINAL" ]
[ "$(stat -c '%d:%i' "$RETAINED")" = "$(stat -c '%d:%i' "$TARGET")" ]
[ "$(stat -c '%h' "$TARGET")" -ge 2 ]
sync
mv -f "$TEMP" "$TARGET"
OWN_TEMP=0
sync
[ "$(digest "$TARGET")" = "$PATCHED" ]
[ "$(stat -c '%u:%g:%a' "$TARGET")" = 0:0:644 ]
ls -lZ "$TARGET" | grep -q 'u:object_r:system_file:s0'
ls -lZ "$TARGET"
log 'PHYSICAL_NATIVE_JAR_VERIFIED: audited JAR installed into system_b'
