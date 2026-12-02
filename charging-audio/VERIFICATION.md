# Charging audio verification — December 2, 2026

## Initial audio candidate and scope

- Baseline APK SHA-256:
  `e9e37a86708e0ff57723d62da515167f7e30f4561fb5be8f7fff1e0f9645fb00`.
- Candidate APK SHA-256:
  `7c0c7165b7d4662562ce288fc384bcaec29b13b101fe5f94b6991bd40993d45e`.
- Pack SHA-256:
  `d8687c59ca126653b94889ef69cfafafc53d51e2af4023bbde04cd23cd0e8c99`.
- Pack archive: 29,523,208 bytes; APK: 92,207,039 bytes.
- Only `classes3.dex` changes. Its 16,168-class inventory is retained; only
  `ChargingSound` differs. The original sound method gains a selector call and
  one static helper is added. Other methods, resource contents, original sound
  files, QS fixes, playback settings and vibration selection remain unchanged.
- Final Add-ons boot helper SHA-256:
  `545cf546e4f8fb839841949b68f1da12082ccd4020a1fb8baf2c5123842744ce`.

Original APK signer metadata is retained; this is not a freshly signed APK.
Acceptance on this modified ROM must be established on the device, separately
from ZIP, DEX and class comparisons.

## Focused checks

| Evidence | Result |
| --- | --- |
| Builder disassembly comparison, DEX/class/method inventory | Passed |
| APK entry inventory/CRC and DEX alignment | Passed |
| Actual candidate helper in a separate Android ART process | 24/24 passed |
| Final boot helper mocks: baseline/hash/guard/rollback/PID/namespace/BusyBox | 36/36 passed |
| Real controller with host-only staging: install/reinstall/remove/upgrade | 8/8 passed |
| Final thin installer ZIP CRC and exact final source/catalog contents | Passed |
| Existing installed Add-ons manifests | All 17 original manifests unchanged |

The ART cases cover AC and USB against both original sound choices, other plug
types, null context/intent, missing plug extra, and query exceptions. They prove
selection logic; they do not establish physical playback. An additional shell
process probe could not obtain a live sticky battery intent; it was removed
from the harness, and no live-query success is claimed from that probe.

Controller checks establish that the payload stays outside automatic mount
trees; reinstall preserves any retained old APK inode; failed removal preserves
manifest and recovery state; successful removal clears the audio feature; bad
payloads are rejected; ordinary pack paths and upgrade preservation still work.

## Installed Add-ons and first live activation

The pack was installed through the existing controller as `charging-audio`,
staged under `payloads/charging-audio`, and registered in its local catalog.
No separate KernelSU module was installed. System partition free space remained
19,132 KiB; the APK payload is on `/data`.

The first activation safely failed before restarting SystemUI: Android Toybox
accepted the bind but refused the read-only remount. The guard unmounted it,
disabled only the audio feature, and left the original APK visible in init,
zygote and SystemUI. A disposable-file probe reproduced Toybox exit 1 and proved
KernelSU BusyBox exit 0 with a read-only mount. The final helper explicitly uses
that BusyBox binary and refuses activation if it is absent.

The repaired live activation passed at 07:33 WIB. SystemUI restarted from PID
17078 to 8404; `system_server` 3779 and Health 2889 remained alive. The guard
cleared only after 20 stable seconds and a process-visible candidate hash check.
SELinux stayed Enforcing. A bounded read of the new process's mapped
`classes3.dex` header matched the candidate exactly:

```text
APK DEX payload offset: 0x38076bc
DEX Adler32: 9874fb7c
DEX header SHA-1: e7f534d52c180fefa68a919b433c17c32dbe1d5c
```

This establishes mapped candidate identity, not an audible AC connection test.
The live init bind was read-only; existing slave namespaces inherited the bind
before its remount flags. Normal-boot process-visible read-only flags were
independently verified below rather than inferred from this live test.

The charging correction and native app-launch policy files retained their
installed hashes:

