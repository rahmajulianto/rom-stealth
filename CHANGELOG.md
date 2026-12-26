# Changelog

Semua perubahan utama pada **ROM Stealth** dicatat di sini berdasarkan commit nyata dan hasil verifikasi build/device.

## [v31.2] - 2026-12-26 (`c2a0c4e`)

### Added
- **Isolasi kernel untuk mode `STOCK` (`native/sys_cfg_ctl`)**: Profil dengan preset `stock` kini juga menulis `boot_id`, `soc_serial`, dan `uptime_off` per-UID ke `/proc/stealth_uid_map` sambil mempertahankan `HOST_CPU_HW` dan `RAM_MB=0` agar konsisten dengan hardware fisik.
- **Pembaruan dokumentasi dan banner**: Hero banner baru (`assets/banner.jpg`), deskripsi repo dan `README.md` yang lebih ringkas, `KERNEL_GUIDE.md`, serta `CHANGELOG.md`.

### Verified Live (`ea62716`, `UID=10117`)
- Mode `STOCK ISOLATED`: `SOC_SERIAL=1235745551` & `BOOT_ID=6ad6fa4c-2b60-407a-8683-0af85618f24a` terisolasi dari host, sementara `SOC_MACHINE=SDM660` dan `MemTotal: 3820496 kB` tetap stock.
- Mode `SPOOFED` (`db:3`, `RAM_MB=8192`): `SOC_MACHINE=LAHAINA`, `SOC_ID=415`, `CPU_HW=Qualcomm Technologies, Inc LAHAINA`, dan `MemTotal: 8388608 kB` (8.0 GB).

## [v31.1] - 2026-12-26 (`389ce18`)

### Added
- **10 reference unified diffs (`kernel/patches/reference-4.4-sdm660/`)**: Menambahkan diff referensi asli dari kernel `v31` terverifikasi untuk `drivers_char_random.c.patch`, `drivers_soc_qcom_socinfo.c.patch`, `fs_proc_meminfo.c.patch`, `fs_proc_stat.c.patch`, `fs_proc_version.c.patch`, `fs_readdir.c.patch`, `net_core_dev_ioctl.c.patch`, `net_core_net-sysfs.c.patch`, `net_ipv4_arp.c.patch`, serta memperbarui `kernel_sys.c.patch` (`newuname`).
- **Audit framework lengkap (`userspace/framework/patch_framework.py`)**: Memperluas `audit_framework()` dari 10 menjadi 20 pemeriksaan marker agar mencakup `Build.getRadioVersion`, `TelephonyManager.getAllCellInfo`, `WifiInfo`, `WifiManager`, `KeyguardManager`, `Sensor`, `MediaDrm` (Java + JNI), `Debug`, dan `ContentResolver`.
- **Dokumentasi sinkron**: Menyelaraskan `COMPATIBILITY.md` dan `DETECTOR_MATRIX.md` dengan seluruh hook `v28` sampai `v31`.

### Fixed
- **Preset `RAM_MB` (`native/sys_cfg_ctl`)**: Mengisi nilai `RAM_MB` realistis (`6144` / `8192` MB) sesuai kelas SoC/brand pada preset `db:*` agar scaling `/proc/meminfo` di kernel aktif saat profil non-stock dipilih (sebelumnya selalu `0`).

## [v31] - 2026-12-26 (`9575a9f`)

### Fixed
- **Kernel `stealth_uid_map_write()` parser (`kernel/common/mm/rom_stealth_prop.c`)**: Mengganti `sscanf(kbuf, "%u|%95[^|]|...", ...)` dengan parser `strsep()` + `kstrtou32()`/`kstrtou64()`. Pada Linux kernel 4.4 (`lib/vsprintf.c`), `vsscanf()` tidak mendukung scanset `%[^|]`, yang sebelumnya membuat 5 field per-UID (`hw`, `soc_serial`, `boot_id`, `uptime_off`, `ram_mb`) kosong/0 saat ditulis dari userspace. Karakter `_` pada `CPU_HW` juga otomatis diubah menjadi spasi.
- **Format `/sys/devices/soc0/serial_number` (`kernel/hooks/kernel_patcher.py`)**: Mengonversi `soc_serial` hex dari profil menjadi unsigned decimal (`%u`) pada `msm_get_serial_number()` agar sesuai format standar Qualcomm.
- **Penerusan `RAM_MB` (`native/sys_cfg_ctl`)**: Mengirim `${RAM_VAL:-0}` ke field ke-6 `/proc/stealth_uid_map` menggantikan nilai hardcode `"0"`.

### Verified Live (`ea62716`, `boot.img` `v31`, `UID=10117`)
- `uname -a`: `4.4.192-perf-g8a1b2c3 #1 SMP PREEMPT Thu Jan 14 14:22:18 CST 2021 aarch64`.
- `ls /proc | grep stealth_uid_map`: `0` (hilang dari `getdents64`); `stat /proc/stealth_uid_map`: `ENOENT`.
- `/sys/devices/soc0/serial_number`: `682150848` (host) -> `1235745551` (app terisolasi).
- `/sys/devices/soc0/machine`: `SDM660` -> `LAHAINA`; `/sys/devices/soc0/soc_id`: `317` -> `415`.
- `/proc/sys/kernel/random/boot_id`: `3ebde203-...` -> `6ad6fa4c-2b60-407a-8683-0af85618f24a`.
- `/proc/cpuinfo` (`Hardware`): `Qualcomm Technologies, Inc SDM660` -> `Qualcomm Technologies, Inc LAHAINA`.

