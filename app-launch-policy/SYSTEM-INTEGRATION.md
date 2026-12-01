# Native system integration — audited XMSROM device only

For other ROMs, begin with [PORTING.md](PORTING.md). This record is a reference
for one tested ext4/API 37/slot `_b` setup. Do not run this script on a different
ROM or treat its partition paths, hashes or KernelSU tooling as portable.

`integrate_system.sh` installs the already tested `dist/services.jar` into the
actual ext4 filesystem on this phone's active `system_b` logical partition.
It does not install a module, change the partition layout, or modify any other
framework JAR. The workspace-root `../services.jar` remains the pinned original
input for the [tested build procedure](BUILDING.md).

## Device-specific prerequisites

This is a maintenance script for the audited Android 17 / API 37 XMSROM device
on slot `_b`, not a general installer. Its original and replacement hashes are
pinned. It requires root, the existing KernelSU BusyBox binary, a private mount
namespace, and a complete verified raw `system_b` backup on the host.

Before any write, inspect the active mapping and filesystem. The audited device
uses a linear device-mapper target without an active dm-verity target. Its
6,835,404,800-byte system partition is ext4 and passed `e2fsck -fn`. The free
space accommodates one temporary JAR; the script checks for the payload size
plus 2 MiB before unlocking the block device. Kernel-reported allocatable space
is used, retaining the filesystem's separate reserved-space allowance.

The invocation used for this device is:

```sh
/data/adb/ksu/bin/busybox unshare -m --propagation private \
  /system/bin/sh /data/local/tmp/xmsrom-app-policy-system/integrate_system.sh \
  /data/local/tmp/xmsrom-app-policy-system/services.jar
```

Stage and verify both files, and verify the raw backup, before invoking it.
Retire the earlier test module and reboot to the original framework first.
An inherited file bind can make the destination a mount point even through a
nonrecursive root alias; the kernel then rejects rename with `EBUSY`. The script
therefore refuses an existing `services.jar` mount. Its private root bind is
used only for the bounded filesystem maintenance operation.

## Replacement and cleanup

The script backs up the physical original JAR under
`/data/adb/xmsrom_app_policy_system/`, temporarily unlocks the block device, and
remounts the private view writable through the kernel's ext4 driver. It stages
one file beside the original, checks its hash, root ownership, mode `0644`, and
`u:object_r:system_file:s0` label, then uses a same-directory rename. It reads
back the physical replacement before reporting success.

The original system JAR is still mapped by the baseline system_server. A
temporary hardlink named `.services.jar.xmsrom-app-policy.pre-native` retains
that inode during replacement without copying its contents. After the native
boot has passed verification, remove only this retained original through the
same kernel-mediated remount sequence to recover its space. Pass `finalize` as
the installer's second argument for this bounded cleanup. It verifies both JAR
hashes and requires a boot ID different from the installation boot before
removing the retained file.

Cleanup synchronizes writes and remounts the filesystem read-only before
restoring and verifying the block-device read-only flag. An unsuccessful
remount must be investigated before forcing block-device read-only. The
temporary view is then unmounted. No raw filesystem-writing tool is used on
the mounted system partition.

## Proving deployment

After the physical replacement passes verification, reboot again. The temporary
`xmsrom_app_launch_policy_test` module must already be absent. A native deployment
requires all of the following evidence after that reboot:

- The live JAR hash matches `dist/services.jar`.
- Neither init nor system_server has a file bind over `services.jar`.
- The test module is absent from the active module directory.
- Boot completes, SELinux remains Enforcing, and system_server stays stable.
- The target's launch is denied with the toast; Settings and Play Store launch.

Unlike the earlier module test, a raw Super backup made after native integration
includes the patched system JAR. KernelSU is not needed to enforce this launch
policy once the JAR is in the system filesystem.

## Recovery

The original JAR and complete pre-change raw system image must remain available.
A failed native boot cannot be repaired by disabling the retired test module:
restore the original JAR through a writable recovery-mounted system filesystem,
or restore the exact logical `system_b` image using the device's established
recovery procedure. Do not write the logical image as a contiguous region of
Super; the partition spans multiple linear extents.
