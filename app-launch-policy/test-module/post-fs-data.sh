#!/system/bin/sh
umask 077
MODDIR="${0%/*}"
STATE=/data/adb/xmsrom_app_policy_test
TARGET=/system/framework/services.jar
SOURCE="$MODDIR/payload/services.jar"
ORIGINAL=a53829c8bb9b865b2c73d318edd6ca40c32d9e606d314624e312b972e1351acb
PATCHED=d1f7631240697e43471d43a7837202bd0393ae6330d7e25b7893844850f078ab
mkdir -p "$STATE"
log() { printf '%s %s\n' "$(date +%H:%M:%S)" "$*" >> "$STATE/boot.log"; }
digest() { sha256sum "$1" 2>/dev/null | cut -d ' ' -f 1; }

if [ -f "$STATE/boot_pending" ]; then
  touch "$MODDIR/disable"
  rm -f "$STATE/boot_pending"
  log 'ROLLBACK: previous test boot did not finish; skipping overlay'
  exit 0
fi
rm -f "$STATE/boot_ready"
if [ "$(digest "$TARGET")" != "$ORIGINAL" ] || [ "$(digest "$SOURCE")" != "$PATCHED" ]; then
  touch "$MODDIR/disable"
  log 'REFUSED: unexpected original or payload hash; overlay disabled'
  exit 0
fi
chmod 0644 "$SOURCE"
chown 0:0 "$SOURCE"
chcon u:object_r:system_file:s0 "$SOURCE" 2>/dev/null
cat /proc/sys/kernel/random/boot_id > "$STATE/boot_pending"
sync
BB=/data/adb/ksu/bin/busybox
if [ -x "$BB" ]; then
  "$BB" mount --bind "$SOURCE" "$TARGET"
else
  mount -o bind "$SOURCE" "$TARGET"
fi
result=$?
if [ "$result" -ne 0 ] || [ "$(digest "$TARGET")" != "$PATCHED" ]; then
  touch "$MODDIR/disable"
  log 'ERROR: overlay mount/hash failed; original will be restored on reboot'
  exit 0
fi
log 'Mounted audited services.jar test overlay before zygote'
