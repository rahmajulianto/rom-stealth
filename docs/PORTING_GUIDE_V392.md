# ROM Stealth v39.2 + BakaSU 42701 + SUSFS v2.4.0 + BRENE Porting Guide

Alur lengkap porting stack ROM Stealth + AlwaysStrong Native + BakaSU + SUSFS v2.4.0 + BRENE ke ROM / perangkat Android lain:

## 1. Kernel (Non-GKI 4.4 / 4.9 / 4.14 / 4.19 atau GKI)
1. Integrasikan `Baka-SU/BakaSU` (`main`) ke `KernelSU/kernel/` (`KSU_LOCAL_VERSION := 12001`, `BakaSU 42701`).
2. Terapkan patch `SUSFS v2.4.0` dari `JackA1ltman/NonGKI_Kernel_Build_2nd` yang sesuai versi kernel target (`fs/susfs.c`, `include/linux/susfs.h`, hook `fs/namei.c`, `fs/stat.c`, `fs/readdir.c`, `fs/proc_namespace.c`, `fs/proc/task_mmu.c`, `fs/proc/cmdline.c`, `block/ioprio.c`, `kernel/sys.c`).
3. Integrasikan `mm/rom_stealth_prop.c` dan header `include/linux/rom_stealth.h` untuk per-UID `/dev/__properties__` wrapping, mount hiding, dan OEM marker filtering.
4. Pastikan `CONFIG_KSU=y`, `CONFIG_KSU_SUSFS=y`, `CONFIG_KSU_SUSFS_SUS_PATH=y`, `CONFIG_KSU_SUSFS_SUS_MOUNT=y`, `CONFIG_KSU_SUSFS_SUS_KSTAT=y`, `CONFIG_KSU_SUSFS_TRY_UMOUNT=y`, `CONFIG_KSU_SUSFS_SPOOF_UNAME=y`, `CONFIG_KSU_SUSFS_ENABLE_LOG=y`, `CONFIG_KSU_SUSFS_HIDE_KSU_SUSFS_SYMBOLS=y`, `CONFIG_KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG=y`, `CONFIG_KSU_SUSFS_OPEN_REDIRECT=y`, `CONFIG_KSU_SUSFS_SUS_MAP=y` aktif di defconfig target.

## 2. Userspace Native (`external/stealth_native`)
1. Salin `sys_cfg_ctl`, `sys_cfg_sync`, `sys_fs_ctl` (biner SUSFS v2.4.0 AArch64 dari BRENE), `init.sys_cfg.rc`, `stealth_devices.db`, dan policy `sepolicy/private/sys_cfg_sync.te` + `file_contexts`.
2. Pastikan label SELinux `/system/bin/sys_cfg_sync` adalah `u:object_r:sys_cfg_sync_exec:s0`.
3. `sys_cfg_sync` menjalankan `apply_brene_susfs()` saat boot (global untuk semua UID >= 10000): `enable_avc_log_spoofing 1`, `hide_sus_mnts_for_non_su_procs 1`, `set_sus_path_uid_filter`, `add_sus_path_loop` (path root/TWRP/Fox/ADB/SELinux/stealth), `add_sus_kstat_statically /data/local/tmp`, serta `set_priority_uid_filter` yang otomatis refresh dinamis via `pm list packages -U` saat app baru diinstall tanpa reboot.

## 3. Framework, SettingsProvider & AlwaysStrong Native
1. Terapkan patch `frameworks/base`:
   - `RomStealth.java`, `StealthProfileHook.java` (per-app device/prop/location/applist/a11y/dev-options isolation).
   - `AlwaysStrongEngine.java` (PIF + Keybox + RKP-Mfr-Auto-Match, default OFF = zero hooks saat dimatikan).
   - `SettingsProvider.java`: sembunyikan key `always_strong_*` dan `rom_stealth_*` dari bulk query (`getAllGlobalSettings`/`getAllSecureSettings`) serta samarkan key developer/mock/a11y sesuai target list.
2. Untuk Settings UI: pertahankan resource asli ROM (`orig_settings/Settings.apk`) lalu injeksi `classes2.dex` (`AlwaysStrongMd3.java`, `AlwaysStrongData.java`, `AlwaysStrongPrefsController.java`, `RomStealthUiController.java` termasuk toggle `Stay Awake on USB`) via `build_as_md3_settings.sh` agar tema/About Phone/aset bawaan ROM tidak rusak.

## 4. Verifikasi Wajib Sebelum Rilis
1. Boot `Enforcing`, `init.svc.sys_cfg_sync=running`, `fs_guard.status` (`ver=v2.4.0`), dan 0 AVC denial berulang.
2. Uji `Duck Detector` (`0 Danger, 0 Warning, 22 Ready`), `Play Integrity` (`MEETS_STRONG_INTEGRITY`), `BRImo`, `Livin`, `GoPay`, `ShopeePay`, dan `StealthLocation`.
3. Repack OTA ZIP (`e2fsck -f -n`, `unzip -t`, `sha256sum`) tanpa pernah menyertakan `keybox.xml` atau private signing key ke repositori publik.
