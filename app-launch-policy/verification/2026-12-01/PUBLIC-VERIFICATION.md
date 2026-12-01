# Samsung reference verification — December 1, 2026

These results concern one XMSROM OneUI framework on a POCO F5 (`marble`),
Android 17 / API 37, active slot `_b`. They establish no binary compatibility
with another ROM or Android version. Raw audit material is retained locally;
this public record omits device serials, boot UUIDs, PIDs and personal paths.

## Artifact and preservation checks

| Item | Result |
| --- | --- |
| Original SHA-256 | `a53829c8bb9b865b2c73d318edd6ca40c32d9e606d314624e312b972e1351acb` |
| Patched SHA-256 | `d1f7631240697e43471d43a7837202bd0393ae6330d7e25b7893844850f078ab` |
| Patched size | 31,415,483 bytes |
| Class inventory | All 9,957 classes preserved; exactly three classes changed |
| Original methods | Exactly the three intended hooks changed; other original methods compared unchanged |
| New methods | Two `ActivityStarter` helpers |
| JAR entries | Only `classes2.dex` content changed; entry order/CRC checks passed |
| Target ART verification | Exit 0; five lock warnings also present in the original, no new lock warnings |
| Isolated predicate test | Exit 0; exact target denied and seven null/non-target values allowed |

The original [build report](build-report.json) intentionally records build-stage
`runtime_tested: false`. The subsequent runtime results follow below.

## Native deployment

The initial recovery-backed test used a temporary overlay. It was retired and
the phone rebooted to the original framework before the native replacement.
The audited artifact was then installed in the actual ext4 `system_b`
filesystem through the kernel driver; a hardlink retained the old mapped inode
until a subsequent verified native boot. Installation and post-boot finalization
both exited **0**. No raw filesystem writes were used against the mounted
partition.

After that boot and cleanup:

- The physical JAR matched the audited patched hash, owner root, mode `0644`,
  SELinux label `u:object_r:system_file:s0`.
- Neither init nor `system_server` had a `services.jar` file bind.
- The app-policy test module was absent, including pending module updates.
- Boot completed; `system_server` remained stable through UI checks and cleanup;
  SELinux stayed **Enforcing**.
- The filesystem and block device were restored read-only. Final device
  `e2fsck -fn` exited **0** after retained-inode removal.
- The retired module and temporary device payloads were removed. Unrelated ROM
  modules were left intact.

The full pre-change **6,835,404,800-byte** logical system image was retained
privately and passed host `e2fsck -fn` with exit **0**. Its SHA-256 is
`480de16b28265c67a384c38d4982228dd6efe1f81023d2ea1c1fa145246d2c60`.
Extraction from that image matched the original JAR hash. An independent
original-JAR backup remains available for recovery. No backup image is
published in this repository.

## Runtime checks and limitations

| Check | Result |
| --- | --- |
| Explicit ADB activity start | Expected internal denial 102; `am` exited 1; target process did not start |
| Real launcher-icon tap | Denied; a second local policy log confirmed the launch attempt |
| Visible notice | `Aplikasi ini diblokir oleh kebijakan XMSROM.` visually verified after native boot |
| Target package state | Still installed, not hidden or suspended, default enabled state |
| Settings and Play Store controls | Both returned `Status: ok` and became resumed activities |
| Return to Home | Passed |
| Target Recents and `moveTaskToFront` UI | Not exercised end to end; no retained target task existed for the test |
| Reinstall/update | Not tested |
| Other ROMs, work profiles, alternate displays and full intent-route matrix | Not validated by this case study |

The Recents/fronting hooks have source, assembly and ART checks, which do not
replace their missing task UI tests. The scope remains an activity launch
policy, not a guarantee about services, networking or every internal resume.
No conclusion about the application's telemetry or integrity verdicts follows
from these results.

## Publication-time host checks

Before publication, Maven **3.9.11** resolved the supplied POM using
`maven-dependency-plugin:3.8.1:build-classpath`, **exit 0**. A clean 17-JAR
classpath rebuilt the reference from the pinned original, **exit 0**, producing
byte-for-byte the previously device-tested output. The classpath hashes are
published in [dependencies.sha256](../../toolchain/dependencies.sha256).

These focused commands all exited **0**:

```sh
python3 -m unittest discover -s app-launch-policy/tests -p 'test_*.py' -v
sh -n app-launch-policy/integrate_system.sh
sh -n app-launch-policy/test-module/post-fs-data.sh
sh -n app-launch-policy/test-module/service.sh
```

All **eight** host tests passed. They cover input refusal and preservation
comparisons; they do not run Android or execute partition writes. Earlier local
installer harnesses also covered five cleanup and seven control-flow cases,
including fail-closed finalization when saved boot IDs were absent, empty,
unreadable, malformed or unchanged. Their raw fixtures are not portable test
runners and remain in the private audit.

See [BUILDING.md](../../BUILDING.md) for the host recipe and Android-side test
requirements, and [public-summary.json](public-summary.json) for structured
results. Repeat relevant tests for each new ROM port and version.
