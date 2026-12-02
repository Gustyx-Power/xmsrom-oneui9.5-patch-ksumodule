# Charging reporting evidence path

The December 2 investigation establishes HVDCP negotiation near 9 V with the
user's 45 W adapter, at 79–81% battery. It does not establish 33 W delivery.
Driver source-current readings are telemetry, not an external power-meter test.

Two corrections are under validation:

1. The exact QTI health executable reads battery/current_now and battery/voltage_now
   for **charger maxima**. Replace only those read-only path strings with the
   available usb/current_max and usb/voltage_max nodes. Preserve every executable
   section and all actual battery telemetry and charging controls.
2. The AOSP BatteryService callback leaves Samsung's high-voltage field at zero.
   Derive only its basic HV flag from a connected wired source, positive source
   current limit and source voltage rating of at least 6 V. Reset it on unplug,
   missing ratings and ordinary 5 V USB. Leave vendor super-fast enums unset.

The parent owns validation. An independent source reviewer checks each boundary.
Builders refuse any input other than the audited device baseline. DEX round-trip
checks must preserve all classes except the AOSP callback, all its other methods,
and all other JAR entries, including the native launch-policy DEX.

For native deployment: retain original files and labels, then compare reported
maxima with sysfs on PC USB after a controlled boot. Battery voltage/current must remain
battery-side measurements; SELinux must remain Enforcing and system_server
stable. Validate the final helper on Android with disconnected, ordinary USB and
wired HV cases. Test the combined payload after boot; inspect charger broadcasts
and service health. At 5 V, a successful comparison does not alone prove voltage
node access: the existing HAL falls back to 5 V if access fails. Require a stable
9 V comparison and inspect SELinux denials before closing runtime validation.

Wall-charger validation requires a second physical connection. A charging-power
claim needs a comparable lower-state-of-charge test; a corrected label alone is
not evidence of 33 W. Do not change current limits, thermal configuration,
charging authentication, fast-charge settings or charger-protection controls.

## Current result: native installation and wired-source metadata validated

- Both exact-baseline builders passed. The native patch changes 38 data bytes;
  every executable section is identical. The JAR changes only classes.dex and
  one callback among 9,982 classes; the native launch-policy DEX is byte-identical.
- The harness executed the **actual candidate callback helper** in a separate
  Android ART process: 15 cases passed, including the 6 V boundary, wired-source
  selection, zero/negative current, 5 V, 9 V and unplug with stale maxima.
- The reversible native live-restart test **failed**. At 02:15:51 device time on
  December 2, HealthServiceBinder threw NoSuchElementException because the
  Samsung ISehHealth service was unavailable during rebinding. system_server and
  the interface restarted. Candidate execution and correct runtime maxima were
  not established; do not record this test as successful.
- Cleanup of the failed live-restart test removed the temporary mount and
  restored the original health hash. The system recovered with SELinux Enforcing.
  Do not repeat the live health-service restart on this ROM.
- The user then approved installing both candidates and a full reboot. Host
  backups contain the original files and a compressed, raw-hash-verified vendor
  partition image; device backups and retained original inodes remain available.
  The native installer passed 12 focused control-flow and failure-recovery tests,
  two shell syntax checks, and independent review of its privacy/recovery guards.
- Native installation completed with both files hash-verified, correct ownership,
  permissions and SELinux labels. Both filesystem checks (`e2fsck -fn`) exited
  zero with the underlying block devices restored to read-only. No module or
  file overlay is used for either charging payload.
- The full reboot completed on December 2 at approximately 02:30 device time.
  New boot ID: `be43cee0-1854-4195-a7c6-4346412fe89b`. The running health process
  maps the patched executable. Both installed hashes match the built candidates.
- The first automated check reached boot_completed shortly before the existing
  SELinux service enabled Enforcing, so that early assertion failed. The existing
  SELinux boot log records successful enforcement at 02:30:39 and BOOT_OK at
  02:30:42. A later direct read confirmed Enforcing, the same system_server,
  Health and SystemUI PIDs, and no Health-domain denials in the inspected log.
  No charging patch or validation command changed SELinux mode.
- Under Enforcing, PC USB source maxima, the direct Health HAL result and
  BatteryService agree at 500,000 microamps / 5,000,000 microvolts. Battery
  telemetry remains separate. Samsung broadcasts correctly retain generic-HV
  false and charger type zero for this ordinary USB input.
- The original app-policy denial test still returns activity error 102 for the
  installed target; the native launch-policy DEX remains byte-identical. The
  preserved boot PIDs are system_server 3779, Health 2889 and SystemUI 5034.
- A known Samsung svcagent string-index exception is present as in the earlier
  baseline. No system-process crash was observed after the controlled boot.
- The completed post-install wall capture covers 02:35:45–02:50:37 on December 2.
  Four source samples report approximately 8.91–8.94 V measured input, a 9 V
  source maximum, HVDCP and quick_charge_type 1. A direct HAL snapshot reports
  source maxima 1,300,000 microamps / 9,000,000 microvolts under Enforcing;
  seven distinct Samsung broadcasts report charger_type 1 and hvc true. This
  rules out the native HAL's voltage-access-denied 5 V fallback for that snapshot.
- Unplugged observations clear both HAL maxima to zero and the broadcast HV flag
  to false. Repeated 9 V connections are observed, but their duration is short;
  the capture does not establish a sustained two-minute charging plateau or
  distinguish manual reconnection from automatic input loss.
- The device remains on the same boot with system_server 3779 and Health 2889
  at the 05:14 follow-up, SELinux Enforcing. The temporary collector exited zero.
- Active SystemUI source review resolves the sound distinction: only charging
  types 3/4/5 select ChargingStarted_Fast.ogg. Generic HV type 2 selects the
  ordinary tone. The inspected slow gate tests charge_type 2, not zero. See
  `SYSTEMUI-AUDIO.md`; the observed sound does not refute the captured HVDCP/HV
  state. The reporting correction does not alter sound or fabricate a higher
  category. The user's later optional AC/USB audio preference is documented
  separately in `../charging-audio/README.md`.
- Pending: a sustained charging-power test and retained-inode cleanup when
  validation is closed. Delivered 33 W remains unproved; this wall capture was
  at 84% battery and is unsuitable for establishing maximum charging power.
