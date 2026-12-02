#!/system/bin/sh
# Native-baseline test candidate. Never replace a running system_server JAR.
export PATH="/data/adb/ksu/bin:/system/bin:/vendor/bin:$PATH"
ACTION="${1:-}"
MODDIR="${2:-}"
[ -n "$MODDIR" ] || exit 2
STATE="/data/adb/xmsrom_selinux/hotspot-compat"
GUARD="$STATE/boot_guard"
DISABLED="$STATE/disabled"
LOG="$STATE/boot.log"
TARGET="/system/framework/semwifi-service.jar"
PAYLOAD="$MODDIR/payloads/hotspot/semwifi-service.jar"
BASE_SHA="532299da56c2bf307f1edde5a880aed4d8576166f95e3a0f52812baa00f6cd43"
PATCH_SHA="ccf19611aed94dbe9469d29b7ce90babd0ac301db7c6c81d918138baf91f5753"
BB="/data/adb/ksu/bin/busybox"
OWN_MOUNT=0

log() { printf '%s %s\n' "$(date '+%H:%M:%S' 2>/dev/null || echo boot)" "$*" >> "$LOG"; }
disable_feature() { touch "$DISABLED"; log "DISABLED: $*"; }
hash_is() {
  hash_output="$(sha256sum "$1" 2>/dev/null)" || return 1
  [ "${hash_output%% *}" = "$2" ]
}
mount_failed() {
  if [ "$OWN_MOUNT" = 1 ]; then
    if "$BB" umount "$TARGET" 2>/dev/null; then
      OWN_MOUNT=0
    else
      log "ERROR: candidate bind could not be removed; reboot required"
    fi
  fi
  disable_feature "$*; boot guard retained"
}
conflict_free() {
  for root in /data/adb/modules /data/adb/modules_update; do
    [ -e "$root" ] || continue
    [ -d "$root" ] && [ -r "$root" ] && [ -x "$root" ] || return 1
    for module in "$root"/* "$root"/.[!.]* "$root"/..?*; do
      [ -d "$module" ] || continue
      [ -r "$module" ] && [ -x "$module" ] || return 1
      for rel in system/framework/semwifi-service.jar system/system/framework/semwifi-service.jar; do
        if [ -e "$module/$rel" ] || [ -L "$module/$rel" ]; then
          log "CONFLICT: automatic semwifi payload in ${module##*/}/$rel"
          return 1
        fi
      done
    done
  done
  grep -F " $TARGET " /proc/self/mountinfo >/dev/null 2>&1
  result=$?
  [ "$result" = 1 ]
}

