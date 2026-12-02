#!/system/bin/sh
# Invoked by the Add-ons boot hooks; service backgrounding belongs to the caller.
export PATH="/data/adb/ksu/bin:/system/bin:/vendor/bin:$PATH"
ACTION="${1:-}"
MODDIR="${2:-}"
[ -n "$MODDIR" ] || exit 2
STATE="/data/adb/xmsrom_addons/charging-audio"
GUARD="$STATE/.boot_guard"
DISABLED="$STATE/disabled"
LOG="$STATE/boot.log"
PATCHED_APK="$MODDIR/payloads/charging-audio/SystemUI.apk"
HASH_FILE="$MODDIR/payloads/charging-audio/.xmsrom-charging-audio.sha256"
TARGET="/system/system_ext/priv-app/SystemUI/SystemUI.apk"
BASE_SHA="e9e37a86708e0ff57723d62da515167f7e30f4561fb5be8f7fff1e0f9645fb00"
BB="/data/adb/ksu/bin/busybox"
OWN_MOUNT=0

log() { printf '%s %s\n' "$(date '+%H:%M:%S' 2>/dev/null || echo 'boot')" "$*" >> "$LOG"; }
disable_feature() {
  touch "$DISABLED"
  log "DISABLED: $*"
}
mount_failed() {
  if [ "$OWN_MOUNT" = "1" ]; then
    if "$BB" umount "$TARGET" 2>/dev/null; then
      OWN_MOUNT=0
    else
      log "ERROR: could not unmount this feature's APK bind; reboot required"
    fi
  fi
  rm -f "$GUARD"
  disable_feature "$*"
}

