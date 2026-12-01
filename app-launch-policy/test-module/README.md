# Historical KernelSU test overlay — audited XMSROM device only

These files document the earlier overlay test. For installation into the actual
system filesystem on that same audited device, see
[SYSTEM-INTEGRATION.md](../SYSTEM-INTEGRATION.md). Other ROM developers should
use [PORTING.md](../PORTING.md). Disabling this module cannot
undo a subsequent native system replacement.

This directory contains the boot scripts used for the explicitly authorized
device test. It is not another permanent XMSROM release dependency. The tested
`dist/services.jar` is staged as `payload/services.jar` in the installed module.
`skip_mount` prevents automatic system-tree mounting; the audited early-boot
script binds only `/system/framework/services.jar` after checking both hashes.

Installed ID: `xmsrom_app_launch_policy_test`

State and original-JAR backup:
`/data/adb/xmsrom_app_policy_test/`

The scripts do not modify SELinux mode or existing XMSROM modules. They use a
pending-boot guard: an unfinished previous boot disables the overlay on the next
boot. A service watchdog also disables it and requests a reboot if Android
does not complete boot within the test deadline. A completed boot with a live
system_server must remain healthy for another ten seconds before the pending
guard clears. This is a boot-completion check, not proof of every framework
function.

For the historical overlay stage only, disabling the test module restored the
underlying original framework on the connected test phone. With exactly one
device attached, the command was:

```sh
adb -d shell 'touch /data/adb/modules/xmsrom_app_launch_policy_test/disable; sync; reboot'
```

If Android cannot provide ADB, reboot once to activate the stale-boot guard.
The deadline watchdog may already have disabled the overlay. Recovery can also
disable or remove only `/data/adb/modules/xmsrom_app_launch_policy_test`.

The underlying system partition is never rewritten by these scripts. A raw
Super backup therefore still contains the original JAR until the tested
`dist/services.jar` is separately integrated into the ROM image.
