# AC charging sound and Now Bar icon preference

Optional `charging-audio` pack in the existing OneUI Add-ons manager. On the
audited POCO F5 / XMSROM build it chooses the existing Fast charging sound for
Android AC input, regardless of voltage or power, and the ordinary sound for
Android USB input. AC also selects the existing double-bolt Now Bar drawable;
USB selects the ordinary single-bolt drawable. All files are staged on `/data`; the native SystemUI remains
the fallback when the pack is removed or its guard refuses activation.

| Current Android plug identity | Sound message | Now Bar icon |
| --- | --- | --- |
| AC (`1`), including ordinary 5 V AC | Fast (`2`) | Two bolts |
| USB (`2`), regardless of charging classification | Ordinary (`1`) | One bolt |
| Wireless, dock, unplugged or unknown | Original selection | Original selection |
| Missing context/intent or query failure | Original selection | Actual animation snapshot governs the icon |

The same optional pack also makes the flashlight QS detail panel safe on
hardware that reports only one torch brightness level. The detail on/off toggle
then uses the ordinary torch path, and the brightness slider is disabled instead
of sending an unsupported strength request that restarted SystemUI. The ordinary
one-tap tile is unchanged; see the flashlight section of
[VERIFICATION.md](VERIFICATION.md).

These are sound and cosmetic icon preferences. They do not change charging classification, text,
power negotiation, current limits, battery protections, or vibration patterns.
Existing charging-sound settings and playback conditions still apply. The sound
theme is retained, including themed Fast variants. It does not force another
sound when the original animation controller suppresses a repeated connection.
The double-bolt drawable is shared by fast/superfast classifications in this
ROM; displaying it does not establish a negotiated charging protocol or power.

## Exact baseline and build

Input SystemUI APK SHA-256:
`e9e37a86708e0ff57723d62da515167f7e30f4561fb5be8f7fff1e0f9645fb00`.
This input already includes the native QS and EdgeLighting fixes. The audio builder
changes only `ChargingSound.playSoundAndVibration` and adds one read-only helper
in the same class. All 16,168 classes in classes3.dex are retained; all other
classes and APK entry contents are compared against the baseline.

The second builder accepts only the exact verified audio APK
`7c0c7165b7d4662562ce288fc384bcaec29b13b101fe5f94b6991bd40993d45e`.
It changes four visual classes, preserves `ChargingSound` exactly, and uses
`AnimationSnapshot.plugType` without writing any snapshot or charging-type field.
Both new-card attachment and source-only snapshots refresh main/cover Now Bar
icons. Existing policy decisions, the flip-cover path and progress Lottie
selection are preserved.

The third builder accepts only the exact combined audio/Now Bar APK
`5fd32e6436aa26af5f4f455cd7d7d4047b4653349fc33c41b1679f4bf1ba896f`.
It changes three Compose flashlight classes and adds five helpers to
`SecFlashlightRepositoryImpl`, preserving `ChargingSound`, all four Now Bar
classes and every other class and APK entry.

```bash
python3 charging-audio/patch_systemui.py \
  --input qs-perf/staging/system/system_ext/priv-app/SystemUI/SystemUI.apk \
  --output /path/to/audio-only.apk \
  --classpath-file /path/to/google-smali-classpath.txt \
  --work-dir /path/to/new-audio-build
python3 charging-audio/patch_nowbar.py \
  --input /path/to/audio-only.apk \
  --output /path/to/combined.apk \
  --classpath-file /path/to/google-smali-classpath.txt \
  --work-dir /path/to/new-icon-build
python3 charging-audio/patch_flashlight.py \
  --input /path/to/combined.apk \
  --output charging-audio/dist/SystemUI.apk \
  --classpath-file /path/to/google-smali-classpath.txt \
  --work-dir /path/to/new-flashlight-build
python3 charging-audio/build_pack.py \
  --report /path/to/new-flashlight-build/report.json
```

The final command builds only `addons/dist/packs/charging-audio.tar.xz`, updates
that catalog entry and rebuilds the existing thin Add-ons installer. It does not
upload a release. Build with the existing pinned Google smali/dexlib2 3.0.9
toolchain used by `app-launch-policy`.

Only the stored classes3.dex payload is replaced in the APK; untouched entry
bytes and original signer metadata are retained. **Retaining the signing block
does not make modified APK content cryptographically valid.** This is exclusively
for the audited modified system image, not a normally installable signed APK.
No signing keys, signature-enforcement settings or platform permissions change.

## Activation and recovery

The Add-ons boot helper checks Android API 37, the exact underlying APK hash,
payload hash, file metadata and absence of a pre-existing file mount. It binds
only the staged APK read-only using KernelSU BusyBox and uses an audio-specific
boot guard. It refuses activation if that BusyBox binary is unavailable. The payload
lives under the module's `payloads/charging-audio/`, outside `system/`, so an
external automatic mount engine cannot bypass those checks. The service
clears the guard only after boot completion, a stable main SystemUI process
for 20 seconds, and the candidate APK hash visible in that process's namespace.
A retained guard disables only this sound/icon override on the next
boot; other Add-ons and the native app-launch policy remain independent.

Install through the existing controller's `install_local` command for a local
archive, or through the catalog after an explicitly published release. Removing
the pack in Add-ons takes effect after reboot and restores the native selection.
An audio guard failure is logged under
`/data/adb/xmsrom_addons/charging-audio/boot.log`.

## Verification

The actual candidate helper passed 24 Android ART cases covering AC, USB, other
plug types, both original sound choices, missing context/intent/extra, and query
exceptions. Test context code runs in a separate process and does not simulate
battery broadcasts or modify real battery state. Live activation and audible
confirmation are separate from those selection tests.

The initial audio pack also passed a normal reboot: SystemUI mapped the candidate
DEX, its APK bind was read-only in all inspected namespaces, and SELinux stayed
Enforcing. A real USB event selected ordinary sound message `1`; physical AC
playback was subsequently confirmed by the user. The combined icon candidate's
verification is recorded separately below the initial audio evidence.

The combined sound/icon pack passed 99 icon-selector cases and all 24 audio
cases, then a normal reboot on December 2, 2026. SystemUI mapped its candidate
DEX, the APK remained bound read-only in all four inspected process namespaces,
the boot guard cleared and SELinux stayed Enforcing. Native services/Health
hashes, all 18 installed manifests and the other catalog entries were preserved.
The user confirmed the two-bolt Now Bar display; single-bolt USB appearance was
not separately observed.

The flashlight compatibility candidate was built on that verified combined APK.
It passed 107 ART cases, including a real read of camera 0's single supported
strength level with zero torch writes, plus a normal reboot with the new payload
mounted read-only and SELinux Enforcing. The user confirmed that the normal tile
and the detail-panel toggle no longer restart SystemUI. On this hardware the
detail brightness slider is intentionally disabled; adjustable physical
brightness is not claimed.

Before the authorized source/catalog push, review corrected one reversed
conditional for hardware reporting more than one strength level. The current
rebuilt APK is `bea3b030...` and its catalog hash matches the rebuilt pack. It
has passed the full build/scope checks; its additional 21-case metadata fixture
is assembled but not yet run in ART because ADB disconnected. The installed,
user-confirmed APK remains `10a8e8c1...`. See the final section of the
verification document for the distinction and current artifact hashes.

See [VERIFICATION.md](VERIFICATION.md) for artifact hashes, installed-state
evidence, recovery location and physical icon confirmation status.
