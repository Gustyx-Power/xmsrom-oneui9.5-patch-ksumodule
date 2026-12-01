#!/system/bin/sh
export PATH="/system/bin:/system/xbin:/data/adb/ksu/bin:$PATH"
STATE_DIR="/data/adb/xmsrom_thermal_fix"
LOG="$STATE_DIR/thermal.log"
PKG="com.samsung.android.dkey"
SCONFIG="/sys/devices/virtual/thermal/thermal_message/sconfig"

log() { printf '%s %s\n' "$(date '+%H:%M:%S' 2>/dev/null || echo 'svc')" "$*" >> "$LOG"; }

stop_unused_daemons() {
  stop qccsyshal >/dev/null 2>&1 || true
  stop qccsyshal_aidl-service >/dev/null 2>&1 || true
  stop perfmond >/dev/null 2>&1 || true
}

enforce_normal_thermal() {
  if [ -e "$SCONFIG" ]; then
    cur="$(cat "$SCONFIG" 2>/dev/null)"
    if [ "$cur" != "0" ]; then
      echo 0 > "$SCONFIG" 2>/dev/null || true
      log "thermal sconfig: ${cur:-?} -> $(cat "$SCONFIG" 2>/dev/null)"
    fi
  fi
}

stop_unused_daemons

(
  i=0
  while [ "$i" -lt 120 ]; do
    if [ "$(getprop sys.boot_completed)" = "1" ] && pm path android >/dev/null 2>&1; then
      break
    fi
    sleep 1
    i=$((i + 1))
  done

  if pm path "$PKG" >/dev/null 2>&1; then
    if ! pm list packages -d 2>/dev/null | grep -qx "package:$PKG"; then
      pm disable-user --user 0 "$PKG" >/dev/null 2>&1 || pm disable "$PKG" >/dev/null 2>&1 || true
      am force-stop "$PKG" >/dev/null 2>&1 || true
      log "disabled fallback package $PKG"
    else
      log "$PKG already disabled"
    fi
  else
    log "OK: $PKG not exposed to PackageManager"
  fi

  stop_unused_daemons
  # init.marble.rc writes sconfig=20 (MGAME) on sys.boot_completed=1; override after init settles.
  sleep 2
  enforce_normal_thermal
  sleep 5
  enforce_normal_thermal
  stop_unused_daemons
  log "post-boot check: sconfig=$(cat "$SCONFIG" 2>/dev/null) qcc=$(getprop init.svc.qccsyshal) perfmond=$(getprop init.svc.perfmond) dolphin=$(getprop vendor.perf.dolphin.enable)"
) >/dev/null 2>&1 &