```text
/system/framework/services.jar
8f74b35d2fc6011b73055dd2eb0a26621ed06cd265b2693e351a10e45ae13a65
/vendor/bin/hw/android.hardware.health-service.qti
6d28a9ef041e59eb5181ed6ac8718cb9d17032a31bf8f7b5a867d61c78375c3f
```

## Normal boot and real USB event

One normal reboot completed with boot ID
`bf3689cf-168f-45b4-af6f-65a2e858161d`. The ordinary Add-ons boot hook activated
the APK automatically; no manual namespace mount or SystemUI restart was used
after that reboot. The boot guard cleared at 07:36:58 WIB after confirming a
stable main SystemUI PID 5021 and its visible candidate hash. `system_server`
3766 and Health 2854 were alive; SELinux was Enforcing.

Independent post-boot reads established the candidate hash and **read-only**
file mount in init, zygote64 2749, system_server and SystemUI namespaces. A
second bounded mapped-Dex-header read in PID 5021 matched the same candidate
header. Thus both ordinary full-boot acceptance on this ROM and the normal boot
mount path were verified, with the original native ODEX/VDEX files retained.

A real USB connection was recorded at 07:36:55.969 WIB. The new SystemUI logged
`playSound : type = 1` at 07:36:56.660 and unchanged vibration `111` at
07:36:56.676. Source metadata remained USB, 500,000 µA / 5,000,000 µV. This
establishes runtime USB sound selection, not a human hearing confirmation or an
AC test. No battery-state simulation or charging-control write was used.

All 17 previous Add-ons manifests and the installed services/Health hashes
remained unchanged after boot; reboot-pending was cleared. The first host boot
monitor root command returned 255 immediately after ADB reconnected. Subsequent
root reads, the automatic guard log and mapped-header proof established the
successful boot without another reboot.

## Recovery and evidence

Device backup:
`/data/adb/xmsrom_addons/backups/charging-audio-20261202-072721/`.
It retains the original controller/boot hooks/catalog/cache, previous manifest
hashes, the first safely failed activation state, and a live rollback script.
The native SystemUI APK itself is not overwritten.

Detailed commands, exit statuses, logs and mapped-header evidence are retained
on the host under `/tmp/opencode/xmsrom-ac-charging-audio-20261202/`:
`build/`, `art-commands.json`, `module-checks/`,
`integration-controller-evidence.json`, `final-pack-verify.json`,
`install-commands.json`, `mount-tool-probe.txt`,
`activation-busybox-command.json`, `live-runtime-loaded-dex-proof.json`,
`reboot-commands.json`, `runtime-loaded-dex-proof.json`,
`runtime-loaded-apk-check.log`, `postboot-final-state.txt` and `final-state.json`.

The user subsequently confirmed physical AC/USB sound behavior. Expected existing logs are
`PowerUI.Sound: playSound : type = 2` for AC and type `1` for USB. AC sound `2`
with unchanged vibration `111`, correlated to the same genuine connection,
distinguishes this audio override from the original paired selector.

## Combined audio and cosmetic Now Bar candidate

The user requested installation of the existing double-bolt Now Bar icon for
AC, with the ordinary single bolt for USB. The combined candidate SHA-256 is
`5fd32e6436aa26af5f4f455cd7d7d4047b4653349fc33c41b1679f4bf1ba896f`
(92,211,135 bytes), built on the exact initial audio APK above.

Only `classes3.dex` changes relative to that audio APK. Its complete 16,168-class
inventory is preserved. Four visual classes differ:
`ChargerAnimationUtils`, `ChargerNowBarView`, `ChargerCoverNowBarView` and
`ChargingAnimationController$start$3`. The sound class remains unchanged.

The new pure selector takes the original animation charging type and the real
`AnimationSnapshot.plugType`. AC `1` selects drawable `0x7e081095` (two bolts),
USB `2` selects `0x7e081094` (one bolt), and other values call the unchanged native
selector. There are no sticky-intent queries, new receivers or battery writes
in the icon path. The existing fast/superfast drawable is reused without
modifying any resource entry.

