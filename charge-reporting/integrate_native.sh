#!/system/bin/sh
# Exact-device native integration. Run in a private, non-propagating mount namespace.
# No service restart: install both payloads, then perform a full controlled reboot.
set -eu
umask 077
BB=/data/adb/ksu/bin/busybox
STATE=/data/adb/xmsrom_charge_reporting
KIND="${1:?health or services}"
MODE="${2:?install, verify, finalize or rollback}"
STAGED=/data/local/tmp/xmsrom-charge-reporting-20261202
case "$KIND" in
  health)
    DEV=/dev/block/mapper/vendor_b
    ORIGIN=/vendor
    VIEW=/data/local/tmp/xmsrom-charge-native-20261202/vendor-root
    REL=bin/hw/android.hardware.health-service.qti
    ORIGINAL=50da9d2fdd1ccde4ecbaa5cbbfe45296ba7271a440a4d04f336be978d8e3b62f
    PATCHED=6d28a9ef041e59eb5181ed6ac8718cb9d17032a31bf8f7b5a867d61c78375c3f
    SOURCE="$STAGED/android.hardware.health-service.qti"
    BACKUP="$STATE/health.original"
    OWNER=0:2000
    PERMS=755
    LABEL=u:object_r:hal_health_default_exec:s0
    ;;
  services)
    DEV=/dev/block/mapper/system_b
    ORIGIN=/
    VIEW=/data/local/tmp/xmsrom-charge-native-20261202/system-root
    REL=system/framework/services.jar
    ORIGINAL=d1f7631240697e43471d43a7837202bd0393ae6330d7e25b7893844850f078ab
    PATCHED=8f74b35d2fc6011b73055dd2eb0a26621ed06cd265b2693e351a10e45ae13a65
    SOURCE="$STAGED/services.jar"
    BACKUP="$STATE/services.original.jar"
    OWNER=0:0
    PERMS=644
    LABEL=u:object_r:system_file:s0
    ;;
  *) exit 2 ;;
esac
case "$MODE" in install|verify|finalize|rollback) ;; *) exit 2 ;; esac
TARGET="$VIEW/$REL"
TEMP="$TARGET.xmsrom-charge.new"
RETAINED="$TARGET.xmsrom-charge.pre-native"
REJECTED="$TARGET.xmsrom-charge.rejected"
MOUNTED=0
UNLOCKED=0
OWN_TEMP=0
digest() { sha256sum "$1" | cut -d ' ' -f 1; }
log() { printf '%s %s %s %s\n' "$(date '+%Y-%m-%dT%H:%M:%S%z')" "$KIND" "$MODE" "$*" | tee -a "$STATE/native-integration.log"; }
cleanup() {
  result=$?
  trap - EXIT HUP INT TERM
  set +e
  if [ "$OWN_TEMP" = 1 ] && [ -e "$TEMP" ]; then rm -f "$TEMP"; fi
  if [ "$UNLOCKED" = 1 ] && [ "$MOUNTED" = 1 ]; then
    sync
    if ! "$BB" mount -o remount,ro "$VIEW"; then
      log 'CRITICAL: remount-ro failed; leave block writable for recovery'
      exit 91
    fi
    if ! blockdev --setro "$DEV" || [ "$(blockdev --getro "$DEV")" != 1 ]; then
      log 'CRITICAL: block read-only restoration failed'
      exit 92
    fi
  fi
  if [ "$MOUNTED" = 1 ]; then
    if ! "$BB" umount "$VIEW"; then log 'CRITICAL: private unmount failed'; exit 93; fi
    rmdir "$VIEW"
  fi
  log "CLEANUP block_ro=$(blockdev --getro "$DEV") result=$result"
  exit "$result"
}
mkdir -p "$STATE"
chmod 0700 "$STATE"
trap cleanup EXIT
trap 'exit 94' HUP INT TERM
[ "$(getprop ro.product.device)" = marble ]
[ "$(getprop ro.build.version.sdk)" = 37 ]
[ "$(getprop ro.boot.slot_suffix)" = _b ]
[ "$(getenforce)" = Enforcing ]
[ "$(blockdev --getro "$DEV")" = 1 ]
[ "$(readlink /proc/self/ns/mnt)" != "$(readlink /proc/1/ns/mnt)" ]
# Require recursive privacy, including /data and /vendor, before binding views.
awk '{for(i=7;i<=NF && $i!="-";i++) if($i ~ /^(shared|master):/) bad=1; if($5=="/") found=1} END {exit (bad || !found)}' /proc/self/mountinfo
GLOBAL_TARGET="/$REL"
[ "$KIND" = services ] || GLOBAL_TARGET="/vendor/$REL"
if awk -v path="$GLOBAL_TARGET" '$5==path {found=1} END {exit !found}' /proc/1/mountinfo; then
  log 'REFUSED: target has a global file overlay'
  exit 3
fi
if awk -v path="$VIEW" '$5==path {found=1} END {exit !found}' /proc/self/mountinfo; then
  log 'REFUSED: private view already mounted'
  exit 3
fi
mkdir -p "$VIEW"
"$BB" mount --bind "$ORIGIN" "$VIEW"
MOUNTED=1
physical="$(digest "$TARGET")"
log "PHYSICAL hash=$physical block_ro=$(blockdev --getro "$DEV")"
[ "$(stat -c '%u:%g:%a' "$TARGET")" = "$OWNER:$PERMS" ]
ls -lZ "$TARGET" | grep -q "$LABEL"
if [ "$MODE" = verify ]; then
  [ "$physical" = "$PATCHED" ]
  log 'PHYSICAL_PATCHED_VERIFIED'
  exit 0
