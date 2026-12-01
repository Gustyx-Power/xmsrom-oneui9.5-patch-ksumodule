# Public verification records

The [December 1, 2026 record](2026-12-01/PUBLIC-VERIFICATION.md) describes the
audited Samsung/API 37 reference, its native deployment and its untested paths.
Its [public summary](2026-12-01/public-summary.json) is machine-readable. The
unchanged [build report](2026-12-01/build-report.json) records the earlier build
stage; `runtime_tested: false` in that file does not describe the subsequent
device test.

Only these curated records are published. Raw local audits include device
identifiers, boot identities, personal host paths and home-screen captures, so
they and all ROM binaries/backups remain outside Git. The records below are
maintainer-reported results, not a claim that readers can independently repeat
device tests without the same ROM artifacts and setup.

For a different ROM, use [PORTING.md](../PORTING.md) and record your own build,
device tests and unsupported routes. A pass on this reference does not qualify
other firmware versions or the full matrix in that guide.