Each main/cover view has a dedicated visual plug field. Four creation sites
seed it before attachment; the consumer refreshes all existing Now Bar cards
before dispatching the original UI action. This includes source-only snapshots
whose action remains `NONE`, and bypasses the existing null-Lottie-composition
gate for icon refresh. The original charging-type fields, policy, sound path,
vibration, progress animations, flip-cover path and measurements are preserved.

The actual combined APK passed **99 Android ART icon-selector cases**, including
AC/USB against nine original classifications, unknown inputs and repeated
AC/USB/other sequences. Its actual audio helper also passed all **24** existing
fallback/plug-selection cases again. These ran in separate Android processes
without simulating battery state. Source inspection independently checked the
four creation seeds, three existing-view refreshes and register lifetimes.

The first build stopped at intended/final method comparison because reassembly
removed one unreachable alignment `nop` before an array payload. No APK was
published from that build. The corrected final comparison permits only that
single guarded padding difference; method/field/class whitelists remain exact.
The successful build and failed evidence are retained separately.

Host evidence is under `/tmp/opencode/xmsrom-ac-nowbar-icon-20261202/`:
`verification-plan.json`, `host-before.json`, `before-device.txt`,
`intended-smali.patch`, `method-normalization-failure.diff`,
`build-final-command.json`, `build-final/report.json` and `art-commands.json`.
Physical AC rendering is a separate check from selector tests and DEX identity.

The rebuilt pack is 29,523,148 bytes, SHA-256
`256dce1ce195de050bad78bdcd4114acdfccd810ad8d3d41c8dc1e3cbfe20487`.
The thin installer SHA-256 is
`cccc2d211510771e3a99659810187f96c5e7c22737f39a7083f937a9ab02f6f9`.
Archive members, embedded APK/hash, installer CRC, final hooks and catalog bytes
were verified. The existing guarded helper remains SHA-256
`545cf546e4f8fb839841949b68f1da12082ccd4020a1fb8baf2c5123842744ce`;
its prior 36 guard cases and the unchanged controller's eight lifecycle cases
remain applicable.

The first deployment preflight exited before copying or replacing any payload:
Android mksh expanded the helper name `hash` as its built-in tracked-alias
command. A read-only shell trace identified this exact cause; native process
views and the old payload/catalog remained unchanged. The deployment helper
was renamed `file_sha256` and the read-only preflight passed before retry.

The repaired deployment completed at 08:24 WIB through the existing
`install_local charging-audio` controller. It verified the new payload hash
while all running process namespaces retained the old audio APK inode until
reboot. All 18 installed manifests (17 other packs plus this pack), both native
services/Health hashes and the other 18 cached catalog entries were preserved.
The optional pack remains outside the automatic `system/` mount tree.

The previous proven audio payload, its hash, catalogs, feature state and a
payload-restore script are backed up on the device at
`/data/adb/xmsrom_addons/backups/charging-nowbar-20261202-082430/`.
The recovery script is `restore-audio-payload.sh` in that directory; it restores
the previous sound-only payload atomically and requests a normal reboot.

The combined pack passed one normal reboot on **December 2, 2026**. At
08:26:50 WIB the guard logged `BOOT_OK`, verified the candidate hash from
SystemUI's namespace and cleared its marker. The new boot ID is
`5be54f5f-2f4f-4564-9fcf-7e05037e4ae4`; main SystemUI PID `5089` remained the
same at the final check at **08:30:10 WIB**. SELinux remained Enforcing and no
disabled or boot-guard marker remained.

Postboot checks found the candidate APK SHA-256 above in the init, zygote64,
system_server and SystemUI namespaces. Each APK bind was read-only. Reading the
mapped `classes3.dex` header from SystemUI matched the candidate header exactly,
including its checksum/signature, rather than merely finding the APK path in
the process maps. This confirms this combined candidate's acceptance on the
audited ROM; retained signer metadata alone is not evidence of acceptance.

