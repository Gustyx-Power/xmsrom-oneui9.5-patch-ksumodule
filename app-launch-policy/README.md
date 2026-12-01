# App launch policy for ROM maintainers

A transparent activity launch restriction for the exact package
`gr.nikolasspyr.integritycheck`. When a guarded launch is denied, the reference
implementation requests this visible message:

> Aplikasi ini diblokir oleh kebijakan XMSROM.

ROM maintainers can adapt the policy and localize the message for their own
projects. The documentation covers porting to AOSP-based ROMs and OEM forks;
the shipped patcher and deployment scripts support only the audited Samsung
framework described below. There is no universal `services.jar` or installer.

## Start here

- [Cross-ROM porting guide](PORTING.md): source integration, OEM binary ports,
  notification handling, ROM-image integration and a validation matrix.
- [Building and host tests](BUILDING.md): dependencies, the reference builder,
  output checks and reproducibility limits.
- [Public verification](verification/README.md): tested scope and known gaps.
- [Device-specific native integration](SYSTEM-INTEGRATION.md): the audited
  ext4 maintenance procedure, not instructions for arbitrary devices.

## Behavior and boundaries

The matcher uses exact, case-sensitive `String.equals`. Null and other package
names are allowed by this policy. It evaluates the **resolved destination** of
an activity or task, not an untrusted caller-supplied package string.

The reference denies normal activity starts, reopening from Recents and the
identified task-fronting entry point. It preserves the existing cancellation,
options, lock and Binder-identity cleanup for each guarded route. It does not
intentionally crash an app or `system_server`.

Installation remains available. This is not a service/network sandbox, an
uninstaller, a Play Integrity modification, or a guarantee against every
internal resume path. A renamed package or a root user changing the framework
is outside its scope. The package remains installed and its data is retained.

This repository does **not** establish allegations about the application's
telemetry or malicious behavior. The restriction is an explicit ROM policy.
Maintainers should explain it in their release notes and use a neutral,
localized notice rather than presenting an intentional denial as an app defect.

The reference writes local diagnostic denial logs under `XmsromAppPolicy` on
each matching invocation. Samsung's toast deduplication does not rate-limit
those logs. No telemetry collector or upload mechanism is added by this patch.

## Compatibility

| Target | What is provided | Validation status |
| --- | --- | --- |
| Audited XMSROM OneUI framework, Android 17 / API 37 | Hash-pinned builder, smali helper and device-specific integration script | Build, ART, predicate, native boot, launcher/ADB denial and visible toast tested |
| Other Samsung/OneUI builds | Porting method and reference implementation | Requires new anchors, hashes, framework checks and device tests |
| AOSP-based ROMs and other OEM forks | Source-level design and porting/validation guide | No ready-made port or compatibility claim |

The tested native installation replaced the physical system JAR and removed
the temporary app-policy module. Other ROMs should integrate their own port
through their normal source/image build pipeline. KernelSU is not part of the
policy's framework runtime dependencies; it was used for the audited device's
maintenance tooling.

## Reference implementation

The original input SHA-256 is pinned to:

```text
a53829c8bb9b865b2c73d318edd6ca40c32d9e606d314624e312b972e1351acb
```

Only `classes2.dex` changes. The reference builder preserves all 9,957 classes,
changes three original methods and adds two helpers in `ActivityStarter`.

| Audited hook | Resolved identity | Denial cleanup |
| --- | --- | --- |
| `ActivityStarter.checkStartActivityAllowedByEDM` | `ActivityInfo.packageName` | Existing caller result/options abort; internal result 102 |
| `ActivityTaskSupervisor.startActivityFromRecents` | Top nonfinishing activity, then dormant-task `realActivity` fallback | Abort options, release monitor, restore priority/tracing; internal result 102 |
| Full `ActivityTaskManagerService.moveTaskToFrontLocked` overload | Same task helper | Existing options abort and Binder-identity restoration; void return |

These are **Samsung reference hooks**, not stable APIs or universal method
signatures. The toast helper calls Samsung's `RestrictionToastManager`; AOSP
and other forks need their own notification implementation. An uninitialized
toast manager can deny a launch without showing a notice, and a caught toast
`RuntimeException` does not allow the launch.

Files:

- `patch_services.py`: exact-baseline patching and preservation checks.
- `DexOverlay.java`: retains original ClassDefs while replacing three classes.
- `smali/ActivityStarter-xmsrom.smali`: reference package/task guards and toast.
- `tests/`: host regression tests and the isolated Android predicate smoke test.
- `integrate_system.sh`: audited-device maintenance only.
- `test-module/`: historical recovery-backed overlay test; not the final setup.

Compiled framework JARs, partition images, device backups, raw device logs and
home-screen captures are excluded from Git. The public verification summary
records results without device identifiers or personal host paths. See the
repository [license](../LICENSE); dependency projects retain their own notices.
