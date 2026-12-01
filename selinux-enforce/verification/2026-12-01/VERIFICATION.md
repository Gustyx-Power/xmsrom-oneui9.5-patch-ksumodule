# Verifikasi v1.0.4 — 1 Desember 2026

## Lingkup dan artefak

Pengujian langsung melalui USB ADB pada SM-S948B, Android 17/API 37,
kernel `5.10.269-Palapa-prjkt+`, KernelSU Next. Versi KernelSU yang terpasang
tidak dipastikan. Modul final dipasang dan diuji setelah reboot; tidak ada
penerapan policy manual pada boot verifikasi final.

- ZIP: `dist/xmsrom-selinux-enforce-v1.0.4.zip`, versionCode `104`.
- SHA-256 ZIP: `ca201429ad9b658bcf631f2375bd0dfbb40cfe7375205a085d684c69301874bf`.
- SHA-256 policy: `0e08df69d344d38f3942441749a31ca2707e9dab54fd96c0918746dd4f216f55`.
- Salinan ZIP di ponsel: `/sdcard/Download/xmsrom-selinux-enforce-v1.0.4.zip`;
  hash cocok dengan artefak lokal.
- Backup modul asli v1.0.3 dan policy awal disimpan di direktori bukti lokal
  `/tmp/opencode/selinux-hotspot-fps-20261201/`.

## Penyebab yang dibuktikan

Hotspot terhalang oleh domain tethering yang salah ketika pemetaan seapp modul
belum aktif, serta penulisan `vendor.wifiap.pmf` yang jatuh ke `default_prop`.
Setelah boot dengan modul aktif, proses tethering berjalan sebagai
`network_stack` dan startup berhasil.

FPS bridge bawaan ROM berjalan sebagai `sec_system_init_shell`. Cold attach
memerlukan akses IPC, identitas proses lintas kategori MLS, maps proses,
BPF/uprobe/perf_event, dan capability yang tercantum di policy. Setelah reboot,
izin `sys_resource` juga diperlukan agar pemanggilan `setrlimit` bridge dapat
menaikkan batas memlock dari 64 MiB. Diagnostik map-create gagal `EPERM` bahkan
dalam permissive pada batas awal, lalu berhasil setelah batas dinaikkan.
Penambahan tunggal `sys_resource` pada uji langsung membuat bridge menaikkan
batasnya sendiri dan kembali menghasilkan sampel FPS.

## Hasil pada boot final

| Pemeriksaan | Hasil dan bukti |
| --- | --- |
| Boot dan enforcing | `sys.boot_completed=1`, `getenforce=Enforcing`; modul aktif dan boot guard dibersihkan. `final-boot-baseline.txt`, `final-state.txt`. |
| Domain tethering | `u:r:network_stack:s0:c512,c768`. `final-hotspot-restart.txt`. |
| Hotspot on/off/on | `TetheredState -> AvailableState -> TetheredState`, seluruh transisi `lastError=0`; upstream `wlan0` saat aktif. Switch UI terakhir `checked=true`. `final-hotspot-restart.txt`, `final-hotspot-on.xml`. |
| Sampel FPS baru | PID renderer `10538`; sampel `297668|59.84` berubah menjadi `300667|59.88` pada uptime sekitar 299–302 detik, tetap enforcing. `final-state.txt`. |
| Tampilan Game Booster | Screenshot `final-fps.png` memperlihatkan overlay **60 FPS** pada layar MLBB. Pengujian tidak memasuki pertandingan. |
| Probe aktif | Program `gb_frame_probe` ID `163`, satu program terdeteksi dan tiga FD probe. `final-state.txt`. |
| Layar mati | Sampel menjadi `null`, `probe_fds=0`; membuka layar dan game menghasilkan sampel baru `166141|59.90`. `final-fps-lifecycle.txt`. |
| Keluar ke Home | Sampel menjadi `null`, `probe_fds=0`, dengan log release. `final-fps-lifecycle.txt`. |
| Kembali dari Settings | Game memasang probe baru dan menghasilkan `60.00` tanpa force-stop Settings pada boot final. `final-game-after-settings-avc.txt`. |

Pada boot final, startup game awal sempat mencatat timeout `dumpsys` saat sistem
masih sibuk. Bridge pulih otomatis dan memasang probe pada boot_ms `94246`.
Hasil FPS di atas menggunakan sampel baru setelah pemulihan, bukan nilai lama.

Koneksi internet dari perangkat klien **belum terverifikasi pada boot final**.
UI menunjukkan nol klien segera setelah restart hotspot; ping dua paket ke
alamat klien sebelumnya tidak mendapat balasan. Temuan ini tidak dipakai
sebagai bukti konektivitas klien. Pada boot uji sebelumnya terdapat tetangga
klien `REACHABLE`; bukti itu tidak menggantikan pengujian internet menyeluruh.

## Pemeriksaan paket dan policy

- `python3 selinux-enforce/scripts/build_zip.py`: exit `0`.
- Pemeriksaan Python `ZipFile.testzip()`, 11 entri unik, versi, pemetaan seapp,
  line ending, dan tidak adanya marker disable/remove: lulus.
- Kedua aset audio dalam ZIP dibandingkan byte demi byte dengan backup modul
  asli: tidak berubah.
- `bash -n` untuk semua skrip modul: exit `0`.
- `git diff --check -- selinux-enforce`: exit `0`.
- `ksud sepolicy check` pada isi policy tanpa komentar: exit `0`.
- Penerapan policy final sebelum reboot: exit `0`, tanpa error policy KernelSU
  baru pada log kernel. `final-policy-apply-with-resource.txt`,
  `final-policy-kernel-with-resource.txt`.
- Pemasangan ZIP: sukses; hash policy staging cocok sebelum reboot.
  `install-v104-final.txt`.

Semua nama berkas bukti di atas berada di direktori lokal
`/tmp/opencode/selinux-hotspot-fps-20261201/`. Binary diagnostik sementara
`/data/local/tmp/xmsrom-bpf-check` telah dihapus dari ponsel. Pengujian tidak
melibatkan rebuild binary FPS atau perubahan init service ROM. Batas izin
kompatibilitas dijelaskan di README modul.