fi
if [ "$MODE" = finalize ]; then
  if [ "$physical" = "$PATCHED" ]; then
    REMOVE="$RETAINED"; REMOVE_HASH="$ORIGINAL"; BOOT_FILE="$STATE/$KIND.install-boot-id"
  else
    [ "$physical" = "$ORIGINAL" ]
    REMOVE="$REJECTED"; REMOVE_HASH="$PATCHED"; BOOT_FILE="$STATE/$KIND.rollback-boot-id"
  fi
  saved_boot="$(cat "$BOOT_FILE")"
  current_boot="$(cat /proc/sys/kernel/random/boot_id)"
  for value in "$saved_boot" "$current_boot"; do printf '%s\n' "$value" | grep -Eq '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'; done
  [ "$saved_boot" != "$current_boot" ]
  if [ -e "$REMOVE" ]; then
    [ "$(digest "$REMOVE")" = "$REMOVE_HASH" ]
    UNLOCKED=1
    blockdev --setrw "$DEV"
    "$BB" mount -o remount,rw "$VIEW"
    rm "$REMOVE"
    sync
  fi
  [ ! -e "$REMOVE" ]
  log 'NATIVE_FINALIZED_AFTER_SUBSEQUENT_BOOT'
  exit 0
fi
if [ "$MODE" = install ]; then
  if [ "$physical" = "$PATCHED" ]; then log 'ALREADY_NATIVE'; exit 0; fi
  [ "$physical" = "$ORIGINAL" ]
  [ "$(digest "$SOURCE")" = "$PATCHED" ]
  [ ! -e "$TEMP" ] && [ ! -e "$RETAINED" ] && [ ! -e "$REJECTED" ]
  if [ ! -e "$BACKUP" ]; then cp "$TARGET" "$BACKUP"; chmod 0600 "$BACKUP"; fi
  [ "$(digest "$BACKUP")" = "$ORIGINAL" ]
  available_kb="$("$BB" df -Pk "$TARGET" | tail -n 1 | awk '{print $4}')"
  source_bytes="$(stat -c '%s' "$SOURCE")"
  [ "$((available_kb * 1024))" -ge "$((source_bytes + 2097152))" ]
  log "PREFLIGHT available_kb=$available_kb source_bytes=$source_bytes"
  cat /proc/sys/kernel/random/boot_id > "$STATE/$KIND.install-boot-id"
  UNLOCKED=1
  blockdev --setrw "$DEV"
  "$BB" mount -o remount,rw "$VIEW"
  OWN_TEMP=1
  cp "$SOURCE" "$TEMP"
  chown "$OWNER" "$TEMP"
  chmod "$PERMS" "$TEMP"
  chcon "$LABEL" "$TEMP"
  [ "$(digest "$TEMP")" = "$PATCHED" ]
  [ "$(stat -c '%u:%g:%a' "$TEMP")" = "$OWNER:$PERMS" ]
  ls -lZ "$TEMP" | grep -q "$LABEL"
  ln "$TARGET" "$RETAINED"
  [ "$(stat -c '%d:%i' "$RETAINED")" = "$(stat -c '%d:%i' "$TARGET")" ]
  sync
  mv -f "$TEMP" "$TARGET"
  OWN_TEMP=0
  sync
  [ "$(digest "$TARGET")" = "$PATCHED" ]
  [ "$(digest "$RETAINED")" = "$ORIGINAL" ]
  log 'PHYSICAL_NATIVE_PAYLOAD_INSTALLED_REBOOT_REQUIRED'
  exit 0
fi
# Roll back before finalization, using the retained original inode atomically.
# A later reboot followed by finalize releases the rejected candidate inode.
[ "$MODE" = rollback ]
if [ "$physical" = "$ORIGINAL" ]; then
  # Recover an interrupted pre-rename install only from proven owned objects.
  if [ -e "$RETAINED" ] || [ -e "$TEMP" ]; then
    [ ! -e "$REJECTED" ]
    if [ -e "$RETAINED" ]; then
      [ "$(digest "$RETAINED")" = "$ORIGINAL" ]
      [ "$(stat -c '%d:%i' "$RETAINED")" = "$(stat -c '%d:%i' "$TARGET")" ]
    fi
    if [ -e "$TEMP" ]; then [ "$(digest "$TEMP")" = "$PATCHED" ]; fi
    UNLOCKED=1
    blockdev --setrw "$DEV"
    "$BB" mount -o remount,rw "$VIEW"
    [ ! -e "$RETAINED" ] || rm "$RETAINED"
    [ ! -e "$TEMP" ] || rm "$TEMP"
    sync
    log 'UNCOMMITTED_INSTALL_OBJECTS_RECOVERED_ORIGINAL_UNCHANGED'
  fi
  log 'ALREADY_ORIGINAL'
  exit 0
fi
[ "$physical" = "$PATCHED" ]
[ "$(digest "$RETAINED")" = "$ORIGINAL" ]
[ ! -e "$REJECTED" ]
cat /proc/sys/kernel/random/boot_id > "$STATE/$KIND.rollback-boot-id"
UNLOCKED=1
blockdev --setrw "$DEV"
"$BB" mount -o remount,rw "$VIEW"
ln "$TARGET" "$REJECTED"
sync
mv -f "$RETAINED" "$TARGET"
sync
[ "$(digest "$TARGET")" = "$ORIGINAL" ]
log 'ORIGINAL_RESTORED_REBOOT_REQUIRED'