The final check reverified all 18 installed manifests and unchanged native
services/Health hashes. Installed payload/hash metadata, guard/controller
helpers, module catalog and cache matched the staged files exactly. Both
catalogs retained the other 18 pack entries, and the backup still contained the
exact previously proven audio APK. No release was published and no commit or
push was made.

Additional evidence in the host directory above:
`pack-verify.json`, `install-commands.json`, `install-final-step-1.log`,
`boot-commands.json`, `reboot-check.log`, `runtime-check-command.json`,
`runtime-loaded-apk-check.log`, `runtime-loaded-dex-proof.json`,
`runtime-mapped-classes3-header.bin`, `postboot-final-command.json`,
`postboot-final-state.txt` and `final-state.json`.

The user subsequently confirmed the two-bolt Now Bar display. Single-bolt USB
appearance has not been separately confirmed. Selector tests and the successful
boot alone do not establish what was physically rendered. The user also
confirmed the earlier audio behavior; the combined candidate's sound code is
unchanged and its 24 selector cases passed again.

## Flashlight detail-panel compatibility candidate

The user reported that the ordinary one-tap flashlight tile worked, but
toggling the flashlight inside the long-press QS detail panel, or moving its
brightness slider, restarted SystemUI. A live capture on **December 2, 2026 at
20:09 WIB** recorded the real failure:

- `IllegalArgumentException: Camera0hasnoflashlight` raised from the Compose
  detail path's direct `CameraManager.turnOnTorchWithStrengthLevel` call.
- The camera service reports `FLASH_INFO_STRENGTH_MAXIMUM_LEVEL = 1` and
  default level `1` for camera 0, so strength control is not supported.
- The same detail panel hardcoded five slider levels and called the strength API
  without a capability or range check and without an exception handler.

That evidence framed the fix. It is not inferred from source alone, and the
legacy ordinary controller path was not the failing path.

- Baseline APK SHA-256 (installed combined audio/Now Bar candidate):
  `5fd32e6436aa26af5f4f455cd7d7d4047b4653349fc33c41b1679f4bf1ba896f`.
- Candidate APK SHA-256:
  `10a8e8c1b18d927ea803fa424893886f392af03fab916ca1ed695766c4d6d092`;
  92,215,231 bytes.
- `classes3.dex` SHA-256:
  `8cbe8c38d9bca9b3440a4761ef88a230320d2618bb2110c875f3b16fa27b0db8`.
- Pack SHA-256:
  `ccfa3e103fbd51b6b2cf8941cdccbf65152ae8c43df05fe9b51ecb36abc317ba`;
  29,523,736 bytes.
- Thin installer ZIP SHA-256:
  `e4eaad170c771f90bb8e887ad8207da91e8718fdbebd666236208a6ddde978db`;
  601,800 bytes.

The builder changed exactly three classes and added five static/instance helpers
to `SecFlashlightRepositoryImpl`; no fields were added. The detail toggle now
routes through a guarded helper that queries the supported maximum, treats less
than two levels as unsupported, clamps supported requests into range, and
catches `CameraAccessException` and `RuntimeException` before falling back to
ordinary `setTorchMode`. The brightness coroutine returns early when strength is
unsupported or rejected, before analytics/preferences. The Compose detail
content gates the existing slider `enabled` argument on the same capability
check, so the presentation and callbacks remain otherwise intact. The ordinary
tile and controller path are untouched.

`ChargingSound` and all four Now Bar classes are byte-identical to the installed
combined candidate, and the 16,168-class inventory and every other APK entry are
preserved. The stored signer metadata is retained; the APK is not freshly signed.

### Focused checks and runtime evidence