case "$ACTION" in
  post-fs-data)
    mkdir -p "$STATE" || exit 1
    if [ -e "$GUARD" ] || [ -L "$GUARD" ]; then
      disable_feature "ROLLBACK: previous candidate boot was not accepted; original JAR left active"
      exit 0
    fi
    [ ! -e "$DISABLED" ] && [ ! -L "$DISABLED" ] || exit 0
    if [ "$(getprop sys.boot_completed 2>/dev/null)" = 1 ] ||
       [ -n "$(pidof system_server 2>/dev/null)" ]; then
      disable_feature "candidate is permitted only before system_server starts"
      exit 0
    fi
    if [ "$(getprop ro.build.version.sdk 2>/dev/null)" != 37 ] || [ ! -x "$BB" ]; then
      disable_feature "expected API 37 and KernelSU BusyBox"
      exit 0
    fi
    if ! conflict_free; then
      disable_feature "semwifi overlay conflict or unreadable inventory; Quick Share and other semwifi overlays unsupported"
      exit 0
    fi
    if [ -L "$PAYLOAD" ] || [ ! -f "$PAYLOAD" ] || [ ! -s "$PAYLOAD" ] ||
       [ ! -f "$TARGET" ] || ! hash_is "$TARGET" "$BASE_SHA" ||
       ! hash_is "$PAYLOAD" "$PATCH_SHA"; then
      disable_feature "native baseline or candidate payload SHA-256 mismatch"
      exit 0
    fi
    BOOT_ID="$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)"
    case "$BOOT_ID" in ''|*[!0-9a-f-]*) disable_feature "cannot identify boot"; exit 0 ;; esac
    if ! chown 0:0 "$PAYLOAD" || ! chmod 0644 "$PAYLOAD" ||
       ! chcon u:object_r:system_file:s0 "$PAYLOAD"; then
      disable_feature "cannot set candidate owner, permissions or label"
      exit 0
    fi
    if ! printf 'pending:%s\n' "$BOOT_ID" > "$GUARD"; then
      disable_feature "cannot arm independent candidate boot guard"
      exit 0
    fi
    sync
    if "$BB" mount -o bind "$PAYLOAD" "$TARGET"; then
      OWN_MOUNT=1
    else
      mount_failed "candidate bind failed"
      exit 0
    fi
    if ! "$BB" mount -o remount,bind,ro "$PAYLOAD" "$TARGET" ||
       ! hash_is "$TARGET" "$PATCH_SHA" ||
       ! awk -v target="$TARGET" '$5 == target && $6 ~ /(^|,)ro(,|$)/ {ok=1} END {exit !ok}' /proc/self/mountinfo; then
      mount_failed "candidate read-only bind or mounted SHA-256 verification failed"
      exit 0
    fi
    if ! printf 'mounted:%s\n' "$BOOT_ID" > "$GUARD"; then
      mount_failed "cannot record activation token"
      exit 0
    fi
    sync
    log "MOUNT_OK: native candidate bound read-only; waiting for system_server boot health"
    ;;
  service)
    [ -f "$GUARD" ] && [ ! -e "$DISABLED" ] || exit 0
    BOOT_ID="$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)"
    [ -n "$BOOT_ID" ] || exit 0
    TOKEN="mounted:$BOOT_ID"
    [ "$(cat "$GUARD" 2>/dev/null)" = "$TOKEN" ] || exit 0
    i=0
    stable=0
    last_process=""
    while [ "$i" -lt 120 ]; do
      [ -f "$GUARD" ] && [ ! -e "$DISABLED" ] || exit 0
      [ "$(cat "$GUARD" 2>/dev/null)" = "$TOKEN" ] || exit 0
      pid="$(pidof system_server 2>/dev/null)"
      case "$pid" in ''|*[!0-9]*) pid="" ;; esac
      process=""
      if [ "$(getprop sys.boot_completed 2>/dev/null)" = 1 ] && [ -n "$pid" ] &&
         [ "$(cat "/proc/$pid/comm" 2>/dev/null)" = system_server ] && kill -0 "$pid" 2>/dev/null; then
        start="$(awk '{print $22}' "/proc/$pid/stat" 2>/dev/null)"
        case "$start" in ''|*[!0-9]*) start="" ;; esac
        [ -z "$start" ] || process="$pid:$start"
      fi
      if [ -n "$process" ] && [ "$process" = "$last_process" ]; then
        stable=$((stable + 1))
      else
        last_process="$process"
        stable=0
      fi
      if [ "$stable" -ge 20 ]; then
        if ! hash_is "/proc/$pid/root$TARGET" "$PATCH_SHA"; then
          disable_feature "system_server namespace JAR hash mismatch; guard retained"
          exit 0
        fi
        if [ "$(pidof system_server 2>/dev/null)" = "$pid" ] &&
           [ "$(awk '{print $22}' "/proc/$pid/stat" 2>/dev/null)" = "$start" ] &&
           [ "$(cat "$GUARD" 2>/dev/null)" = "$TOKEN" ] && kill -0 "$pid" 2>/dev/null; then
          if rm -f "$GUARD"; then
            log "BOOT_OK: system_server stable for 20 seconds; process namespace JAR verified; functional hotspot checks still required"
          else
            disable_feature "cannot clear accepted candidate boot guard"
          fi
          exit 0
        fi
        stable=0
        last_process=""
      fi
      sleep 1
      i=$((i + 1))
    done
    disable_feature "candidate boot health timed out; guard retained for rollback next boot"
    ;;
  *) exit 2 ;;
esac
