# Tutorial Penerapan ROM Stealth ke Kernel Android

Panduan ini menjelaskan langkah demi langkah cara menerapkan lapisan kernel **ROM Stealth** ke source kernel Android (Linux `4.4` sampai `6.1+`, baik Non-GKI maupun GKI), cara menangani porting manual jika muncul `[NEEDS_PORT]`, cara build `boot.img`, serta cara memverifikasi hasilnya secara langsung di perangkat.

---

> **Butuh panduan lengkap end-to-end (Kernel + `NonGKI_Kernel_Build_2nd` SUSFS + Bionic v39.3 + Native HMA + AlwaysStrong + Zero-Real-Location-Leak + Device/Vendor) untuk porting ke ROM HP lain?** Baca **[docs/PORTING_OTHER_ROM.md](PORTING_OTHER_ROM.md)**.

---

## 1. Prasyarat

1. **Source tree kernel Android** (bisa berdiri sendiri atau di dalam tree AOSP, misalnya `kernel/xiaomi/sdm660`).
2. **Python 3.8+** di host build untuk menjalankan `stealthctl.py`.
3. **Konfigurasi defconfig kernel**:
   - `CONFIG_PROC_FS=y` (untuk `/proc/stealth_uid_map` dan hook procfs).
   - `CONFIG_SHMEM=y` (untuk shadow `prop_area` di `rom_stealth_maybe_wrap_prop_file()`).
   - Tidak memerlukan `CONFIG_KSU` (semua hook ROM Stealth independen dari KernelSU/BakaSU/Magisk/APatch).

---

## 2. Clone Repo ROM Stealth

Clone repo di sebelah atau di dalam tree AOSP (misalnya di `external/rom-stealth` atau folder terpisah):

```bash
git clone https://github.com/rahmajulianto/rom-stealth.git /path/to/rom-stealth
```

---

## 3. Penerapan Otomatis dengan `stealthctl.py`

### Langkah 1: Probe lingkungan AOSP dan kernel

Jalankan `probe` untuk memastikan versi kernel dan lokasi direktori terdeteksi benar:

```bash
python3 /path/to/rom-stealth/stealthctl.py probe /path/to/aosp \
  --kernel-dir /path/to/aosp/kernel/xiaomi/sdm660
```

### Langkah 2: Simulasi dengan `--dry-run`

Selalu jalankan `--dry-run` terlebih dahulu sebelum memodifikasi file kernel:

```bash
python3 /path/to/rom-stealth/stealthctl.py apply /path/to/aosp \
  --kernel-dir /path/to/aosp/kernel/xiaomi/sdm660 \
  --only kernel --dry-run
```

Perhatikan output tiap baris:
- `[DRY_RUN]`: anchor cocok dan siap dipasang otomatis.
- `[ALREADY]`: marker sudah terpasang (aman dijalankan berulang kali / idempotent).
- `[NEEDS_PORT]`: konteks upstream di file tersebut berbeda; perlu porting manual menggunakan reference patch (lihat Bagian 4).

### Langkah 3: Terapkan patch kernel

Jika hasil dry-run sudah sesuai, jalankan tanpa `--dry-run`:

```bash
python3 /path/to/rom-stealth/stealthctl.py apply /path/to/aosp \
  --kernel-dir /path/to/aosp/kernel/xiaomi/sdm660 \
  --only kernel
```

### Langkah 4: Audit seluruh marker kernel

Pastikan tidak ada marker yang terlewat:

```bash
python3 /path/to/rom-stealth/stealthctl.py audit /path/to/aosp \
  --kernel-dir /path/to/aosp/kernel/xiaomi/sdm660
```

Jika hanya menerapkan modul kernel (tanpa userspace), cek baris `[OK]` untuk seluruh item berawalan `kernel.*`.

---

## 4. Daftar Lengkap Hook Kernel dan Cara Porting Manual (`NEEDS_PORT`)

Jika target kernel Anda berasal dari branch yang lebih baru (misalnya `5.10`, `5.15`, `6.1`) atau punya modifikasi OEM sehingga `stealthctl.py` melaporkan `[NEEDS_PORT]`, buka file reference diff di `kernel/patches/reference-4.4-sdm660/` dan terapkan hook minimal sesuai tabel berikut:

