#!/system/bin/sh
MODDIR="${0%/*}"
STATE_DIR="/data/adb/xmsrom_thermal_fix"
LOG="$STATE_DIR/thermal.log"
TARGET_DIR="/system/priv-app/DigitalKey"
RP="/data/adb/ksu/bin/resetprop"
BB=""
for cand in /data/adb/ksu/bin/busybox /data/adb/magisk/busybox /system/bin/busybox; do
  if [ -x "$cand" ]; then
    BB="$cand"
    break
  fi
done
[ -x "$RP" ] || RP="$(command -v resetprop 2>/dev/null || true)"

mkdir -p "$STATE_DIR"
[ -f "$LOG" ] && mv -f "$LOG" "$LOG.prev"
log() { printf '%s %s\n' "$(date '+%H:%M:%S' 2>/dev/null || echo 'boot')" "$*" >> "$LOG"; }

if [ -d "$TARGET_DIR" ]; then
  if mount -t tmpfs -o mode=755,uid=0,gid=0 xmsrom_dkey_mask "$TARGET_DIR"; then
    chcon u:object_r:system_file:s0 "$TARGET_DIR" 2>/dev/null || true
    mount -o remount,ro "$TARGET_DIR" 2>/dev/null || true
    log "masked $TARGET_DIR via ro tmpfs"
  else
    log "WARN: tmpfs mask failed on $TARGET_DIR; will rely on pm disable in service.sh"
  fi
else
  log "info: $TARGET_DIR not present"
fi

if [ -n "$RP" ]; then
  # Prevent SurfaceFlinger Dolphin 1s perf-hal retry loop and perfmond default trace arming.
  "$RP" -n vendor.perf.dolphin.enable 0
  "$RP" -n debug.perfmond.default.perfetto 0
  log "applied thermal/loop properties (dolphin=0, perfmond_perfetto=0)"
else
  log "WARN: resetprop unavailable; skipping early props"
fi

bind_system_lib() {
  src="$1"
  dst="$2"
  name="${dst##*/}"
  [ -f "$src" ] && [ -f "$dst" ] || return 0
  chmod 0644 "$src" 2>/dev/null || true
  chcon u:object_r:system_lib_file:s0 "$src" 2>/dev/null || true
  if [ -n "$BB" ] && "$BB" mount --bind "$src" "$dst"; then
    "$BB" mount --make-private "$dst" 2>/dev/null || true
    log "bind-mounted patched $name via $BB"
  elif mount -o bind "$src" "$dst"; then
    log "bind-mounted patched $name via mount"
  else
    log "WARN: failed to bind-mount $name"
  fi
}

bind_system_lib "$MODDIR/system/lib64/librtts_client.so" "/system/lib64/librtts_client.so"
bind_system_lib "$MODDIR/system/system_ext/lib64/libdolphin.so" "/system/system_ext/lib64/libdolphin.so"