case "$ACTION" in
  post-fs-data)
    # An uninstalled optional pack must not create state or affect other packs.
    [ -e "$PATCHED_APK" ] || [ -L "$PATCHED_APK" ] || exit 0
    mkdir -p "$STATE" || exit 1
    # A prior guard survives a failed boot and must never be cleared here.
    if [ -e "$GUARD" ] || [ -L "$GUARD" ]; then
      disable_feature "ROLLBACK: previous boot did not clear guard; APK left untouched"
      exit 0
    fi
    [ ! -e "$DISABLED" ] || exit 0
    if [ ! -x "$BB" ]; then
      disable_feature "KernelSU BusyBox executable missing: $BB"
      exit 0
    fi

    if [ "$(getprop ro.build.version.sdk 2>/dev/null)" != "37" ]; then
      disable_feature "expected build API 37"
      exit 0
    fi
    if [ ! -f "$PATCHED_APK" ] || [ ! -s "$PATCHED_APK" ] ||
       [ ! -f "$HASH_FILE" ] || [ ! -s "$HASH_FILE" ] ||
       [ ! -f "$TARGET" ] || [ ! -s "$TARGET" ]; then
      disable_feature "required payload, SHA-256 file, or baseline APK missing"
      exit 0
    fi
    EXPECTED_SHA="$(cat "$HASH_FILE" 2>/dev/null)"
    case "$EXPECTED_SHA" in
      ''|*[!0-9a-fA-F]*) disable_feature "payload hash must contain one 64-hex hash"; exit 0 ;;
    esac
    if [ "${#EXPECTED_SHA}" -ne 64 ]; then
      disable_feature "payload hash must contain one 64-hex hash"
      exit 0
    fi
    EXPECTED_SHA="$(printf '%s' "$EXPECTED_SHA" | tr 'A-F' 'a-f')"
    if ! HASH_OUTPUT="$(sha256sum "$PATCHED_APK" 2>/dev/null)"; then
      disable_feature "cannot hash payload APK"
      exit 0
    fi
    if [ "${HASH_OUTPUT%% *}" != "$EXPECTED_SHA" ]; then
      disable_feature "payload APK SHA-256 mismatch"
      exit 0
    fi
    if ! HASH_OUTPUT="$(sha256sum "$TARGET" 2>/dev/null)"; then
      disable_feature "cannot hash baseline APK"
      exit 0
    fi
    if [ "${HASH_OUTPUT%% *}" != "$BASE_SHA" ]; then
      disable_feature "active baseline APK SHA-256 mismatch"
      exit 0
    fi

    # Refuse to stack over another file mount, even if its bytes match the base.
    grep -F " $TARGET " /proc/self/mountinfo >/dev/null 2>&1
    MOUNT_CHECK=$?
    case "$MOUNT_CHECK" in
      1) ;;
      0) disable_feature "target already has a file mount"; exit 0 ;;
      *) disable_feature "cannot inspect existing mounts"; exit 0 ;;
    esac
    BOOT_ID="$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)"
    if [ -z "$BOOT_ID" ]; then
      disable_feature "cannot identify current boot"
      exit 0
    fi
    if ! chown 0:0 "$PATCHED_APK" || ! chmod 0644 "$PATCHED_APK" ||
       ! chcon u:object_r:system_file:s0 "$PATCHED_APK"; then
      disable_feature "cannot set payload owner, mode, or system_file label"
      exit 0
    fi
    if ! touch "$GUARD"; then
      disable_feature "cannot create boot guard"
      exit 0
    fi
    if "$BB" mount -o bind "$PATCHED_APK" "$TARGET"; then
      OWN_MOUNT=1
    else
      mount_failed "APK bind failed"
      exit 0
    fi
    if ! "$BB" mount -o remount,bind,ro "$PATCHED_APK" "$TARGET"; then
      mount_failed "read-only APK bind remount failed"
      exit 0
    fi
    # The token proves that this boot completed both mount operations.
    if ! printf 'mounted:%s\n' "$BOOT_ID" > "$GUARD"; then
      mount_failed "cannot record mounted boot guard"
      exit 0
    fi
    log "MOUNT_OK: verified APK bound read-only; waiting for boot health"
    ;;
  service)
    [ -e "$PATCHED_APK" ] || [ -L "$PATCHED_APK" ] || exit 0
    [ -f "$GUARD" ] || exit 0
    [ ! -e "$DISABLED" ] || exit 0
    BOOT_ID="$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)"
    [ -n "$BOOT_ID" ] || exit 0
    GUARD_TOKEN="mounted:$BOOT_ID"
    [ "$(cat "$GUARD" 2>/dev/null)" = "$GUARD_TOKEN" ] || exit 0

    i=0
    stable_seconds=0
    last_pid=""
    while [ "$i" -lt 120 ]; do
      [ -f "$GUARD" ] || exit 0
      [ ! -e "$DISABLED" ] || exit 0
      boot_completed="$(getprop sys.boot_completed 2>/dev/null)"
      current_pid="$(pidof com.android.systemui 2>/dev/null)"
      # Accept only one exact-name main process, never a pgrep -f match.
      case "$current_pid" in
        ''|*[!0-9]*) current_pid="" ;;
      esac
      if [ "$boot_completed" = "1" ] && [ -n "$current_pid" ] &&
         [ "$current_pid" -gt 0 ] 2>/dev/null && kill -0 "$current_pid" 2>/dev/null; then
        if [ "$current_pid" = "$last_pid" ]; then
          stable_seconds=$((stable_seconds + 1))
        else
          last_pid="$current_pid"
          stable_seconds=0
        fi
        if [ "$stable_seconds" -ge 20 ]; then
          # Hash only at the stable threshold, using this process's mount view.
          if ! EXPECTED_SHA="$(cat "$HASH_FILE" 2>/dev/null)"; then
            disable_feature "cannot read payload SHA-256 for process namespace check; guard retained"
            exit 0
          fi
          case "$EXPECTED_SHA" in
            ''|*[!0-9a-fA-F]*)
              disable_feature "invalid payload SHA-256 for process namespace check; guard retained"
              exit 0
              ;;
          esac
          if [ "${#EXPECTED_SHA}" -ne 64 ]; then
            disable_feature "invalid payload SHA-256 for process namespace check; guard retained"
            exit 0
          fi
          EXPECTED_SHA="$(printf '%s' "$EXPECTED_SHA" | tr 'A-F' 'a-f')"
          if ! HASH_OUTPUT="$(sha256sum "/proc/$current_pid/root$TARGET" 2>/dev/null)"; then
            disable_feature "process namespace APK unreadable for pid=$current_pid; guard retained"
            exit 0
          fi
          if [ "${HASH_OUTPUT%% *}" != "$EXPECTED_SHA" ]; then
            disable_feature "process namespace APK SHA-256 mismatch for pid=$current_pid; guard retained"
            exit 0
          fi
          if [ "$(pidof com.android.systemui 2>/dev/null)" = "$current_pid" ] &&
             kill -0 "$current_pid" 2>/dev/null; then
            [ "$(cat "$GUARD" 2>/dev/null)" = "$GUARD_TOKEN" ] || exit 0
            if rm -f "$GUARD"; then
              log "BOOT_OK: boot complete and main SystemUI pid=$current_pid stable for 20 seconds; process namespace APK hash verified; guard cleared"
            else
              disable_feature "could not clear healthy boot guard"
            fi
            exit 0
          fi
          last_pid=""
          stable_seconds=0
        fi
      else
        last_pid=""
        stable_seconds=0
      fi
      sleep 1
      i=$((i + 1))
    done

    disable_feature "boot health timed out after 120 samples; guard retained for next boot"
    ;;
  *) exit 2 ;;
esac