| # | Komponen | File Target Kernel | Fungsi / Area Hook | Tujuan |
| --- | --- | --- | --- | --- |
| 1 | Core header & impl | `include/linux/rom_stealth.h`, `mm/rom_stealth_prop.c`, `mm/Makefile` | `obj-y += rom_stealth_prop.o` | Tabel per-UID (`/proc/stealth_uid_map`), `prctl` bridge, shmem `prop_area`, filter path & dirent |
| 2 | SELinux type oracle | `security/selinux/ss/services.c` | `string_to_context_struct()` | Menyembunyikan tipe SELinux root/custom ROM (`ksu`, `magisk`, `su`, `lineage_*`, `adbroot*`) dari `uid >= 10000` |
| 3 | SELinux `seqno` clamp | `security/selinux/selinuxfs.c` | `sel_write_access()` | Menahan `avd.seqno = 1U` untuk `uid >= 10000` |
| 4 | Open & Access guard | `fs/open.c` | `faccessat` / `do_faccessat`, `do_sys_open` / `do_sys_openat2` | Blokir path sensitif (`ENOENT`) dan bungkus `u:object_r:system_prop:s0` dengan shmem read-only |
| 5 | Stat & Readlink guard | `fs/stat.c` | `vfs_getattr_nosec`, `vfs_fstatat`/`vfs_statx`, `readlinkat`/`do_readlinkat` | Normalisasi inode `/data/local/tmp` ke `24` dan blokir path sensitif (`ENOENT`) |
| 6 | Statfs guard | `fs/statfs.c` | `user_statfs` / `SYSCALL_DEFINE2(statfs)` | Blokir probing `statvfs` pada path sensitif |
| 7 | Readdir filter | `fs/readdir.c` | `filldir`, `filldir64` | Menyembunyikan `stealth_uid_map` dan `su` dari `getdents`/`getdents64` |
| 8 | Maps & Map-files filter | `fs/proc/task_mmu.c`, `fs/proc/base.c` | `show_map_vma`, `proc_map_files_lookup` | Menyembunyikan mapping `frida`, `lsposed`, `magisk`, `stealth_prop`, dan `/data/adb` |
| 9 | Uptime & `btime` offset | `fs/proc/uptime.c`, `fs/proc/stat.c` | `uptime_proc_show`, `show_stat` | Offset `uptime` dan `btime` per-UID (`u64` offset) |
| 10 | `TracerPid` (stock) | `fs/proc/array.c` | `task_state` | **Pertahankan `TracerPid` stock (v39.2+)**: memaksa `TracerPid: 0` merusak self-ptrace canary Promon SHIELD / DexGuard (BRImo & Livin' crash `divide by zero`) |
| 11 | `/proc/version` & `uname` | `fs/proc/version.c`, `kernel/sys.c` | `version_proc_show`, `SYSCALL_DEFINE1(newuname)` | Membersihkan host/user/compiler custom untuk `uid >= 10000` |
| 12 | `prctl` & `getpriority` | `kernel/sys.c` | `SYSCALL_DEFINE5(prctl)`, `SYSCALL_DEFINE2(getpriority)` | Bridge `prctl(0x53544C50U)` (hanya `uid 0/1000`) dan filter UID side-channel `PRIO_USER` |
| 13 | `@jdwp-control` socket | `net/unix/af_unix.c` | `unix_find_other` | Mengembalikan `-ECONNREFUSED` untuk abstract socket `@jdwp-control` pada `uid >= 10000` |
| 14 | SoC & CPU identity | `drivers/base/soc.c`, `drivers/soc/qcom/socinfo.c`, `arch/arm64/kernel/cpuinfo.c` | `soc_info_get`, `msm_get_serial_number`, `c_show` | Isolasi `machine`, `soc_id`, `serial_number` (decimal `%u`), dan baris `Hardware:` per-UID |
| 15 | Boot ID per-UID | `drivers/char/random.c` | `proc_do_uuid` | Isolasi `/proc/sys/kernel/random/boot_id` per-UID |
| 16 | MAC `wlan0`/`eth0` | `net/core/net-sysfs.c`, `net/core/dev_ioctl.c` | `address_show`, `dev_ioctl` (`SIOCGIFHWADDR`) | Isolasi MAC interface per-UID yang konsisten antara sysfs dan ioctl |
| 17 | RAM scaling | `fs/proc/meminfo.c` | `meminfo_proc_show` | Men-scale `MemTotal`, `MemFree`, dan `MemAvailable` sesuai `ram_mb` profil |
| 18 | ARP neighbor privacy | `net/ipv4/arp.c` | `arp_seq_show` | Menyembunyikan entri MAC router di `/proc/net/arp` untuk profil aktif |

### Catatan Porting GKI (`5.10` / `5.15` / `6.1+`)

1. `mm/rom_stealth_prop.c` sudah memiliki guard `LINUX_VERSION_CODE` otomatis untuk:
   - `kernel_read` / `kernel_write` (`>= 4.14`)
   - `struct proc_ops` (`>= 5.6`)
   - `strscpy` (`>= 6.0`)
   - `d_alias` vs `d_u.d_alias` (`>= 6.8`)
2. Pada kernel `6.1+`, `proc_map_files_readdir` menggunakan Maple Tree (`VMA_ITERATOR` / `for_each_vma`), dan `vfs_getattr_nosec` mungkin menerima parameter `mnt_idmap`.
3. Karena hook berada di core VFS/SELinux/procfs, bangun image kernel dari source (bukan `.ko` out-of-tree). Jika memakai Kleaf/ABI check, nonaktifkan atau perbarui daftar simbol ABI jika diperlukan.

---

## 5. Protokol Komunikasi Userspace <-> Kernel (`/proc/stealth_uid_map`)

Kernel menyediakan node `/proc/stealth_uid_map` (permission `0600`, hanya bisa ditulis oleh `uid 0` dan `uid 1000`, serta disembunyikan dari `uid >= 10000` di `readdir` dan `stat`/`open`).

Format tiap baris yang ditulis oleh `sys_cfg_ctl`:

```text
<UID>|<CPU_HW>|<SOC_SERIAL_HEX>|<BOOT_ID_HEX_32>|<UPTIME_OFF_SEC>|<RAM_MB>
```

Contoh:

```text
10117|Qualcomm_Technologies,_Inc_LAHAINA|49a7fb0f|6ad6fa4c2b6007a468300af85618f24a|21115|8192
```

Perintah kontrol tambahan pada `/proc/stealth_uid_map`:
- `clear`: mengosongkan seluruh tabel `g_uid_map`.
- `hide_dev:<uid1>,<uid2>`: daftar UID aplikasi yang menyembunyikan status dev/ADB.
- `hide_al:<uid1>,<uid2>`: daftar UID aplikasi dengan filter daftar aplikasi aktif.
- `hidden_pkgs:<appid1>,<appid2>`: daftar AppID paket yang disembunyikan.

> **Penting:** Parser di `mm/rom_stealth_prop.c` menggunakan `strsep()` + `kstrtou32()`/`kstrtou64()` (bukan `sscanf` dengan `%[^|]`) karena `vsscanf()` di Linux kernel 4.4 tidak mendukung format scanset `%[...]`.

---

## 6. Build Kernel (`bootimage`) dan Partial Flash

### Build standar di tree AOSP

```bash
source build/envsetup.sh
lunch <target_device>-user
mka bootimage
```

### Build incremental cepat dengan `ninja` langsung (AOSP 10)

Jika `out/combined-<product>.ninja` sudah tersedia dan tidak ada perubahan file `.bp`:

```bash
JAVA_TOOL_OPTIONS='-XX:+IgnoreUnrecognizedVMOptions' \
JAVA_HOME="$PWD/prebuilts/jdk/jdk9/linux-x86" \
PATH="$PWD/prebuilts/jdk/jdk9/linux-x86/bin:$PWD/prebuilts/python/linux-x86/2.7.5/bin:$PATH" \
prebuilts/build-tools/linux-x86/bin/ninja -j$(nproc) \
  -f out/combined-<product>.ninja bootimage
```

### Partial flash `boot.img` via recovery (tanpa flash full ROM)

1. Masuk recovery (`adb reboot recovery`).
2. Push `boot.img` ke `/tmp/boot.img`.
3. Tulis ke partisi `boot` yang benar (cek path partisi perangkat Anda dulu, jangan asal):

```bash
adb push out/target/product/<device>/boot.img /tmp/boot.img
adb shell "dd if=/tmp/boot.img of=/dev/block/bootdevice/by-name/boot bs=4096 && sync && echo FLASH_OK=1"
```

Tunggu sampai `FLASH_OK=1` tercetak sebelum menjalankan `adb reboot`.

---

## 7. Verifikasi Live di Perangkat

### 7.1 Cek dasar dengan `stealthctl.py`

```bash
python3 stealthctl.py verify-device --serial <adb_serial>
```

Pastikan semua 9 pemeriksaan berstatus `[PASS]`, termasuk `selinux_enforcing`, `stealth_daemon`, dan `zero_custom_rom_props`.

### 7.2 Uji dinamis nyata dari konteks aplikasi (`uid >= 10000`)

Hook kernel ROM Stealth hanya aktif untuk proses aplikasi (`uid >= 10000`), bukan untuk `adb shell` (`uid 2000`) atau `root` (`uid 0`). Untuk membuktikan semua hook bekerja di runtime:

1. Install APK debuggable kecil (atau aplikasi target) lalu assign profil device non-stock lewat **App Profiles & Privacy** (`StealthProfiles`).
2. Jalankan perintah berikut via `run-as <package_name>`:

```bash
adb shell 'run-as <package_name> sh -c "
  echo UID=$(id -u)
  echo UNAME=$(uname -a)
  echo LS_PROC_STEALTH=$(ls /proc 2>/dev/null | grep -c stealth_uid_map)
  echo STAT_STEALTH=$(stat /proc/stealth_uid_map 2>&1)
  echo SOC_SERIAL=$(cat /sys/devices/soc0/serial_number)
  echo SOC_MACHINE=$(cat /sys/devices/soc0/machine)
  echo SOC_ID=$(cat /sys/devices/soc0/soc_id)
  echo BOOT_ID=$(cat /proc/sys/kernel/random/boot_id)
  echo CPU_HW=$(grep ^Hardware /proc/cpuinfo)
  echo MEMTOTAL=$(grep ^MemTotal /proc/meminfo)
"'
```

Hasil yang diharapkan saat profil aktif:
- `UNAME` tidak menampilkan build host/user/compiler custom.
- `LS_PROC_STEALTH` bernilai `0` dan `STAT_STEALTH` mengembalikan `No such file or directory`.
- `SOC_SERIAL` (format decimal), `SOC_MACHINE`, `SOC_ID`, `BOOT_ID`, `CPU_HW`, dan `MEMTOTAL` berubah mengikuti profil dan berbeda dari output `adb shell` host.

---

## 8. Troubleshooting Umum

| Gejala | Penyebab Umum | Solusi |
| --- | --- | --- |
| Semua nilai per-UID di app tetap sama dengan host | Parser `sscanf` lama (`%[^|]`) atau `sys_cfg_ctl` belum sinkron | Pastikan memakai `rom_stealth_prop.c` terbaru (`strsep()`), cek `getprop init.svc.sys_cfg_sync` = `running`, lalu klik `Regenerate IDs` atau jalankan `sys_cfg_ctl sync-all` |
| App crash saat start dengan error Bionic `prop_area` | Ownership file shmem di `rom_stealth_maybe_wrap_prop_file()` bukan root | Pastikan `file_inode(nf)->i_uid = GLOBAL_ROOT_UID` dan `i_mode = S_IFREG | 0444` tetap utuh |
| Compile error `incompatible pointer types` di `fs/proc/stat.c` | Variabel `_off` bertipe `long` alih-alih `u64` | Pastikan memakai `u64 _off = 0;` sesuai signature `stealth_lookup_uptime_off(u32, u64 *)` |
| `[NEEDS_PORT]` saat `apply --only kernel` | Konteks baris di kernel berbeda dengan anchor 4.4-5.15 | Buka patch referensi di `kernel/patches/reference-4.4-sdm660/`, pasang manual, lalu tambahkan varian anchor baru di `kernel/hooks/kernel_patcher.py` |