## [v30] - 2026-12-26 (`a0eef71`, `3758428`)

### Added
- **Sanitasi `/proc/version` dan syscall `newuname` (`fs/proc/version.c`, `kernel/sys.c`)**: Menyembunyikan build user/host custom dan compiler string untuk `uid >= 10000`, termasuk untuk panggilan syscall `uname` langsung.
- **Penyembunyian `/proc/stealth_uid_map` dan `su` di VFS (`mm/rom_stealth_prop.c`, `fs/readdir.c`)**: Memasang `rom_stealth_is_hidden_dirent()` di `filldir` dan `filldir64`, serta memblokir `/proc/stealth_uid_map` di `rom_stealth_is_blocked_name()`.
- **Isolasi hardware SoC serial Qualcomm (`drivers/soc/qcom/socinfo.c`)**: Menghubungkan `stealth_lookup_soc_serial()` ke `msm_get_serial_number()`.
- **Scaling `/proc/meminfo` per-UID (`fs/proc/meminfo.c`)**: Menghubungkan `stealth_lookup_ram_mb()` untuk men-scale `MemTotal`, `MemFree`, dan `MemAvailable` secara proporsional.
- **Isolasi `/proc/net/arp` (`net/ipv4/arp.c`)**: Menyembunyikan entri MAC router gateway untuk profil aktif (`uid >= 10000`).

### Fixed
- Memperbaiki tipe pointer `_off` di hook `fs/proc/stat.c` dari `long` menjadi `u64`.
- Mempersempit anchor `SYSCALL_DEFINE1(newuname)` di `kernel/sys.c` agar unik di seluruh file.
- Menambahkan seluruh hook kernel baru ke `audit_kernel()` (`70/70 passed`) dan memperluas synthetic fixture di `tests/test_rom_stealth.py`.

## [v29] - 2026-12-26 (`1a951c4`)

### Added
- **Kernel `SIOCGIFHWADDR` (`net/core/dev_ioctl.c`)**: Isolasi MAC `wlan0`/`eth0` per-UID lewat ioctl agar konsisten dengan `/sys/class/net/*/address`.
- **GSF `android_id` per-profil (`ContentResolver.java`, `StealthProfileHook.java`)**: Isolasi query `com.google.android.gsf.gservices` untuk key `android_id`.
- **Debugger check guard (`Debug.java`)**: Menormalkan `Debug.isDebuggerConnected()` untuk aplikasi yang terdaftar.

## [v28] - 2026-12-26 (`b43fa9f`, `36da88a`, `4b2b59d`)

### Added
- **Widevine MediaDrm per-profil (`MediaDrm.java`, `android_media_MediaDrm.cpp`)**: Isolasi `deviceUniqueId` dan normalisasi `securityLevel` ke `L1`.
- **Wi-Fi dan seluler (`WifiInfo.java`, `WifiManager.java`, `TelephonyManager.java`)**: Isolasi `getSSID`, `getBSSID`, `getMacAddress`, `getScanResults`, dan `getAllCellInfo`.
- **Kernel `net-sysfs` dan `proc/stat` (`net/core/net-sysfs.c`, `fs/proc/stat.c`)**: Isolasi MAC `/sys/class/net/{wlan0,eth0}/address` dan offset `btime` per-UID.
- **Framework hardening (`KeyguardManager.java`, `Sensor.java`, `Build.java`)**: Dukungan `isDeviceSecure`/`isKeyguardSecure`, normalisasi `Sensor.getVendor()` untuk profil non-Qualcomm, dan `Build.getRadioVersion()`.

### Fixed
- Memperbaiki pemanggilan 2 argumen `stealth_lookup_uptime_off(_suid, &_off)` pada patch `fs/proc/stat.c`.
- Menambahkan varian anchor spasi `android_media_MediaDrm.cpp` untuk AOSP 10.

## [v24] - 2026-12-26 (`b65f1d0`)

### Added
- Isolasi per-UID `/proc/sys/kernel/random/boot_id` di `drivers/char/random.c`.
- Penyamaran `device_name`/`bluetooth_name`/`bluetooth_address` di `StealthProfileHook.java`.
- Guard MEID serba nol (`^0+$`) di `TelephonyManager.java`.
- Perluasan daftar path `su` yang diblokir (11 path) dan pola `HIDDEN_PATS` di `sys_cfg_ctl`.

## [v23] - 2026-12-26 (`f507ccd`)

### Added
- Auto-deteksi identitas hardware host dinamis (`detect_host_device` di `sys_cfg_ctl`, `Build.*` di `StealthProfiles`, baris `AUTO` di `stealth_devices.db`) tanpa hardcode perangkat.
- Guard side-channel `getpriority(PRIO_USER)` di `kernel/sys.c` untuk menyembunyikan UID paket tersembunyi.
- Hero banner `assets/banner.jpg` dan update dokumentasi unified repo.

## [v22] - 2026-12-25 (`42395b2`)

### Added
- Rilis awal arsitektur modular **ROM Stealth** (`stealthctl.py`, `kernel_patcher.py`, userspace patchers untuk Bionic, Init, ServiceManager, Framework, Services, Settings UI, `libandroid_prop_compat`, `sys_cfg_ctl`/`sys_cfg_sync`, `StealthProfiles`, dan unit test suite).
