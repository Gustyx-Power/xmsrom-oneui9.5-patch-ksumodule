# Porting the launch policy to another ROM

This guide is for ROM developers working on their own framework source or
authorized firmware build. The goal is a transparent, exact-package activity
launch denial with a visible explanation. It is not a universal binary patch.
The only device-tested implementation in this repository is the Samsung/API 37
reference listed in the [verification summary](verification/README.md).

## 1. Define the policy boundary

Keep the decision small and separate from Android control flow. For example,
this pure Java predicate is independent of Samsung classes:

```java
static boolean isBlockedPackage(String resolvedPackage) {
    return "gr.nikolasspyr.integritycheck".equals(resolvedPackage);
}
```

This is a predicate example, not a complete framework patch. Decide where your
ROM stores policy configuration, localized resources and release documentation.
Do not expand the match to substrings, app labels, signing identities or similar
package names without treating that as a separate behavior change.

Use the package of the **resolved ActivityInfo or resolved task activity**.
Checking only the caller, an Intent's explicit package, or a launcher icon can
miss alternate launch routes. Handle null information without dereferencing it.

The reference does not disable packages, erase data, intercept network traffic,
alter integrity verdicts or intentionally generate crashes. Document that
boundary and the visible message for users. Its rationale does not depend on
an unverified allegation about the target application's behavior.

## 2. Integrate into a source-built ROM

Work against the exact Android/OEM revision you ship. From an Android source
checkout, these searches help locate the implementation:

```sh
rg -n 'class ActivityStarter|START_ABORTED' frameworks/base/services
rg -n 'startActivityFromRecents|moveTaskToFront' frameworks/base/services
rg -n 'RESULT_CANCELED|ActivityOptions.abort|SafeActivityOptions.abort' \
  frameworks/base/services
```

Use the source to trace each entry to its existing denied/aborted path. Method
locations and behavior differ by branch; older trees may use different package
or task-management structures. Samsung's `checkStartActivityAllowedByEDM` is not
an AOSP hook to assume exists.

Implement three responsibilities in your tree:

1. **Normal starts:** evaluate the destination after resolution and before
   entering irreversible launch work. Route a denial through the branch's
   established abort path, including any canceled activity result and options.
2. **Existing tasks:** trace Recents and task-fronting paths that may bypass a
   new activity start. Resolve the relevant top nonfinishing activity; inspect
   your branch's task/root fallback for dormant tasks and mixed-package tasks.
3. **Notice:** request a ROM-owned, localized policy message through an existing
   safe UI mechanism. Keep this request separate from the denial decision.

Preserve lock ownership, priority boosts, layout deferrals, tracing and cleared
Binder identities. Never paste a return in the middle of a protected section
without restoring its state. Use your branch's symbolic result and external
result handling; the reference's numeric **102** and observed `am` exit status
are not universal requirements.

Do not hold window/task-management locks while directly performing UI work or
new blocking IPC. Post the notice through a verified handler and appropriate
system/UI context. AOSP and other OEM forks need a real replacement for
Samsung's `RestrictionToastManager`, not a copied call to an absent class.
Define behavior during early boot, handle notification failure without
accidentally allowing a denied launch, and consider duplicate notices and local
log volume separately. Validate that your handler/UI path cannot crash
`system_server` or deadlock the activity-management path.

Build the framework and ROM using that project's normal build and test targets.
This repository does not supply a compiled, source-level AOSP port. Submit and
review the concrete source changes against your own tree before distribution.

## 3. Adapt an OEM binary framework

If you maintain a binary port, begin with the exact original artifacts from
that ROM revision. Record their hashes and preserve a complete recovery copy.
Never substitute this repository's tested JAR into a different firmware.

The reference builder intentionally refuses any input except one audited hash.
Changing `BASE_SHA256` alone does not port it. Audit and adapt all of these:

- The DEX containing the relevant classes; it may not be `classes2.dex`.
- Class/method signatures, argument types, field names and task inheritance.
- Each bytecode anchor, register allocation and instruction encoding.
- Try/catch ranges, monitor ownership and every denial cleanup branch.
- The task fallback and notification implementation for that framework.
- The expected class set in both `patch_services.py` and `DexOverlay.java`,
  expected changed/added methods and the final JAR entry checks.

Assemble with a toolchain that supports the artifact's format. Redisassemble the
output and compare the complete class inventory, all untouched methods and all
other JAR entries. Normalization must retain string literals, field descriptors
and semantic instructions; differing label names alone are not a change in
behavior. A successful assembly is not proof of ART correctness or safe boot.