| Evidence | Result |
| --- | --- |
| Builder full inventory, exact whitelist and preserved-class checks | Passed |
| APK entry comparison | Only `classes3.dex` changed |
| ART helper/runtime harness against the candidate DEX | 107/107 passed |
| Real camera 0 metadata read (no torch write) | Maximum = 1, default = 1 |
| Torch writes during tests (`VALID_CAMERA_MODE_WRITES`) | 0 |
| Normal reboot and boot guard | `BOOT_AUTO_OK`, guard cleared |
| SystemUI namespace APK hash after reboot | Candidate `10a8e8c1...` |
| SELinux after reboot | Enforcing |
| Installed Add-ons manifests / native services and Health | All preserved |
| User test of normal tap and detail-panel toggle | No SystemUI restart |

The harness exercised clamp bounds, null managers/IDs, unsupported maximum 1,
invalid camera identities and contained service exceptions in a separate
Android process. It did not turn on a real torch. `REAL_CAMERA_0_MAXIMUM=1`
independently confirms the audited device's single supported level.

After installation the payload was mounted read-only in the SystemUI namespace,
and the process stayed at PID **5202** across the user's normal-tap and
detail-toggle tests; the boot ID did not change and the crash buffer contained
no SystemUI entry. On this hardware the brightness slider is therefore
intentionally disabled rather than pretending to provide adjustable physical
brightness. Its exact visual appearance was not independently captured; the
user confirmed the panel operates safely.

Recovery uses the preserved pre-install payload backup
`/data/adb/xmsrom_addons/backups/flashlight-20261202-204706`, whose
`restore-audio-payload.sh` restores the previous combined candidate and requires
a normal reboot.

### Source and catalog preparation after user confirmation

The user then authorized committing and pushing the source and catalog. Review
found a reversed conditional in `getXmsromTorchStrengthMaximum`: the
user-confirmed APK above returned fallback `1` for a reported maximum greater
than one. This did not change its behavior on the audited maximum-1 device, but
would incorrectly disable strength control on supported hardware. The source
now branches to fallback for `maximum <= 1` and retains any larger maximum.

The rebuilt artifact differs from the user-confirmed APK in exactly that one
conditional instruction in one helper. All other methods, classes, fields and
APK entries are preserved. The full original three-class whitelist and the
16,168-class inventory checks passed again.

| Prepared artifact | SHA-256 | Bytes |
| --- | --- | --- |
| SystemUI APK | `bea3b030640f0290ed35bb60473e9d0461276469db6b3df3ed9a7c94e165bc81` | 92,215,231 |
| `classes3.dex` | `42d8f60279a584078a2ee1e9ccd652c50b7d0144da05525b71cd502cfdcb2360` | 11,557,880 |
| `charging-audio.tar.xz` | `bdae6924d5da03026051cc42b9892f483547eed32a80462ea16cff47533ce7d1` | 29,523,740 |
| Thin installer ZIP | `05a4e5cb1c74502c9169ccd19927495822d61bcba74872d5e7d13aa235584237` | 601,801 |

`tests/test_flashlight_maximum.py` extracts the actual smali helper and changes
only its camera metadata type references to isolated Java fixtures. Assembly,
Java compilation and d8 passed. Its 21-case ART harness covers positive maxima,
invalid/null values and metadata exceptions; a separate temporary historical
`if-gt` mutation was prepared as a negative control. These fixture DEX files
have **not been executed**: ADB was disconnected at the attempted post-review
run. No new ART pass, boot test or installation is claimed for the rebuilt
artifact. The 107 ART cases and user-confirmed boot above apply to APK
`10a8e8c1...`; the phone was left on that proven version.

The catalog's archive size and hash refer to the rebuilt pack. The build report
is retained at `verification/2026-12-02/flashlight-build.json`. Source and catalog
pushes do not by themselves upload ignored pack archives to the configured
download host; the archive must be published there before a catalog install can
succeed. Previous `/tmp/opencode/` captures were lost in a host restart; later
build, installation and confirmation evidence is retained privately under the
workspace's `.xmsrom-backups/` directory.
