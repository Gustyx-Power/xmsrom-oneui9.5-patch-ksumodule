# XMSROM Daily Thermal Fix (`xmsrom_thermal_fix` v1.1.0)

KernelSU Next module to fix idle and daily heating on `marble` (`SM-S948B` OneUI 9.5 XGSI):

## What It Fixes
- **Thermal profile (`sconfig=0`)**: Overrides `/vendor/etc/init/init.marble.rc`'s boot `sconfig=20` (`MGAME`, weak throttling until 43–44 °C) back to `0` (`NORMAL`) once `sys.boot_completed=1` settles, restoring `[NORMAL-*]` CPU/GPU/BCL/backlight/battery monitors.
- **Zero-HAL polling loops**:
  - Bind-mounts a patched `/system/lib64/librtts_client.so` (replaces `AServiceManager_waitForService` with immediate null return so `RealTimeTokenService` exits after 3 fast init attempts instead of polling missing `ISehRealTimeToken/default` every 1s).
  - Sets `vendor.perf.dolphin.enable=0` and bind-mounts a 4-byte-patched `/system/system_ext/lib64/libdolphin.so` (allows `dolphinInit` to read `vendor.perf.dolphin.enable=0` and finalize once even when AIDL `perf2` HAL is absent) to stop `SurfaceFlinger`'s 1s `[Dolphin] perf-hal not ready` retry loop.
  - Stops `qccsyshal` (`qccsyshal@1.2-service` 5s VINTF crash loop) and `perfmond` (500ms `servicemanager` binder AVC denial loop) with `debug.perfmond.default.perfetto=0`.
- **DigitalKey mask**: Masks `/system/priv-app/DigitalKey` via a private read-only `tmpfs` mount during `post-fs-data.sh` (with `pm disable-user` fallback in `service.sh`) to stop the `dkey` <-> `com.google.android.gms.dck_stub` 2–3s respawn loop.

> [!NOTE]
> Samsung Digital Key (`dkey`), `perfmond`, and Qualcomm QCC (`qccsyshal`) are disabled while this module is active. Uninstalling the module and rebooting restores stock behavior automatically.

## Build ZIP (Maintainer)
```bash
python thermal-fix/scripts/build_zip.py
```
