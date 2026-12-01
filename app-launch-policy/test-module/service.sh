#!/system/bin/sh
umask 077
MODDIR="${0%/*}"
STATE=/data/adb/xmsrom_app_policy_test
[ -f "$STATE/boot_pending" ] || exit 0
log() { printf '%s %s\n' "$(date +%H:%M:%S)" "$*" >> "$STATE/boot.log"; }

# One test-boot deadline, not a persistent background app monitor.
attempt=0
while [ "$attempt" -lt 75 ]; do
  if [ "$(getprop sys.boot_completed)" = 1 ] && [ -n "$(pidof system_server)" ]; then
    sleep 10
    if [ "$(getprop sys.boot_completed)" = 1 ] && [ -n "$(pidof system_server)" ]; then
      cat /proc/sys/kernel/random/boot_id > "$STATE/boot_ready"
      rm -f "$STATE/boot_pending"
      log 'Healthy completed boot; framework test guard cleared'
      exit 0
    fi
  fi
  attempt=$((attempt + 1))
  sleep 2
done
touch "$MODDIR/disable"
log 'ROLLBACK: boot deadline exceeded; overlay disabled, rebooting to original'
sync
reboot