If the source JAR lacks the necessary DEX and depends on optimized artifacts,
first establish a branch-correct deodex/rebuild process and its class-loader
context. The shipped builder does not implement a generic OAT/VDEX conversion.

Run the target ART verifier with the correct system-server dependencies and
then execute isolated predicate tests against the patched code. Preserve the
original warning set for comparison. Tool options such as smali `-a 28` or D8
`--min-api 28` do not establish Android 9 compatibility for this framework patch.

## 4. Put the policy in the ROM image

Prefer the ROM's normal source/prebuilt integration and image packaging path.
Update the framework artifact, regenerate relevant dexpreopt outputs through
that build, and produce the signed partition/OTA artifacts expected by the
project. Keep a tested way to restore the exact original build.

The installation details depend on the device:

| Layout or mechanism | Integration requirement |
| --- | --- |
| Source-built ROM | Include the reviewed source change and rebuild the appropriate framework/image targets |
| OEM prebuilt framework | Replace the matching prebuilt in the ROM packaging input and regenerate derived artifacts |
| EROFS system image | Rebuild the read-only image with the project's tools; do not use an ext4 remount procedure |
| ext4 system image | Prefer an offline/rebuilt image; preserve owner, mode, SELinux label and filesystem consistency |
| Dynamic partitions / Virtual A/B | Account for logical extents, active slot, metadata, free space and any update/snapshot state |
| AVB / dm-verity | Generate and sign the required metadata through the project's established release pipeline |

Do not assume `system_b`, ext4, an unlocked mapper, absent verity, spare capacity
or KernelSU exists on someone else's device. Do not treat a logical image as one
contiguous region of raw Super. The [maintenance script](integrate_system.sh)
and [integration record](SYSTEM-INTEGRATION.md) are specific to the audited
XMSROM device, not a generic flashing recipe.

A module overlay can help a particular test plan but does not prove the file is
in the ROM image. For a module-free release, verify the built image or physical
filesystem after removing the test overlay, and boot that result. Keep the
policy in the ROM's maintained source/packaging inputs so subsequent OTAs can
carry it forward.

## 5. Validate the port

Record the exact ROM revision, input/output hashes, hook coverage, toolchain and
results. A useful minimum matrix is:

| Check | Expected evidence |
| --- | --- |
| Exact package predicate | Target denied; null, empty, case variants, prefixes and suffixes not matched |
| Framework preservation | Only reviewed classes/methods and intended image entries change |
| ART verification | No new verifier failure relative to the original with the correct dependencies |
| Cold and warm launcher starts | Target is not resumed; intended notice is visible |
| Explicit/implicit intents, aliases, deep links and pending intents | Each resolved target route obeys the intended policy |
| Retained Recents task and task-fronting | Directly exercise each guarded route with an actual target task |
| Mixed-package task and dormant task | Intended destination identity/fallback is used without blocking an unrelated top activity |
| Repeated launch and notification failure | No crash, deadlock or accidental allow; notice/log volume understood |
| Secondary users, work profiles and alternate displays | Tested behavior matches the ROM's documented scope |
| Target install/update/uninstall and data retention | Behavior matches the policy; do not infer these from a predicate test |
| Unrelated apps and result/options cleanup | Control apps work and callers receive the branch-correct cancellation behavior |
| Native boot and recovery | Stable boot with expected SELinux state, no test bind/module dependency, working rollback |

Do not mark an unexecuted row as passed. In the supplied case study, normal
launcher/ADB denial, the visible toast and control apps passed after native boot;
target-task Recents/fronting UI and reinstall/update testing remain unperformed.
An activity policy is not proof that services, networking or all internal resume
paths are blocked.

## Upstream references

Use these as navigation aids, then inspect the exact revision you maintain:

- [AOSP ActivityStarter](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/services/core/java/com/android/server/wm/ActivityStarter.java)
- [AOSP ActivityTaskSupervisor](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java)
- [AOSP ActivityTaskManagerService](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/services/core/java/com/android/server/wm/ActivityTaskManagerService.java)
- [Google smali project and artifact coordinates](https://github.com/google/smali)
- [AOSP dynamic partition implementation](https://source.android.com/docs/core/ota/dynamic_partitions/implement)
- [AOSP EROFS image configuration](https://source.android.com/docs/core/architecture/kernel/erofs)
- [AOSP Android Verified Boot](https://source.android.com/docs/security/features/verifiedboot/avb)
