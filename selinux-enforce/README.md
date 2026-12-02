# XMSROM SELinux Enforcing Guard (KernelSU Module)

Modul KernelSU ini dipakai untuk menguji **SELinux Enforcing asli (`setenforce 1`)** pada port **XMSROM OneUI 9.5 (`SM-S948B` / POCO F5 `marble`)** sebelum rule-nya ditanam permanen ke dalam build ROM.

## Cara Kerja Modul
1. **`module/sepolicy.rule`**: Memuat aturan kompatibilitas via `ksud`, mencakup ioctl f2fs `/data` (`0xf500-0xf5ff`), `hal_camera_default`/DSP SNPE, `SystemUI` (`system_prop`), `IMS Service` (`ril.twwan911Timer` / `moai_policy.json`), `Settings` Developer Options (`logpersistd_logging_prop` + HAL binder), pembacaan `/sepolicy_version` (`rootfs`), serta `sec_system_init_shell` pada `metadata_file`. v1.0.4 menambahkan akses IPC Settings/dumpsys, pembacaan identitas proses lintas kategori MLS, BPF/uprobe/perf_event, dan node CPU/GPU untuk FPS bridge bawaan ROM yang berjalan sebagai `sec_system_init_shell`. Empat aturan `hal_camera` yang tidak memiliki tipe pada policy perangkat dihapus; aturan `hal_camera_default` tetap dipertahankan.
2. **`module/system/system_ext/etc/selinux/system_ext_seapp_contexts`**: Menambahkan pemetaan eksplisit `user=oem_5004`, `oem_5006`, `oem_5017`, `oem_5025`, `oem_5026`, dan `oem_5554` agar `zygote` melabeli aplikasi Samsung shared-UID (`ShareLive`, `MdxKitService`, `BeaconManager`, `CMHProvider`, `FaceService`, `SamsungPositioning`, Knox) ke `platform_app` / `ker_app` / `kpp_app`, tidak tertahan di `u:r:zygote:s0`. Aturan tambahan memetakan paket privileged `com.android.networkstack.tethering` yang memakai UID app sendiri ke domain `network_stack`, tanpa memberi akses `netd` ke seluruh domain `priv_app`.
3. **Stage Enforcing & Anti-bootloop Deadman Guard (`post-fs-data.sh` + `service.sh`)**:
   - Secara default (`stage=service`), `post-fs-data.sh` mem-bind-mount `system_ext_seapp_contexts` (`u:object_r:seapp_contexts_file:s0`) dan `ksud` menerapkan `sepolicy.rule` sebelum `zygote` aktif, lalu `service.sh` mengaktifkan `setenforce 1` tepat setelah `sys.boot_completed=1`.
   - Opsi `echo early > /data/adb/xmsrom_selinux/stage` tersedia untuk menguji `setenforce 1` sejak `post-fs-data.sh`.
   - Jika boot gagal mencapai `SystemUI` sehat, `boot_guard` tidak dihapus dan pada reboot berikutnya modul otomatis membuat `$MODDIR/disable` lalu kembali ke `Permissive`.
4. **Tombol Action di KernelSU Manager (`action.sh`)**: Mengumpulkan `avc: denied` sejak boot lalu menyimpannya ke `/data/adb/xmsrom_selinux/new_avc.rule` dalam format siap tempel ke `sepolicy.rule`.

## Build ZIP Modul (Maintainer)
```bash
python selinux-enforce/scripts/build_zip.py
```
Hasil paket tersimpan di `selinux-enforce/dist/xmsrom-selinux-enforce-v1.0.4.zip`.

## Pembaruan hotspot v1.0.5-hotspot1

Untuk paket hotspot yang diuji pada 3 Desember 2026, gunakan
[alur build hotspot-compat](hotspot-compat/README.md). Builder terpisah tersebut
menghasilkan `xmsrom-selinux-enforce-v1.0.5-hotspot1.zip`, mempertahankan policy
dan aset modul lama, serta menambahkan fallback SSID Samsung saat metadata MAC
tidak tersedia dengan guard boot tersendiri. Perintah build v1.0.4 di atas tidak
memuat perubahan JAR ini.

Pengguna mengonfirmasi hotspot berfungsi dan 5 GHz berhasil. Pemeriksaan setelah
reboot membuktikan JAR patch aktif, `BOOT_OK`, SELinux Enforcing, dan satu klien
terhubung pada 5765 MHz. **6 GHz belum diuji.** Paket ini khusus baseline native
yang hash-nya cocok; fix dilewati jika ada overlay semwifi seperti Quick Share /
Smart View. Rincian dan batas bukti ada di
[verifikasi 3 Desember](verification/2026-12-03/VERIFICATION.md).

## Catatan kompatibilitas dan batas keamanan v1.0.4

- Pada port vendor perangkat uji, `vendor.wifiap.pmf` tidak memiliki label properti spesifik dan jatuh ke `default_prop`. Framework hotspot gagal saat menulis properti ini dalam enforcing. Modul menyediakan kompatibilitas `system_server -> default_prop:property_service set`. Aturan ini mencakup properti berlabel default lain, sehingga perbaikan ROM yang lebih sempit adalah menambahkan label properti khusus sejak inisialisasi property service dan mengganti aturan tersebut. Bind-mount `property_contexts` saat post-fs-data saja tidak mengganti informasi properti yang sudah dimuat init.
- FPS bridge bawaan ROM dijalankan dalam domain root `sec_system_init_shell`, bukan sebagai modul FPS terpisah. Akses MLS, `sys_ptrace`, `sys_admin`, dan `sys_resource` berlaku untuk domain tersebut; pada kernel perangkat uji, cold-attach uprobe gagal dengan AVC `sys_admin` meskipun `bpf`/`perfmon` sudah diberikan. `sys_resource` mengizinkan bridge menaikkan `RLIMIT_MEMLOCK` dengan `setrlimit`; tanpa izin ini, batas 64 MiB setelah boot menyebabkan pembuatan map BPF gagal dengan `EPERM`. Tidak ada domain yang diubah menjadi permissive. Isolasi ke domain khusus memerlukan integrasi layanan/binary pada ROM dan berada di luar perubahan kompatibilitas ini.
- Pemetaan package tethering ke `network_stack` baru berlaku setelah boot dengan modul aktif. Hasil uji runtime sesaat tidak menggantikan pemeriksaan setelah reboot.

## Cara Memindahkan ke Build ROM (Saat Sudah Stabil)
1. **Contexts**: Timpa `/system/system_ext/etc/selinux/system_ext_seapp_contexts` di ROM dengan [module/system/system_ext/etc/selinux/system_ext_seapp_contexts](module/system/system_ext/etc/selinux/system_ext_seapp_contexts).
2. **SEPolicy rules**: Konversi baris-baris di [module/sepolicy.rule](module/sepolicy.rule) menjadi `.cil` / `.te` di `plat_sepolicy.cil` / `system_ext_sepolicy.cil` dan selesaikan sisa denial fase early-boot (`dontaudit` pada `init`/`main`) sebelum mengubah `androidboot.selinux=permissive` di `bootconfig` menjadi `enforcing`.
