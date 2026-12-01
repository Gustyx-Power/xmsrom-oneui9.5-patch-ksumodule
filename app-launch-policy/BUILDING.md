# Building and testing the Samsung reference

This builder supports the single audited input in [README.md](README.md).
For another firmware, follow [PORTING.md](PORTING.md) before changing any code.
The commands below run on the host and do not install anything on a phone.

## Host prerequisites

- Linux with Python 3, `java` and `javac` on `PATH`. The Java code uses `Set.of`;
  the tested runtime/compiler is OpenJDK 17.
- Maven for resolving the pinned host libraries. Maven 3.9.11 was used for the
  published clean dependency-resolution/rebuild check.
- Enough memory for the builder's Java processes, each configured with
  `-Xmx2g`, and disk space for two complete disassemblies and intermediate DEX.
- Your own original `services.jar` with SHA-256:

```text
a53829c8bb9b865b2c73d318edd6ca40c32d9e606d314624e312b972e1351acb
```

No ROM JAR, original firmware, backup image or prebuilt patched framework is
distributed here. The builder does not download a firmware input. It refuses
an unknown input and an output path equal to the resolved input path. Keep an
independent original backup and use a new output path.

The host check on December 1, 2026 used Python 3.14.10, zlib runtime 1.4
(compile-time headers 1.3.2) and OpenJDK 17.0.21.1. These are recorded versions,
not a guarantee about every
Python/Java combination. Windows classpath handling is not implemented: the
builder joins Java classpaths with the Unix `:` separator.

## Resolve dependencies

Run from the repository root:

```sh
mvn -B -f app-launch-policy/toolchain/pom.xml \
  org.apache.maven.plugins:maven-dependency-plugin:3.8.1:build-classpath \
  -Dmdep.outputFile="$PWD/app-launch-policy/toolchain/classpath.txt"
```

The [POM](toolchain/pom.xml) requests Google smali's `smali`, `smali-baksmali`,
`smali-dexlib2` and `smali-util`, all **3.0.9**, from Google Maven, plus their
transitive dependencies. It explicitly manages Guava at **33.4.0-jre**, matching
the original audited SDK-hosted classpath instead of smali's declared
`31.1-android`. Resolved dependencies also include ANTLR/runtime **3.5.2**,
StringTemplate **3.2.1**, ANTLR **2.7.7** and JCommander **1.64**.

The generated classpath contains local absolute paths and is ignored by Git.
[dependencies.sha256](toolchain/dependencies.sha256) records the 17 JARs used
in the clean rebuild. To compare a freshly resolved classpath with that record:

```sh
python3 - <<'PY'
import hashlib
from pathlib import Path

root = Path("app-launch-policy/toolchain")
expected = {}
for line in (root / "dependencies.sha256").read_text().splitlines():
    digest, name = line.split(maxsplit=1)
    expected[name] = digest
actual = {}
for entry in (root / "classpath.txt").read_text().strip().split(":"):
    path = Path(entry)
    if path.name in actual:
        raise SystemExit("Duplicate dependency filename: " + path.name)
    actual[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
if actual != expected:
    raise SystemExit("Resolved dependencies differ from the recorded toolchain")
print("PASS: dependency inventory and SHA-256 match")
PY
```

The original device-tested artifact used Android SDK Command-line Tools 23.0's
broader classpath plus separately supplied assembler/ANTLR JARs. Before
publication, a fresh Maven resolution of the supplied POM produced a smaller
17-JAR classpath and a complete rebuild with **identical output bytes**. A full
SDK installation is therefore not required for the documented host build.
Android-side ART/predicate checks have additional target-specific requirements.

## Run focused host tests

```sh
python3 -m unittest discover -s app-launch-policy/tests -p 'test_*.py' -v
sh -n app-launch-policy/integrate_system.sh
sh -n app-launch-policy/test-module/post-fs-data.sh
sh -n app-launch-policy/test-module/service.sh
```

The eight Python tests check the fail-closed input gates, refusal of ambiguous
patch anchors and semantic preservation comparisons. They distinguish address
label changes from changed string literals, field types and instructions.
Shell syntax checks do not establish that installation is safe on a device.

## Build into a separate file

Set `original` to the independently preserved input, then use a fresh work
directory. The builder deliberately refuses an existing `--work-dir`:

```sh
original=/path/to/original/services.jar
build_parent="$(mktemp -d)"
python3 app-launch-policy/patch_services.py \
  --input "$original" \
  --output "$PWD/app-launch-policy/dist/services.jar" \
  --classpath-file "$PWD/app-launch-policy/toolchain/classpath.txt" \
  --work-dir "$build_parent/reference"
sha256sum app-launch-policy/dist/services.jar
```

Use an unused output location if `dist/services.jar` already holds an artifact
you want to preserve. The input is never used as an output by the supported
procedure. The work directory holds per-step logs, three source diffs,
intermediate files and `report.json`; preserve it for your review.

Expected audited output SHA-256:

```text
d1f7631240697e43471d43a7837202bd0393ae6330d7e25b7893844850f078ab
```

The builder redisassembles its final DEX, verifies all 9,957 class names remain,
requires exactly three changed classes, verifies all other original methods
and the two intended added helpers, and requires only `classes2.dex` to differ
between the input and output JARs. It also checks entry order and ZIP CRCs.
These checks are part of a build, not replacements for ART/device validation.

The identical rebuild is evidence for the recorded input/toolchain/environment.
Different ZIP/zlib implementations, dependency versions or modified metadata
can affect output bytes. Investigate a mismatch and compare the report; do not
simply replace the expected hash or relax the builder's preservation checks.

## Android verification

`tests/PolicySmoke.java` reflects into the actual patched predicate. It checks
the target and seven null/non-target values. It is not a host JVM test: the
patched `ActivityStarter` depends on the target's Android framework classes.

The audited test compiled it with `javac --release 8`, converted it with Android
SDK D8 `--min-api 28`, and ran it in an isolated `app_process` VM. Its class-loader
environment supplied the target's system-server dependencies and a support JAR
excluding the patched DEX to avoid loading the original class first. This setup
must be reconstructed and audited for another ROM. Do not replace live system
files merely to execute this predicate test.

Smali's `assemble -a 28` and the smoke test's D8 minimum are tool settings, not
evidence that the Samsung/API 37 artifact runs on Android 9. The ART verifier,
native boot and UI tests are separate checks; see
[PUBLIC-VERIFICATION.md](verification/2026-12-01/PUBLIC-VERIFICATION.md).

Dependency coordinates are documented by the [Google smali project](https://github.com/google/smali).
Maven's [dependency:build-classpath documentation](https://maven.apache.org/plugins/maven-dependency-plugin/build-classpath-mojo.html)
describes the classpath-generation operation used above.
