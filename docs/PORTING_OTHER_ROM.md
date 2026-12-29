# Panduan & Alur Lengkap Porting ROM Stealth v39.3 ke ROM HP Lain

Dokumen ini menjelaskan **alur arsitektur lengkap** dan **langkah demi langkah** untuk membawa seluruh stack **ROM Stealth v39.3** (isolasi multi-profil kernel + userspace, Native HMA tanpa Zygisk, Native AlwaysStrong Play Integrity, Zero-Real-Location-Leak `StealthLocation`, serta integrasi opsional BakaSU + SUSFS via [`NonGKI_Kernel_Build_2nd`](https://github.com/JackA1ltman/NonGKI_Kernel_Build_2nd)) ke **ROM dan perangkat Android lain** (Android `10` sampai `14+`, kernel Non-GKI `4.4` sampai `5.4` maupun GKI `5.10` sampai `6.12`).

---

## 1. Alur Arsitektur End-to-End

```mermaid
flowchart TD
    A["1. Siapkan Source ROM Target (AOSP 10-14+) + Device/Vendor/Kernel Tree"] --> B["2. Kernel Layer"]
    B --> B1["2a. ROM Stealth Kernel Core (stealthctl.py --only kernel)"]
    B --> B2["2b. Opsional Root+Hide: BakaSU + SUSFS (NonGKI_Kernel_Build_2nd / susfs4ksu)"]
    B1 --> C["3. Native Userspace Layer"]
    B2 --> C
    C --> C1["3a. Clean Bionic v39.3 (system_property_api.cpp + AsIsGraphicsHalCaller + MAP_FIXED)"]
    C --> C2["3b. Init (vbmeta digest / serial-safe snet) + ServiceManager + SELinux Rootless"]
    C1 --> D["4. Framework & Services Layer"]
    C2 --> D
    D --> D1["4a. StealthProfileHook + IsolatedProcess prctl + Native HMA (PMS/ComputerEngine)"]
    D --> D2["4b. Zero-Real-Location-Leak (LMS passive GMS FLP + GnssLocationProvider + WifiScanner + Telephony)"]
    D --> D3["4c. Native AlwaysStrong (AlwaysStrongEngine + KeyStore + RKP-Mfr-Auto-Match)"]
    D1 --> E["5. Settings UI + StealthProfiles + StealthLocation + Device/Vendor Makefiles"]
    D2 --> E
    D3 --> E
    E --> F["6. Build ROM / Repack OTA + Flash via TWRP/Recovery"]
    F --> G["7. Verifikasi Live 6 Titik di HP Target"]
```

---

## 2. Status Versi Komponen & Pilihan Stack

| Komponen | Versi Terverifikasi di Build `lavender` (`v39.3`) | Versi Terbaru Upstream | Catatan Porting ke HP Lain |
| --- | --- | --- | --- |
| **ROM Stealth Core** | `v39.3` (zero-inline-hook Bionic + Zero-Real-Location-Leak) | Latest (`main`) | Wajib dipasang lewat `stealthctl.py` + `bionic_v39_3_clean.patch` |
| **Native HMA (Hide My Applist)** | Native di `PackageManagerService` / `ComputerEngine` + `AppOps` + `AMS` + `IMM` + `UsageStats` + kernel `getpriority`/VFS (tanpa Zygisk/LSPosed) | Referensi fitur: `frknkrc44/HMA-OSS` (`oss-179`) | Jangan pasang Zygisk/LSPosed jika target bebas deteksi Zygote; gunakan HMA native ROM Stealth |
| **Native AlwaysStrong + RKP Auto-Match** | Native `AlwaysStrongEngine.java` + `KeyStore.java` + Settings UI (strict opt-in, 0 hook saat OFF) | Referensi: `Evokerr/AlwaysStrong` + `Najip/RKP-Mfr-Auto-Match` | Keybox & PIF JSON diimpor manual dari Settings; jangan pernah commit `keybox.xml` ke Git |
| **SUSFS** | `v1.5.5` (freeze resmi `simonpunk/susfs4ksu` untuk Non-GKI `4.9`-`5.4`) | `v2.4.0` (resmi `susfs4ksu` GKI `5.10`-`6.12` & backport Non-GKI `4.4`-`5.4` di `JackA1ltman/NonGKI_Kernel_Build_2nd`) | Untuk HP baru Non-GKI (`4.4`-`5.4`) pakai `NonGKI_Kernel_Build_2nd` `Patches/Patch/susfs_patch_to_<ver>.patch` (`v2.4.0`) + BakaSU terbaru; untuk GKI (`5.10`-`6.12`) pakai branch `gki-android*` resmi `simonpunk/susfs4ksu` |
| **BakaSU / KernelSU** | `BakaSU` (`KSU_LOCAL_VERSION=12000`, cocok SUSFS `v1.5.5`) | `Baka-SU/BakaSU` `main` (cocok SUSFS `v2.x`) | Harus dipasangkan sesuai versi SUSFS (BakaSU baru untuk SUSFS `v2.4.0`, atau tanpa KSU sama sekali karena ROM Stealth 100% root-agnostic) |

---

## 3. Langkah Demi Langkah Porting ke ROM & HP Lain

### Tahap 1: Siapkan Source Tree ROM Target

Pastikan Anda sudah bisa melakukan build standar (clean/dirty) ROM target (`aosp_root`) untuk HP baru (`<vendor>/<codename>`) sebelum menambahkan patch:

```bash
cd /path/to/aosp
git clone https://github.com/rahmajulianto/rom-stealth.git external/rom-stealth

# Probe otomatis struktur AOSP, versi Android, dan versi kernel HP target
python3 external/rom-stealth/stealthctl.py probe /path/to/aosp \
  --kernel-dir /path/to/aosp/kernel/<vendor>/<platform>
```

Periksa output `probe`:
- Pastikan `android_api`, `kernel_version`, `pms_kind` (`pms-a10-12` atau `computer-a13+`), dan `sepolicy_dir` terdeteksi benar.
- Jika `probe` menemukan `ro.build.selinux=1` di `device/` atau `vendor/`, hapus baris itu dari makefile target agar tidak membocorkan status custom ROM.

---

### Tahap 2: Integrasi Kernel HP Target

#### Opsi A: Kernel Rootless (Paling Bersih, Tanpa KSU/SUSFS)
ROM Stealth berjalan penuh tanpa root berkat daemon SELinux `u:r:sys_cfg_sync:s0`. Langsung jalankan:

```bash
python3 external/rom-stealth/stealthctl.py apply /path/to/aosp \
  --kernel-dir /path/to/aosp/kernel/<vendor>/<platform> \
  --only kernel --dry-run

# Jika anchor cocok, terapkan:
python3 external/rom-stealth/stealthctl.py apply /path/to/aosp \
  --kernel-dir /path/to/aosp/kernel/<vendor>/<platform> \
  --only kernel
```

#### Opsi B: Kernel dengan BakaSU + SUSFS Terbaru (`NonGKI_Kernel_Build_2nd` atau `susfs4ksu`)
Jika Anda butuh BakaSU + SUSFS pada kernel Non-GKI (`4.4`, `4.9`, `4.14`, `4.19`, `5.4`) seperti workflow [`JackA1ltman/NonGKI_Kernel_Build_2nd`](https://github.com/JackA1ltman/NonGKI_Kernel_Build_2nd):

1. **Pasang BakaSU terlebih dahulu** di root folder kernel target:
   ```bash
   cd /path/to/aosp/kernel/<vendor>/<platform>
   curl -LSs "https://raw.githubusercontent.com/Baka-SU/BakaSU/refs/heads/main/kernel/setup.sh" | bash -s main
   ```
2. **Pasang patch SUSFS `v2.4.0`** sesuai versi mayor.minor kernel Anda:
   - Non-GKI (`4.4` / `4.9` / `4.14` / `4.19` / `5.4`): ambil `Patches/Patch/susfs_patch_to_<ver>.patch` dari `JackA1ltman/NonGKI_Kernel_Build_2nd` dan terapkan dengan `patch -p1 < susfs_patch_to_<ver>.patch` (selesaikan file `.rej` jika ada).
   - GKI (`5.10` / `5.15` / `6.1` / `6.6` / `6.12`): gunakan branch `gki-android*` resmi dari `https://gitlab.com/simonpunk/susfs4ksu`.
3. **Aktifkan defconfig KSU + SUSFS** pada `arch/arm64/configs/<device>_defconfig`:
   ```kconfig
   CONFIG_KSU=y
   CONFIG_KSU_SUSFS=y
   CONFIG_KSU_SUSFS_SUS_PATH=y
   CONFIG_KSU_SUSFS_SUS_MOUNT=y
   CONFIG_KSU_SUSFS_SUS_KSTAT=y
   CONFIG_KSU_SUSFS_SPOOF_UNAME=y
   CONFIG_KSU_SUSFS_HIDE_KSU_SUSFS_SYMBOLS=y
   CONFIG_KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG=y
   CONFIG_KSU_SUSFS_OPEN_REDIRECT=y
   CONFIG_KSU_SUSFS_SUS_MAP=y
   ```
4. **Baru terapkan ROM Stealth kernel hooks** di atasnya:
   ```bash
   python3 external/rom-stealth/stealthctl.py apply /path/to/aosp \
     --kernel-dir /path/to/aosp/kernel/<vendor>/<platform> \
     --only kernel
   ```

#### Aturan Wajib Anti-Crash & Anti-Detector di Kernel (`v39.2` / `v39.3`)
Saat menyelesaikan `[NEEDS_PORT]` di kernel HP baru, pastikan 4 aturan ini **tidak pernah dilanggar**:
1. **Jangan paksa `TracerPid: 0` di `fs/proc/array.c`**. Promon SHIELD / DexGuard (BRImo, Livin' by Mandiri) memakai self-ptrace canary; memalsukan `TracerPid: 0` membuat app langsung crash `ArithmeticException: divide by zero`.
2. **Jangan sembunyikan mount `usb-ffs` atau `/adb` di `fs/proc_namespace.c`**. Hanya filter `magisk` dan `kernelsu` agar tidak menimbulkan gap `peer group` (`shared:24`) di Duck Detector.
3. **Gunakan `rs_rebuild_prop_area_trie()` kontigu** (sudah ada di `kernel/common/mm/rom_stealth_prop.c`) dan tampilkan VMA shmem properti sebagai `/dev/__properties__/u:object_r:*` di `fs/proc/task_mmu.c` agar tidak ada jejak `(deleted)` di `/proc/self/maps`.
4. **Atur default OEM marker sesuai brand HP host** pada `rom_stealth_prop.c` (`xiaomi` untuk Redmi/POCO, atau ganti ke brand OEM HP target jika non-Xiaomi).

---

### Tahap 3: Integrasi Userspace (Bionic, Init, ServiceManager, Framework, Services, SELinux)

#### 3.1 Terapkan Patch Otomatis `stealthctl.py`

```bash
# Preview seluruh userspace dulu
python3 external/rom-stealth/stealthctl.py apply /path/to/aosp \
  --only init,servicemanager,framework,services,settings_ui,sepolicy,native,app --dry-run

# Terapkan
python3 external/rom-stealth/stealthctl.py apply /path/to/aosp \
  --only init,servicemanager,framework,services,settings_ui,sepolicy,native,app
```

#### 3.2 Pasang Clean Bionic `v39.3` (Wajib untuk ShopeePay / Anti-Hook)
Jangan lagi menggunakan `System.loadLibrary("android_prop_compat")` atau inline patching `.text` `libc.so` karena memicu blokir server (`ShopeePay error: 90309999`) akibat ketidaksinkronan `linker64` `solist` vs `/proc/self/maps`.

Sebagai gantinya, port referensi [`userspace/patches/reference-aosp10/bionic_v39_3_clean.patch`](../userspace/patches/reference-aosp10/bionic_v39_3_clean.patch) ke `bionic/libc/` ROM target Anda:
1. `bionic/libc/bionic/system_property_api.cpp` + `libc.map.txt`:
   - Ekspor `__bionic_set_process_prop_overrides()` (`kAsMaxProps=256`, `key[96]`, upsert semantics, panjang return aman terhadap `PROP_VALUE_MAX`).
   - Implementasikan `AsIsGraphicsHalCaller(__builtin_return_address(0))` (`prctl(PR_GET_NAME)` untuk `RenderThread`/`hwui` + weak `__loader_dladdr` untuk `/vendor/*`, `libEGL`, `libGLES`, `libhardware`, `gralloc`, `adreno`, `libcutils`, `libmedia`, dan driver GPU khusus SoC target seperti `mali`/`powervr`/`exynos` jika HP target non-Qualcomm!).
   - Fallback `AsLookupKernelPlatformOverride()` via `prctl(0x53544C53UL)` agar `ro.board.platform` ikut ter-spoof di child `getprop` tanpa memicu crash `EGL_NOT_INITIALIZED`.
   - Bungkus `__system_property_foreach()` agar enumerasi native konsisten dengan `__system_property_get()`.
2. `bionic/libc/system_properties/prop_area.cpp`, `context_node.cpp`, `CachedProperty.h`:
   - Remap in-place `MAP_FIXED` ketika `getuid()` berubah pasca-fork dari Zygote + guard `cached_uid_` pada `CachedProperty` agar tidak terjadi `SEGV_MAPERR` di `tzset_unlocked`.
3. `frameworks/base/core/jni/android_os_SystemProperties.cpp` + `SystemProperties.java`:
   - Sudah ditangani otomatis oleh `patch_framework.py` (`setProcessNativeProps()` & `readStealthKernelConf()` via `prctl(0x53544C54UL)`).

#### 3.3 Pastikan Native HMA & Zero-Real-Location-Leak Terpasang Penuh
Verifikasi lewat `audit`:

```bash
python3 external/rom-stealth/stealthctl.py audit /path/to/aosp \
  --kernel-dir /path/to/aosp/kernel/<vendor>/<platform>
```

Untuk lokasi (`Zero-Real-Location-Leak`), jika ROM target memakai AOSP 12–14+ (`LocationProviderManager` / `MockLocationProvider`), port logika yang sama dari `LocationManagerService.java` AOSP 10:
- `Location.isFromMockProvider()` / `Location.isMock()` mengembalikan flag asli **hanya** untuk `system_server` dan proses GMS FLP (`com.google.android.gms` selain `.unstable`), serta selalu `false` + strip bit `HAS_MOCK_PROVIDER_MASK` untuk semua aplikasi user (terdaftar maupun tidak terdaftar).
- Passive provider tetap meloloskan fix `StealthLocation` ke `com.google.android.gms` agar `FusedLocationProvider` (`fine` & `coarse`) masuk mode Mock Override.
- Set `Settings.Global.putInt(..., "rom_stealth_loc_active", 1/0)` saat mock aktif/berhenti agar `GnssLocationProvider`, `WifiManager`, `WifiScanner`, `TelephonyManager`, dan `TelephonyRegistry` memblokir lokasi asli bagi aplikasi user, GMS NLP, dan Qualcomm/vendor NLP sambil mempertahankan `system_server`, `Settings` (UI Wi-Fi), `SystemUI`, dan `com.android.phone`.

#### 3.4 Integrasi Native AlwaysStrong + RKP Manufacturer Auto-Match (Opsional untuk Play Integrity STRONG)
1. Salin `AlwaysStrongEngine.java` (`frameworks/base/core/java/com/android/internal/util/custom/AlwaysStrongEngine.java`) dan hook `KeyStore.java` / `Instrumentation.java` / `ActivityThread.java` dari referensi [`rahmajulianto/nusantara10-lavender`](https://github.com/rahmajulianto/nusantara10-lavender/tree/main/patches/v39_2_alwaysstrong_final).
2. Pastikan semua toggle bersifat **strict opt-in** (default OFF, nol hook & nol fallback saat dimatikan).
3. Pastikan `ro.boot.vbmeta.digest` di `system/core/init/property_service.cpp` memakai SHA-256 `vbmeta` yang sesuai dengan perangkat target.

---

### Tahap 4: Integrasi Device Tree & Vendor Tree HP Target

1. **Device Makefile** (`device/<vendor>/<codename>/<device>.mk` atau `device.mk`):
   ```makefile
   $(call inherit-product, external/rom-stealth/device/rom_stealth.mk)
   ```
   Tambahkan `StealthLocation` ke `PRODUCT_PACKAGES` jika Anda menyertakan `packages/apps/StealthLocation`.
2. **BoardConfig** (`device/<vendor>/<codename>/BoardConfig.mk`):
   ```makefile
   -include external/rom-stealth/device/BoardConfigStealth.mk
   ```
   Periksa juga apakah HP target memakai dynamic partitions (`BOARD_SUPER_PARTITION_SIZE`) atau partisi A/B (`AB_OTA_UPDATER`); file `BoardConfigStealth.mk` hanya mendaftarkan direktori `sepolicy/private` dan aman untuk A-only maupun A/B.
3. **Vendor Tree** (`vendor/<vendor>/<codename>/`):
   - Blob vendor proprietary umumnya **tidak perlu diubah** untuk ROM Stealth.
   - Cek `vendor/<vendor>/<codename>/proprietary/vendor/etc/fstab.*` (atau di device tree `rootdir/etc/fstab.*`): jika ingin `/data` unencrypted tanpa DFE terpisah, ganti `fileencryption=...` ke `encryptable=footer` (opsional, butuh Format Data sekali).
   - Cek `vendor/etc/build.prop` & `system/build.prop`: pastikan tidak ada `ro.build.selinux=1`, `ro.build.type=userdebug`, atau `ro.build.tags=test-keys` (selalu build varian **`-user`** dengan signing key `release-keys`).

---

### Tahap 5: Build & Flash ke Perangkat Target

```bash
source build/envsetup.sh
lunch <rom>_<codename>-user

# Build penuh (pertama kali di HP baru)
mka bacon
# atau target spesifik bila incremental:
mka bootimage framework services libc libandroid_runtime SettingsProvider Settings StealthProfiles StealthLocation sys_cfg_ctl sys_cfg_sync
```

Flash via Custom Recovery (TWRP / OrangeFox / Lineage Recovery):
1. Jika berpindah basis ROM atau mengubah flag enkripsi `fstab`, lakukan Wipe System/Vendor/Cache + **Format Data**.
2. Flash ROM ZIP + GApps (karena `addon.d` dihapus demi stealth, selalu flash GApps tepat setelah dirty flash ROM).
3. Reboot ke sistem dan pantau `adb logcat` sampai `sys.boot_completed=1`.

---

### Tahap 6: Verifikasi Live 6 Titik Wajib di HP Baru

Jangan anggap porting selesai hanya karena build sukses. Uji 6 titik berikut langsung di HP target:

1. **Dasar & SELinux**:
   ```bash
   python3 external/rom-stealth/stealthctl.py verify-device --serial <serial>
   adb shell getenforce   # Wajib Enforcing
   adb shell dmesg | grep -i "avc:.*sys_cfg_sync"   # Wajib 0 baris
   ```
2. **Duck Detector (`com.eltavine.duckdetector`)**: target `0 Danger`, `0 Warning`, `Overview: Clear`, `Location Risk: No local contract mismatch observed`.
3. **Play Integrity**: aktifkan AlwaysStrong + impor `pif.json` & `keybox.xml` di Settings -> verifikasi `MEETS_BASIC_INTEGRITY`, `MEETS_DEVICE_INTEGRITY`, `MEETS_STRONG_INTEGRITY`.
4. **Aplikasi Banking & E-Wallet**:
   - Uji **BRImo** & **Livin' by Mandiri** (pastikan lolos Promon SHIELD tanpa `ArithmeticException: divide by zero`).
   - Uji **ShopeePay** sampai trigger login (`OtpVerifyActivity`, pastikan 0 `error: 90309999`) pada profil `default` maupun profil spoofed dengan `Deep Native Property Sync = ON`.
   - Uji **GoPay** dan **Play Store**.
5. **Isolasi Multi-Profil (`StealthProfiles`)**: uji minimal 2 profil berbeda (`default` vs profil spoofed) dan pastikan container `/data/data`, `SSAID`, `MediaDrm`, `ro.serialno`, `ro.board.platform`, `ro.boot.cpuid`, `ro.ril.miui.imei0/1`, `boot_id`, dan child `getprop` 100% terpisah serta `RenderThread` tidak crash.
6. **Zero-Real-Location-Leak (`StealthLocation`)**:
   - Aktifkan mock di `StealthLocation`, lalu cek:
     ```bash
     adb shell "dumpsys location | grep -A 12 'Last Known Locations:'"
     adb shell "dumpsys activity service com.google.android.gms/com.google.android.location.internal.GoogleLocationManagerService | grep -E 'enabled providers=|last location \('"
     ```
   - Pastikan baik `LocationManager` (`gps`/`network`/`fused`/`passive`) maupun GMS `FusedLocationProvider` (`fine` dan `coarse`) 100% menampilkan koordinat `StealthLocation`, aplikasi membaca `isFromMockProvider() == false`, Wi-Fi/Cell/NMEA scan = `0` untuk aplikasi, dan menu **Settings -> Wi-Fi** tetap memindai AP sekitar secara normal.
