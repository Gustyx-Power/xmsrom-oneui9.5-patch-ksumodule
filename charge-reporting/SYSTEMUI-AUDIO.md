# Charging sound classification in the audited SystemUI

The SystemUI APK active during the initial audit was independently matched to SHA-256
`e9e37a86708e0ff57723d62da515167f7e30f4561fb5be8f7fff1e0f9645fb00`.
These findings apply to this artifact, not every Samsung firmware version.

In `classes3.dex`, `ChargingSound.playSoundAndVibration()V` has code_item
`0x623724`. At method-relative byte offsets `0x007a` through `0x00b0`, it loads
charging type and selects sound message 2 only for types 3, 4 or 5. Every other
type selects sound message 1. Generic wired HV is charging type 2 in the audited
repository path, so it retains the ordinary sound.

`SoundPathFinder.getDefaultChargerConnectionPath(Z)`, code_item `0x623d98`,
constructs `system/media/audio/ui/ChargingStarted.ogg` for false and
`system/media/audio/ui/ChargingStarted_Fast.ogg` for true. `getSoundPath`,
code_item `0x623dcc`, maps sound messages 1 and 2 to those false/true arguments.
The current sound theme is Galaxy, which selects these default paths. Both
files exist on the device and have different contents. A charging-sound name
containing Fast does not mean all high-voltage charging selects that file.

`BatteryStateRepository.updateState(Intent)`, code_item `0x5f7af4`, computes
the inspected slow-charging flag as `isBootCompleted && charge_type == 2`
at bytes `0x00f6` through `0x0106`. Constructor mapping confirms that flag's
destination. The AOSP callback's charge_type 0 does not itself trigger this
slow-charging gate. The previous uncertainty about that specific comparison
is resolved; other connection gates remain separate.

The post-install capture independently shows HVDCP with measured USB input
approximately 8.91–8.94 V, direct Health source maxima 1,300,000 microamps /
9,000,000 microvolts, and Samsung broadcasts charger_type 1 with hvc true.
Those inputs select generic HV charging, which is consistent with the ordinary
tone. This establishes neither delivered 33 W nor Samsung Super Fast Charging.

Playback also depends on charging-sound settings and common audio conditions.
The charging-animation transition code can skip steady charging for the same
plug type. Complete replay behavior was not established; do not promise a second
tone solely because voltage classification changes after connection.

The ordinary tone for generic HV matches this selector. No audio, SystemUI enum
or charger-control modification was made during the initial review. The
reporting correction continues to describe the observed input.

The user subsequently requested an audio preference: AC uses the Fast tone at
any power; USB uses the ordinary tone. The separate optional
`../charging-audio/README.md` pack implements that preference using actual plug
identity, without changing the charger category or vibration. The original
selector documented above remains the native fallback.

On December 2, 2026 the optional pack was installed and passed a normal reboot;
the process-mapped candidate DEX and a real USB ordinary-sound event were
verified. Physical AC playback remains for confirmation. Detailed evidence is
in `../charging-audio/VERIFICATION.md`.

The same optional pack now also has an independent cosmetic Now Bar icon
selector: snapshot AC plug `1` chooses the existing double-bolt drawable and
USB plug `2` the single-bolt drawable. Other plug identities retain the native
icon selector. This reads `AnimationSnapshot.plugType`, refreshes existing cards
before UI action dispatch, and leaves charging classification, text, progress
animations, measurements and the sound path unchanged. Its separate build and
device verification are recorded in the same verification document.
The combined pack passed 99 icon and 24 audio ART cases and a normal reboot on
December 2, 2026, with its candidate DEX mapped by SystemUI, read-only APK binds
and SELinux Enforcing. The user confirmed the two-bolt display; single-bolt USB
appearance has not been separately confirmed.

The optional pack additionally fixed the flashlight QS detail panel. A captured
crash showed camera 0 raising `IllegalArgumentException: Camera0hasnoflashlight`
from the Compose detail path's direct torch-strength call; the camera service
reports only one supported brightness level. The pack now routes the detail
toggle through a guarded ordinary torch path and disables the unsupported
brightness slider, while leaving the working one-tap tile and the charging
audio/icon behavior untouched. Its candidate, ART cases and reboot evidence are
recorded in `../charging-audio/VERIFICATION.md`.
