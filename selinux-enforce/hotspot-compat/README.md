# Native hotspot candidate — 3 December 2026

This guarded native-baseline build has passed the user's hotspot/5 GHz test.
The version and tested ZIP bytes remain unchanged as `v1.0.5-hotspot1`; this is
not a universal compatibility claim. The released `module/` tree and v1.0.4
archive remain unchanged. The candidate archive updates
the same `xmsrom_selinux_enforce` module to `v1.0.5-hotspot1` / versionCode 105.
It preserves the original policy, seapp contexts, audio assets, installer, action
and uninstall scripts. Add-ons and its charging payload are outside this change.

## Established cause and remaining uncertainty

Both older hotspot SELinux corrections are present in the installed v1.0.4.
The current failure additionally reaches Samsung's MAC-null default-SSID path.
`SemWifiApConfigStore.getMacAddressLastDigits(int)` logs a random fallback but
returns null. The parser then returns its caller's error marker. Regeneration
with an unavailable MAC produces `XXXX`, skips saving, and repeats on later
reads. The captured Samsung database contains the error SSID and a completed
migration marker; database integrity checks pass. Credentials remain private.

The patch changes only that terminal null branch to call the existing
`getRandomDigits(count, 0L)` implementation, preserving its existing SecureRandom
and uptime seed semantics. It introduces no fields, methods, fixed SSID, fake
MAC, settings-store writes, band/country changes or SELinux relaxation.
Ordinary valid MAC paths and the existing JDM fallback retain their behavior.

The user subsequently confirmed that hotspot works, including 5 GHz. A postboot
readback independently verified the patched JAR, successful boot guard clearance,
SELinux Enforcing and a connected client at 5765 MHz. See the
[postboot verification](../verification/2026-12-03/VERIFICATION.md).
This does **not isolate every cause of the earlier custom-save failure** or
independently prove DHCP, internet access, a separate cross-reboot SSID test or
6 GHz support. The old verification established tethering state/domain and
explicitly left client connectivity unverified; it did not cover this JAR fix.

## Build

Use the existing pinned smali/dexlib2 3.0.9 classpath, a JDK and the exact native
input JAR. The Quick Share variant is deliberately refused by this candidate.
Use new output and work-directory paths:

```sh
python3 selinux-enforce/hotspot-compat/patch_service.py \
  --input /path/to/native/semwifi-service.jar \
  --output /path/to/new/semwifi-service.jar \
  --work-dir /path/to/new/build-directory \
  --classpath-file /path/to/pinned/classpath.txt

python3 selinux-enforce/hotspot-compat/build_candidate_zip.py \
  --payload /path/to/new/semwifi-service.jar \
  --output selinux-enforce/dist/xmsrom-selinux-enforce-v1.0.5-hotspot1.zip

python3 selinux-enforce/hotspot-compat/test_guard.py
```

Artifact identities:

| Artifact | SHA-256 |
| --- | --- |
| Native input JAR, 6,689,339 bytes | `532299da56c2bf307f1edde5a880aed4d8576166f95e3a0f52812baa00f6cd43` |
| Audited candidate JAR | `ccf19611aed94dbe9469d29b7ce90babd0ac301db7c6c81d918138baf91f5753` |
| Candidate ZIP, 2,465,942 bytes | `f575779727dce396ee93e1a19215f1f17628a6618335ca2aa06d87e18901600a` |

The builder checks all 5,077 classes, exact method scope, unchanged other class
content, the archive entry inventory, and unchanged non-DEX entry bytes.
Output is valid standalone DEX 039. DEX serialization makes some trailing static
false/null/zero initial values implicit; these equivalent changes are enumerated
separately in the report. No other method or nondefault field value may change.
The rebuilt JAR is required to equal the ART-tested candidate hash.

## Evidence before installation

- Actual unmodified JAR executed in a standalone ART process: null provider
  returns null for requested lengths 3, 4 and 6. A synthetic valid MAC returns
  the expected suffix. Ordinary AOSP configuration build/copy checks pass.
- Actual candidate JAR executed in the same isolated setup: null provider returns
  decimal strings of lengths 3, 4 and 6; the valid-MAC control remains correct.
  These probes use only their own in-process fixtures, without a Context,
  service setter, hotspot toggle, saved-configuration or credential access.
- Extracted production-method fixture passes 22 assertions, including valid MAC,
  non-JDM missing MAC, and existing JDM branches. An earlier uncaught baseline
  assertion ended with signal 137; it is not used as negative-control evidence.
  The actual original-JAR probe provides the failing baseline directly.
- Fifteen isolated guard tests cover early arming, current/pending/disabled
  module conflicts, independent rollback, existing mounts, unreadable mount
  inventory, wrong hashes/API, partial mount failures, namespace mismatch,
  old-boot tokens, healthy acceptance and timeout. The tests rewrite paths into
  a temporary fixture and do not mount or modify a live device.
- Focused independent review found no blocker in the helper and ZIP builder.

Raw device dumps, the pre-change module/configuration backups and detailed build
logs remain private local evidence. Committing these build sources does not
publish the ignored ZIP or create a GitHub release.

## Activation, acceptance and recovery

The JAR stays outside `system/` and is mounted read-only only before system_server
starts. The helper pins API, both hashes and the native baseline. It refuses
recognized competing semwifi payloads, including Quick Share, in `modules` and
`modules_update`, even if a staged module is disabled. It also refuses an existing
target file mount and unreadable inventories. Arbitrary scripts mounting another
JAR later remain unsupported; this is not universal overlay detection.

An independent guard is flushed before the mount. The current boot is accepted
only after boot completion, a stable exact system_server PID/start time for 20
seconds, and the expected JAR hash through that process's root. This establishes
deployment health, not functional hotspot acceptance or executed bytecode.
An uncleared guard disables only this candidate on the next boot; the existing
SELinux policy and Add-ons remain independent. Ordinary reinstall does not clear
the feature's failed-boot guard or disabled marker.

After activation, use the user's chosen SSID and password. Check save/readback,
toggle off/on and reboot/readback, then scan and connect from a second phone.
Check association/DHCP and internet separately. Preserve the existing band,
country and configuration stores while testing. The development PC has no Wi-Fi
radio, so its scan cannot verify RF visibility.

To disable only the candidate, create the following marker with root, then
reboot. Do not treat a live unmount as rollback after system_server has loaded:

```sh
mkdir -p /data/adb/xmsrom_selinux/hotspot-compat
touch /data/adb/xmsrom_selinux/hotspot-compat/disabled
reboot
```

Full module rollback is reinstalling the preserved v1.0.4 ZIP and rebooting.
Keep the candidate filename distinct from the stable v1.0.4 release.
