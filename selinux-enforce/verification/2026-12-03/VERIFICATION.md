# Verifikasi hotspot v1.0.5-hotspot1 — 3 Desember 2026

## Lingkup dan identitas artefak

Perangkat uji: POCO F5 `marble`, port XMSROM OneUI 9.5 (`SM-S948B`),
Android 17/API 37, KernelSU Next. Pembaruan memakai ID modul yang sama,
`xmsrom_selinux_enforce`, versi `v1.0.5-hotspot1`, versionCode `105`.

| Artefak | SHA-256 |
| --- | --- |
| ZIP, 2.465.942 byte | `f575779727dce396ee93e1a19215f1f17628a6618335ca2aa06d87e18901600a` |
| JAR native awal | `532299da56c2bf307f1edde5a880aed4d8576166f95e3a0f52812baa00f6cd43` |
| JAR hasil patch / aktif setelah reboot | `ccf19611aed94dbe9469d29b7ce90babd0ac301db7c6c81d918138baf91f5753` |
| Helper guard | `da2ecca588d0384ab2a8f04fa3abb29536b545a2d0857e7cd0bf0be5564a80c4` |
| Policy SELinux yang dipertahankan | `0e08df69d344d38f3942441749a31ca2707e9dab54fd96c0918746dd4f216f55` |

ZIP dan payload biner berada di direktori hasil build yang diabaikan Git.
Source patcher, helper, builder, tes dan catatan ini dipublikasikan melalui Git;
publikasi ZIP atau GitHub release adalah langkah terpisah.

## Penyebab dan batas perubahan

Kedua perbaikan hotspot SELinux lama sudah ada dalam modul v1.0.4 yang terpasang.
Gangguan saat ini juga melewati jalur MAC-null milik Samsung:
`SemWifiApConfigStore.getMacAddressLastDigits(int)` menulis log fallback acak,
tetapi mengembalikan null. Parser mempertahankan penanda SSID error, sementara
regenerasi berisi `XXXX` melewati penyimpanan dan berulang saat dibaca lagi.
Salinan database Samsung yang dibaca secara offline menunjukkan penanda SSID
error dan marker migrasi aktif; pemeriksaan integritas database lolos.

Patch hanya mengubah cabang null terminal agar memanggil fungsi bawaan
`getRandomDigits(count, 0L)`. Tidak ada field atau method tambahan. Seluruh
5.077 kelas dipertahankan; hanya satu method berubah secara substantif.
Serialisasi DEX dapat menghilangkan nilai awal statik false/null/nol yang
implisit; perbedaan ekuivalen itu dicatat terpisah dalam laporan builder.
Output memakai DEX standalone 039. Entri arsip selain `classes.dex` tetap sama.

Tidak ada reset database, SSID atau password yang ditetapkan oleh patcher atau
helper; tidak ada perubahan band, country code, policy atau mode SELinux.
Seluruh aset `system/`, installer dan perbaikan audio lama dipertahankan.
Modul Add-ons dan payload SystemUI charging/flashlight tetap terpisah.

## Bukti sebelum pemasangan

- Probe pada JAR asli di proses ART terisolasi: metadata MAC null menghasilkan
  null untuk panjang 3, 4 dan 6; kontrol MAC sintetis valid tetap benar.
- Probe yang sama pada JAR patch: hasil angka desimal dengan panjang yang benar
  untuk ketiga kasus null; kontrol MAC valid tetap benar. Probe memakai fixture
  dalam prosesnya sendiri tanpa Context, setter layanan atau toggle hotspot.
- Fixture method produksi yang diekstrak lolos 22 assertion, termasuk cabang
  JDM lama. Baseline fixture dengan assertion tak tertangani berakhir dengan
  sinyal 137 sehingga tidak dipakai sebagai bukti kontrol negatif; keluaran
  probe JAR asli membuktikan kegagalan secara langsung.
- `python3 selinux-enforce/hotspot-compat/test_guard.py`: 15 tes lolos, exit `0`.
  Tes mencakup guard sebelum mount, konflik modul aktif/pending/disabled,
  pemeriksaan hash/API, kegagalan mount parsial, mismatch namespace, token boot
  lama, penerimaan boot sehat dan timeout. Semua mount disimulasikan di fixture.
- Build ulang dari source menghasilkan hash JAR identik dengan yang diuji ART.
  Pemeriksaan Python/shell, integritas ZIP dan inventaris entri lolos.
- Instalasi melalui `ksud module install` berhasil. Ketiga belas entri runtime
  dalam `modules_update` cocok dengan ZIP. `customize.sh` ada di ZIP tetapi tidak
  dipertahankan setelah instalasi; modul v1.0.4 sebelumnya juga demikian.
- Modul lama dan konfigurasi dicadangkan sebelum pemasangan. Dump mentah,
  database dan kredensial tetap privat di luar repository.

## Hasil setelah reboot

Pembacaan ADB setelah pengguna melakukan reboot menunjukkan:

```text
version=v1.0.5-hotspot1
versionCode=105
/system/framework/semwifi-service.jar SHA-256:
ccf19611aed94dbe9469d29b7ce90babd0ac301db7c6c81d918138baf91f5753

MOUNT_OK: native candidate bound read-only; waiting for system_server boot health
BOOT_OK: system_server stable for 20 seconds; process namespace JAR verified; functional hotspot checks still required

candidate boot_guard: absent
candidate disabled marker: absent
SELinux: Enforcing

num_connected_clients=1
num_connected_clients_on_current_frequency=1
channel_frequency=5765
```

Pengguna mengonfirmasi hotspot kembali berfungsi dan pengujian 5 GHz berhasil,
serta meminta ZIP ini dipakai. Log koneksi pada 5765 MHz mendukung laporan itu.
Nama SSID, alamat perangkat, konfigurasi password dan dump lengkap tidak dimuat
dalam catatan publik.

## Yang belum dibuktikan dan batas kompatibilitas

- **6 GHz belum diuji**; perangkat klien untuk pengujian tidak mendukungnya.
  Keberadaan opsi pada antarmuka bukan bukti dukungan band.
- Laporan umum pengguna tidak dianggap sebagai pengukuran tersendiri untuk
  DHCP/internet atau uji persistensi SSID setelah satu reboot tambahan. Tidak
  ada klaim bahwa seluruh kemungkinan penyebab custom-save sudah diisolasi.
- Hanya baseline native dengan hash yang ditentukan didukung. Overlay semwifi
  Quick Share/Smart View atau payload otomatis lain di `modules` maupun
  `modules_update` membuat guard melewati fitur ini, termasuk salinan disabled.
- Arbitrary script yang melakukan mount kemudian tidak dijamin terdeteksi.
  Hash namespace membuktikan pandangan file proses, bukan sendirian bukti
  eksekusi bytecode atau kompatibilitas semua perangkat.
- Guard independen yang tertinggal menonaktifkan hanya fitur hotspot pada boot
  berikutnya. Rollback manual memakai marker `hotspot-compat/disabled` lalu
  reboot, atau memasang ulang ZIP v1.0.4. Tidak ada live unmount sebagai rollback
  setelah system_server mungkin memuat JAR.

Nama versi dan byte ZIP yang telah diuji dipertahankan. Tidak ada penggantian
diam-diam dengan ZIP baru atau publikasi GitHub release dalam commit source ini.
