# POCO F5 charging reporting candidate

Status: both native payloads installed after user approval. Controlled boot,
PC USB and short HVDCP wall-source observations passed with SELinux Enforcing.
The wall capture confirms source-side 9 V metadata and Samsung's basic HV flag,
with clearing after unplug. Source review confirms that this generic HV category
uses the ordinary charging tone; see `SYSTEMUI-AUDIO.md`. Delivered power remains
a separate check. The Android helper passed 15 cases.

`PROTOCOLS.md` records the official QC/PD/Mi-FC compatibility, pinned Xiaomi and
Lineage source evidence, matching live board properties and the remaining
adapter-specific PD/PPS negotiation checks.

The later user-requested AC/USB sound preference is a separate optional Add-ons
pack documented in `../charging-audio/README.md`; it does not change this bridge.

This is a reporting correction for the audited XMSROM API 37 build on marble.
It does not unlock 33 W, alter charger negotiation or bypass charging protection.
The initial wall test already negotiated HVDCP near 9 V. Its state of charge was
79–81%, so it does not establish what power the device can accept at lower charge.

The native QTI health executable reads battery-side current and voltage for the
two charger maximum fields. `patch_health.py` changes only those two read-only
path strings to existing USB source-rating nodes. All executable bytes remain
unchanged. This exact binary is specific to a wired-USB device configuration;
do not reuse it for other devices or independent wireless charging sources.

The AOSP callback in BatteryService omits Samsung's high-voltage classification.
`patch_services.py` sets only the basic HV flag when AC/USB is online, source
maximum current is positive and maximum voltage is at least 6 V. It clears the
flag for ordinary 5 V input and unplugged state, and never sets Samsung's
super-fast enums. It preserves the native app-launch policy in classes2.dex.

## Build

Use the pinned smali toolchain described in `../app-launch-policy/BUILDING.md`.
Supply the audited vendor executable and the native launch-policy services.jar,
not the workspace-root original JAR. Builders reject other baseline hashes.

```sh
python3 charge-reporting/patch_health.py \
  --input /path/to/audited/android.hardware.health-service.qti \
  --output charge-reporting/dist/android.hardware.health-service.qti

python3 charge-reporting/patch_services.py \
  --input /path/to/native-launch-policy/services.jar \
  --output charge-reporting/dist/services.jar \
  --classpath-file app-launch-policy/toolchain/classpath.txt \
  --work-dir charge-reporting/work/build
```

Outputs and disassembly work directories are ignored by Git. The framework
builder checks the complete class inventory, untouched methods and other archive
entries. The Android reflection harness tests the real assembled helper using
synthetic objects in a separate process; it never calls the live BatteryService
callback or changes actual battery state.

Read `VERIFICATION.md` before any deployment. **Do not restart the live health
service to test this ROM:** its Samsung health rebinding path crashed the system
process during the attempted reversible test. That test was rolled back before
the approved native installation. Charging controls are unchanged.

## Native integration and recovery

`integrate_native.sh` accepts only marble, API 37, slot `_b`, Enforcing SELinux,
read-only block devices and the exact file hashes in this source. It requires
a private mount namespace whose entire mount tree is non-propagating. Invocation
must explicitly make the tree recursively private:

```sh
BB=/data/adb/ksu/bin/busybox
SCRIPT=/data/local/tmp/xmsrom-charge-reporting-20261202/integrate_native.sh
"$BB" unshare -m /system/bin/sh -c \
  '/data/adb/ksu/bin/busybox mount --make-rprivate / && exec /system/bin/sh "$@"' \
  charging-native "$SCRIPT" health install
```

The commands run **on the audited rooted phone**, after backing up the original
files and partition data and staging the exact payloads. Repeat with `services
install` only after health installation exits zero. The original inode of each
file remains linked until a later verified boot. No module or runtime file bind
mount is needed. Perform a full reboot after both files are verified and both
filesystem/block devices are read-only.

Run the same wrapper with `health rollback` and `services rollback` to restore
the retained original inodes if validation fails. Then reboot. Before renaming,
the script can also recover an interrupted installation's redundant original
link and a complete known temporary payload; it refuses unknown partial files.
Do not finalize until new-boot runtime checks **and a stable 9 V source/flag
comparison** pass. Only then use `health finalize` and `services finalize` to
release the retained originals. Data backups remain in
`/data/adb/xmsrom_charge_reporting`; host partition backups remain private.

Any nonzero exit stops the sequence. Exit 91 means filesystem remount-RO failed;
92 means block RO restoration failed; 93 means the private view could not be
unmounted after RO restoration. Inspect and recover these states before reboot.
Never force block RO while the filesystem is still writable.

The app-launch-policy builder and original native installer retain their
historical audited hashes. Build the policy first, then this bridge. This bridge
changes only classes.dex; its input and output classes2.dex are byte-identical.
Do not use the historical policy installer to overwrite the combined JAR.
