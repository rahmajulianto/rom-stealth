## v40.1 (2026-12-31)

- **Kernel Concurrency & Zero-Stutter Fast Paths (`mm/rom_stealth_prop.c`, `fs/readdir.c`)**:
  - Replaced global `DEFINE_SPINLOCK(stealth_lock)` (`spin_lock_irqsave`) with `DEFINE_RWLOCK(stealth_lock)`: 19 read hot-paths now execute concurrently via `read_lock()`/`read_unlock()` without disabling IRQs across all 8 cores, while 8 write paths remain protected by `write_lock_irqsave()`.
  - Added lock-free `READ_ONCE(cnt) == 0` early-return fast paths for `g_hide_dev_cnt`, `g_hide_al_cnt`, `g_strict_al_cnt`, `g_iso_storage_cnt`, and `g_hidden_appid_cnt`.
  - Gated `ilookup()` / SUSFS / inode adjustment inside `fs/readdir.c` (`filldir`/`filldir64`) behind `from_kuid(&init_user_ns, current_uid()) >= 10000U` so `system_server`, `SurfaceFlinger`, `installd`, and `zygote` avoid per-dirent inode hash-table lock contention.
- **Userspace Daemon & Perf Profile (`native/sys_cfg_sync`, `native/init.sys_cfg.rc`)**:
  - Replaced 15-second `pm list packages -3` (full ART JVM fork) polling with lightweight `stat -c %Y /data/system/packages.xml` mtime checks every 10 seconds, keeping instant 150 ms response when `APP_IPC/.req` arrives.
  - Tuned `balance` mode touch input boost (`0:1536000 4:1747200`, `120 ms`), `top-app/schedtune.boost 15`, `foreground/schedtune.boost 8`, `kgsl/default_pwrlevel 3`, and `vm.swappiness 45` for consistent 60 fps responsiveness.
- **Android 10 Framework Compatibility (`Shader.TileMode.DECAL`)**:
  - Exposed `Shader.TileMode.DECAL(3)` backed by Android 10 Skia's native `SkShader::kDecal_TileMode = 3`, fixing `java.lang.NoSuchFieldError: No field DECAL` crashes in FinaSU Manager v2.2.3 and Compose/Haze apps.
- **SystemUI iOS 27 Liquid Glass Reconstruction**:
  - Single-pass 1/10th downscale RenderScript blur shared by backdrop and tiles, zero UI-thread `getPixel()`, custom uniform-weight geometric vector clock (`Path.Op.UNION`, zero per-frame `requestLayout()` morph), authentic Portrait + Landscape Control Center reflow, expanded Brightness / 3-Slider Volume / 7-Row Connectivity overlays, and full Light/Dark adaptive contrast.
  - Verified on Redmi Note 7 (`lavender`, Android 10, Linux `4.4.302-perf #29`): SystemUI jank reduced from `19.59%` (`150 ms` p99) to `7.36%` (`11 ms` p90 / `46 ms` p99), `0` slow bitmap uploads, `0` slow draw commands.
- **4-Stack Audit Documentation**:
  - Documented compatibility matrix between `rom-stealth`, `LyraVoid/FinaSU`, `rrr333nnn333/BRENE`, and `PerformanC/Treat-Wheel-Zygisk`.

## v40.0 (2026-12-31) - FinaSU v2.2.3 + SUSFS v2.4.0 + ROM Stealth Deduplication, AlwaysStrong RFC 5280 & ArrowOS-HK UI
- **FinaSU v2.2.3 vs SUSFS v2.4.0 vs ROM Stealth Deduplication (Kernel + Daemon + Universal Auto-Patcher)**:
  - **Single-Owner AVC Log Spoofing (`drivers/kernelsu/feature/avc_spoof.c`)**: Skipped duplicate `slow_avc_audit` kprobe registration when `CONFIG_KSU_SUSFS` inline AVC spoofing is compiled in, while retaining `KSU_FEATURE_AVC_SPOOF` feature registration for FinaSU Manager compatibility.
  - **Inode & Stat Precedence (`fs/readdir.c`, `fs/proc/task_mmu.c`, `fs/stat.c`)**: Ungated `rom_stealth_adjust_inode()` outside `CONFIG_KSU_SUSFS_SUS_PATH` and added `susfs_is_inode_sus_kstat()` guards across `filldir`, `filldir64`, and `show_map_vma` so SUSFS `sus_kstat` consistently takes precedence over per-UID inode isolation.
  - **Priority Syscall Symmetry (`kernel/sys.c`)**: Mirrored `rom_stealth_is_strict_applist_current()` / `rom_stealth_is_hide_applist_current()` filtering symmetrically into `setpriority(PRIO_USER)` alongside `getpriority(PRIO_USER)` to prevent bidirectional `B6` mismatches.
  - **Uname & `/proc/version` Alignment (`fs/proc/version.c`)**: Synchronized `version_proc_show()` with `susfs_spoof_uname()` (`susfs_is_uname_spoof_buffer_set`) so `uname(2)` and `/proc/version` always agree.
  - **Ownership Telemetry (`native/sys_cfg_sync`)**: Added explicit owner reporting (`owner_avc`, `owner_mount`, `owner_path`, `owner_selinux_hide`, `owner_adb`, `owner_zygisk`) in `/data/misc/stealth_profiles/.tmp/fs_guard.status`.
- **AlwaysStrong Key Attestation RFC 5280 Hardening (`userspace/framework/AlwaysStrongEngine.java`)**:
  - Clamped Keymaster 4.0 epoch `notBefore` (`1970-01-01`) to issuer CA `notBefore` and guarded `notAfter` validity window on forged leaf certificates.
  - Added RFC 5280 `AuthorityKeyIdentifier` (`OID 2.5.29.35`) derived from issuer `SubjectKeyIdentifier` (`OID 2.5.29.14`).
- **ArrowOS-HK UI Redesign (`userspace/md3_settings/`, `userspace/settings_ui/`, `app/StealthProfiles/`)**:
  - Rebuilt Settings, About Phone, ROM Stealth, AlwaysStrong, and StealthProfiles around ArrowOS-HK tonal slate surfaces (`#101113`/`#1E2024` dark, `#EFF1F4`/`#FFFFFF` light), `18dp` flat grouped cards, `36dp` soft neutral circular monochrome icon wells, and a single calm accent (`#1A73E8`/`#8AB4F8`).
  - Removed rainbow gradient icon tiles, decorative header shields, decorative checkmarks, and stray pill badges; replaced with live 2x2 SELinux/daemon/kernel/protection telemetry and live About Phone RAM/storage hardware cards while preserving Nusantara Project EOL identity.
- **Verification**: All `23/23` unit tests pass (`test_v40_finasu_dedup_and_consistency_hooks` added), live kernel audit clean on `lavender` (`4.4.302-perf #28`), and Duck Detector `2026.12.30-2c38fc8b342b (1310)` verified live at `0 Danger, 0 Warning, 22 Ready, 0 Pending (Overview: Clear)`.

## v39.9 (2026-12-31) - FinaSU v2.2.3 + Built-in FolkZygisk/Sui Duck 0/0 Hardening & Global/Per-App Uptime Change
- **Duck Detector `2026.12.30 (Build 1310)` `0 Danger, 0 Warning, 22 Ready (Overview: Clear)` with FinaSU v2.2.3 + Built-in FolkZygisk (`Injected`) + Built-in Sui + SUSFS v2.4.0**:
  - **FinaSU `selinux_hide_auto.c` Constant-Time & Dynamic `policydb` Hardening (`kernel_patcher.py` #38 + `finasu_selinux_hide_auto.c.patch`)**:
    - Rejects non-stock `:adbroot*:` contexts *after* backup/live policy lookup so `u:r:ksu:s0` vs invalid contexts execute identical paths (eliminating `-1354 ns` `ksu_types` / `setprocattr` timing delta down to `-52 ns`).
    - Adds `ksu_find_perm_bit()` dynamic `policydb` class/permission lookup on Linux `< 4.17` to mask `system_server -> system_server:process execmem`, `zygote -> adb_data_file:*`, and `zygote -> system_lib_file:file execmod` (45/45 DirtySepolicy queries clean).
    - Ships `finasu_ksud_zygisk_android10.patch` (Android 10 cgroup v1 `detach_from_service_cgroup()` fix + removal of `allow system_server system_server process execmem`).
  - **Shell tmp Inode Order Fix (`fs/stat.c`)**: `rom_stealth_adjust_inode()` skips `/data/local/tmp` (`ino=24`) and SUSFS `sus_kstat` (`ino=100`).
  - **System Properties Parity (`mm/rom_stealth_prop.c`)**: Rewrites `persist.sys.usb.config`, `sys.usb.config`, `sys.usb.state` to `"mtp"` when `"none"`, empty, or containing `"adb"` for `uid >= 10000`.
  - **Widevine DRM Java/NDK Parity (`StealthProfileHook.java`)**: Removed hardcoded `securityLevel -> "L1"` override so Java `MediaDrm` matches NDK `AMediaDrm`.
  - **Selective PID 1 `zygisk*` `TracerPid` Mask (`fs/proc/array.c`)**: Masks `TracerPid` to `0` strictly on PID 1 when traced by `zygisk*` and read by `uid >= 10000`, keeping stock `TracerPid` for all app/child processes.
  - **Chromium 159 16KB-ELF Alignment Fix (`fs/proc/task_mmu.c`)**: Reclassifies `<= 16 kB` alignment tail pages on read-only executable (`r-xp`) `webview.apk` mappings on 4KB kernels while preserving total `Rss`/`Pss`.
  - **FinaSU Artifact & Package Hiding**: Added `me.yuki.fina`, `me.yuki.fina.pr`, `finasu`, and `folkzygisk` across `default_hidden_packages.json`, `RomStealth.java`, `StealthProfileHook.java`, `sys_cfg_sync`, `sys_cfg_ctl`, `libstealth_prop.c`, `rom_stealth_prop.c`, `fs/proc_namespace.c`, and `drivers/block/loop.c`.
- **Global & Per-App Uptime Change (`Kernel + Daemon + CLI + Settings MD3 UI + StealthProfiles UI`)**:
  - **Kernel (`mm/rom_stealth_prop.c`)**: `g_global_uptime_off` via `global_uptime:<seconds>` on `/proc/stealth_uid_map` as fallback in `stealth_lookup_uptime_off()`, coherently shifting `/proc/uptime`, `/proc/stat` `btime`, `sysinfo().uptime`, `clock_gettime(CLOCK_BOOTTIME)`, and `SystemClock.elapsedRealtime()` for `uid >= 10000` while giving per-profile `UPTIME_OFF` priority.
  - **Daemon & CLI (`sys_cfg_sync`, `sys_cfg_ctl`, `stealthctl.py`)**: Boot persistence (`off`, `random` 1–7d per boot, `custom`), live `persist.sys.rom_stealth.uptime_off` watcher, `sys_cfg_ctl set-uptime / set-global-uptime / get-global-uptime`, and `stealthctl.py uptime`.
  - **UI (`RomStealthUiController.java`, `AppProfileDetailActivity.java`)**: Added **Uptime Change** MD3 modal in `Settings -> ROM Stealth -> Rescue & Runtime` and **Uptime Offset (Per-App)** selector in `StealthProfiles`.

## v39.8 (2026-12-30) - Full Native Build, Clean Debloat, Balance/Garap Perf Modes, Gboard 17.2.3, WebView 159 & Offline Charging Fix
- **Native Performance Modes (`Balance Performance` & `Mode Garap`)**: Added `RomStealth.KEY_PERF_MODE` / `PROP_PERF_MODE` (`persist.sys.rom_stealth.perf_mode`, hidden from `uid >= 10000` by `mm/rom_stealth_prop.c`), native `init.sys_cfg.rc` property triggers for verified SDM660 CPU/GPU/schedtune/I/O/VM profiles, boot persistence via `sys_cfg_sync` (`set_prop(sys_cfg_sync, system_prop)`), and instant MD3 `ListPreference` selector in `Settings -> ROM Stealth`.
- **Clean Debloat (Nusantara 5.8 LTS EOL Watermark Preserved)**: Removed `adb_root`, `MatLog`, `Updater`, `OmniStyle`, `LiveWallpapers`, `LiveWallpapersPicker`, `StitchImage`, `PhotoTable`, `Music`, `Calendar`, `Camera2`, `FM2`, and AOSP `LatinIME` directly from source makefiles; set `def_development_settings=0` in `SettingsProvider`; fixed `vendor/nusantara/tools/changelog` to preserve curated `Changelog.txt`.
- **Latest Default Keyboard & WebView**: Preinstalled Google Gboard `17.2.3.895242737-preload-arm64-v8a` (`LatinIMEGooglePrebuilt`, Play Store updatable, auto-enabled on boot by `sys_cfg_sync`) and upgraded default System WebView to Chromium `159.0.8154.80` (API 29+, `arm64-v8a` + `armeabi-v7a`, `zipalign -c -p 4` verified).
- **Offline Charging Blank Screen Fix**: Enabled `charger_res_images` (AOSP fallback) + `product_charger_res_images` (Pixel 70-frame animated battery UI) via `USE_PIXEL_CHARGING := true` and `vendor/nusantara/config/charger.mk`, added `ro.charger.disable_init_blank=true` & `ro.charger.enable_suspend=true`, and cleaned `on charger` in `init.qcom.rc` / `init.target.rc`.
- **100% Sync-Safe Full Source Hosting**: All 26/26 modified repositories hosted directly under `rahmajulianto/*` (`nad-10`) in `local_manifests/lavender.xml` (zero private keys), plus `apply_webview_159.sh` helper for 1-command server migration. Full signed native OTA `Nusantara-EOL-lavender-30122026-UNOFFICIAL-v39.8.zip` built cleanly (876 MB, kernel `4.4.302-perf (builder@localhost)`).

## v39.7 (2026-12-30) — Linux 4.4.302 LTS Kernel Upgrade & Full Source Manifest Sync
- **Kernel Upgrade (`4.4.247` -> `4.4.302-perf`)**: Rebased SDM660 `lavender` kernel onto official LineageOS Linux `4.4.302` EOL (`android_kernel_xiaomi_sdm660` @ `a2472b7a`) with WireGuard, `CONFIG_ELLIPTICLABS`, BakaSU 42701, SUSFS v2.4.0, `posix-timers.c` `CLOCK_BOOTTIME` alignment, and all `v39.6` ROM Stealth hooks (`57/57` `audit_kernel` OK, verified full AOSP `boot.img` & `dtbo.img` build).
- **Native Packaging & Tree Hygiene**: Added `cc_prebuilt_binary` for `sys_fs_ctl` in `external/stealth_native/Android.bp` + `PRODUCT_PACKAGES`, replaced hardcoded `CLANG_PREBUILTS` path in `BoardConfig.mk`, aligned Android 10 fingerprint, excluded `vendor/nusantara/signing/` via `.gitignore`, and synced 13 direct `nad-10` GitHub repos + 12 lossless binary patches (`nusantara10-lavender/source_patches_v397`).

## v39.6 (2026-12-30)
- **Grab (`libpsec.so`) & Credolab (`libCredolabNative.so`) Kernel Hardening**:
  - Added deterministic per-UID 128-bit eMMC/SD CID isolation (`rom_stealth_get_mmc_cid`) in `drivers/mmc/core/{mmc,sd}.c`.
  - Sanitized suspicious loop backing files in `drivers/block/loop.c` (`loop_attr_backing_file_show`).
  - Added Credolab Frida port `27047` to `rom_stealth_is_hidden_tcp_port()` and expanded blocked paths (`SuperSU`, `.magisk`, `ksud`, `we-need-root`, `xposed.installer`, `BstSharedFolder`, `ratel_container`, `ratelConfig.properties`).
  - Added HideAppList-scoped hiding of `/sdcard/Download` ROM/GApps/Keybox/Detector/patch filenames in `rom_stealth_is_hidden_dirent()` without breaking File Manager or AlwaysStrong pickers.
- **Multi-Profile Cross-App & Persistence Leak Fixes**:
  - Isolated `AccountManager.getUserData()` / `setUserData()` per profile (`StealthProfileHook.namespaceAccountKey()`) for non-Google accounts (Tokopedia `com.zhiliaoapp.account` & ShopeePay `type` sync account) and expanded `filterAccounts()`.
  - Blocked cross-app sibling `ContentProvider` tracking/ID sharing (`InfoContentProvider`, `SecShareDataProvider`, `AccountInfoProvider`, `OneTapLoginTokenProvider`, `TTReferrerForLemon8Provider`, `PreinstallAttributionProvider`) in `ContentResolver.query()` / `call()`.
  - Excluded multi-profile enrolled apps from Google Auto Backup in `AppBackupUtils.appIsEligibleForBackup()` (closes Tokopedia `tpc_sp.xml` cloud restore leaks).
- **Complete Multi-Profile Swap & Deep Cleanup (`native/sys_cfg_ctl`)**:
  - Fixed `$BASE` -> `$STORE` typo in `cmd_auto_enroll_all()`.
  - Added `/sdcard/Android/media/<pkg>`, `/sdcard/Android/obb/<pkg>`, and per-app public residue (`GrabQRCode-*.png`, `/sdcard/saved`, `CreativeTool`, `TIKTOK`, `Documents/LinkAja`) swap in `cmd_switch()`, plus `bmgr wipe`.
  - Upgraded `clean_sdcard_scan_bait()` & `cmd_cleanup()` (telemetry/crash/anr/szlog/koom/public residue + recovery folders) and added `cmd_deep_clean()` for orphaned uninstalled package dirs and detector reports.

## v39.5 (2026-12-30)
- **Tokopedia `liboecsec_ov.so` Differential Errno-Oracle Fix (`fs/namei.c`)**: Blocked paths now return `-EACCES` instead of `-EEXIST` in `mknodat` and `-ENOENT` in `do_unlinkat`, eliminating `path` vs `path + "_bytedance"` differential detection.
- **Tokopedia `libbd-install.so` Cross-Profile Inode Isolation (`mm/rom_stealth_prop.c`, `fs/stat.c`, `fs/readdir.c`, `fs/proc/task_mmu.c`)**: Added deterministic per-UID bijective `rom_stealth_adjust_inode(sb, ino)` for enrolled multi-profile apps across `stat`/`fstat`, `getdents`/`getdents64`, and `/proc/self/maps` while keeping non-enrolled processes untouched.
- **Tokopedia PIPO Telemetry Hardening (`StealthProfileHook.java`, `WifiManager.java`, `PowerProfile.java`, `BatteryManager.java`)**: Added per-profile `DhcpInfo`, `PowerProfile.getAveragePower("battery.capacity")`, and proportional `BATTERY_PROPERTY_CHARGE_COUNTER` scaling.
- **Verified Live (`lavender`, kernel `#15`, SELinux `Enforcing`)**: Honeypot Detector v2.6.1 `Attest/TEE: PASS (0/100)` + `VFS/Kernel: PASS (0/100)`; Tokopedia, Shopee, ShopeePay, BRImo, Livin', GoPay all verified alive with 0 crashes; 20/20 `rom-stealth` unit tests passing.

## v39.4 (2026-12-30)
- **Honeypot Detector v2.6.1 Verified (`ea62716`, kernel `#14`)**: `Attest/TEE: PASS (0/100)` (`NATIVE_GREEN`, `SOTER HEALTHY`) and `VFS/Kernel: PASS (0/100)` (`[C5]`, `[B6]` x2, `[B14]` all CLEAN after moving `rom_stealth` + `susfs_is_priority_uid_filtered` checks after `if (!user) goto out_unlock;` in `kernel/sys.c`). Only `[B3]`/`[B2]` remain as confirmed Android 10 (API 29) Bionic struct-layout false positives in the detector.
- **Duck Detector Verified (`ea62716`, kernel `#14`)**: `0 Danger` (`Mount` clean with no `shared:24` peer-group gap; `FindSulist` procfs child atime `0/25`).
- **Stealth GPS Launcher Icon Fix**: Fixed `sys_cfg_sync` `set_sus_path_uid_filter` to pass only `uid >= 10000` packages (`com.android.stealthprofiles,com.nusantara.stealthlocation,com.android.systemui,com.android.launcher3`), avoiding `-EINVAL` from UID 1000 `com.android.settings`, plus one-time `app_icons.db*` refresh (preserving `launcher.db`) and safe hot-install `set_priority_uid_filter` scoping.
- **Automatic App Protection (`RomStealth.KEY_AUTO_PROTECT_USER_APPS`, default ON)**:
  - Unified zero-touch auto-protection across `PackageManagerService`, `ActivityManagerService`, `AccessibilityManagerService`, and `SettingsProvider`: all existing and newly installed third-party user apps are automatically protected across Hide Developer Options & ADB, Hide Mock Location, Hide App List, and Hide Accessibility Services without manual per-app input (instant update via `ACTION_PACKAGE_ADDED`, reversible with one toggle or per-app exclusions in `rom_stealth_auto_protect_excluded`).
  - Added optional **Auto-Isolate New App Profiles** (`rom_stealth_auto_profile` + `sys_cfg_ctl auto-enroll-all`) in `sys_cfg_sync` and Christmas MD3 **Auto-Protect Apps** card in `Settings -> ROM Stealth` (`RomStealthUiController.java`).
- **Honeypot Detector v2.6.0/v2.6.1 Hardening (VFS/Kernel `T1: 3 -> 0`)**:
  - `[B6] user_prio_consistency` & `live_anchor_prio`: restricted `sys_cfg_sync` `set_priority_uid_filter` strictly to installed stealth/root/modding manager UIDs instead of blanket `uid >= 10000` (preserves `MediaProvider` and `Launcher3` anchor visibility).
  - `[C5] vfs_mount_topology`: extended `rom_stealth_hide_mount()` in `fs/proc_namespace.c` with `fastrpc_shell_3` and wired it into `susfs_show_vfsmnt`, `susfs_show_mountinfo`, and `susfs_show_vfsstat` so `/vendor/dsp/cdsp/fastrpc_shell_3` tmpfs bind-mount is hidden consistently across `/proc/self/mounts` and `/proc/self/mountinfo`.
- **Shopee (`com.shopee.id`) & ShopeePay (`com.shopeepay.id`) Fingerprint Closure**:
  - **Native NDK Widevine (`frameworks/av/media/ndk/NdkMediaDrm.cpp`)**: hooked `AMediaDrm_getPropertyByteArray("deviceUniqueId")` via `prctl(0x53544C54UL)` + SHA-256(`"rom_stealth_wv|" + seed`) for bit-exact 32-byte parity with Java `MediaDrm` (covers `libshpssdk.so`, `libshpssdk_bank.so`, and `isolatedProcess`).
  - **Boot Count Isolation (`StealthProfileHook.java`, `SettingsProvider.java`)**: isolated `boot_count` & `Phenotype_boot_count` deterministically per profile and marked both uncacheable in `SettingsProvider`.
  - **Kernel Lockstate & Probe Paths (`mm/rom_stealth_prop.c`, `RomStealth.java`)**: normalized `ro.boot.veritymode=enforcing`, `ro.secureboot.lockstate=locked`, `ro.boot.verifiedbootstate=green`, `ro.boot.vbmeta.device_state=locked`, `ro.boot.flash.locked=1`, hidden `ro.boot.realme.*` on non-Realme profiles, blocked `/sdcard/{Fox,TWRP,OrangeFox,XBackup,data/com.termux,Download/magisk*}`, `/data/misc/edxp`, `/data/system/{taichi,thanos}`, `/cache/recovery/xposed.zip`, `/system/xposed.prop`, `/system/framework/{XposedBridge,edxp}.jar`, `/data/local/tmp/{lp_utils,minicap.so}`, `/sys/fs/selinux/ss/sidtab_hash_stats`, and expanded `DEFAULT_HIDDEN_PACKAGES`.

## v39.3-svc0 (2026-12-30)
- **Kernel Raw `SVC #0` Hardening (`mm/rom_stealth_prop.c`, `fs/xattr.c`, `fs/notify/inotify/inotify_user.c`, `net/unix/af_unix.c`, `net/ipv4/tcp_ipv4.c`, `net/ipv6/tcp_ipv6.c`, `kernel/sys.c`, `fs/proc/base.c`)**:
  - `fs/xattr.c`: blocked raw `getxattr`/`lgetxattr`/`listxattr`/`llistxattr` (`-ENOENT`) on ROM Stealth and SUSFS v2.4.0 hidden paths/inodes for app UIDs `>= 10000`, and sanitized `security.selinux` labels leaking `sys_cfg_sync`/`stealth`/`ksu`/`magisk`/`bakasu`/`susfs`/`adb_data` to `u:object_r:system_file:s0` (defeating `libc23e.so` & `libd227.so`).
  - `fs/notify/inotify/inotify_user.c`: blocked `inotify_add_watch` (`-ENOENT`) on ROM Stealth and SUSFS hidden paths/inodes before watch registration (defeating `libfinitemachines.so` `sub_5b770c` and `libfacedevice.so` `sub_a2e0c`).
  - `net/unix/af_unix.c` & `net/ipv4/tcp_ipv4.c` & `net/ipv6/tcp_ipv6.c`: filtered `adbd`/`magisk`/`kernelsu`/`bakasu`/`susfs`/`frida`/`linjector`/`xposed`/`lsposed`/`zygisk`/`shamiko`/`sys_cfg`/`stealth` entries from `/proc/net/unix` and ports `5555`/`5037`/`27042`/`27043` from `/proc/net/tcp` and `/proc/net/tcp6` (defeating `libfacedevice.so` & `libAPSE_LEGACY_8.0.0.so`).
  - `kernel/sys.c` (`do_sysinfo`): aligned raw `SVC #0 sysinfo(2)` `uptime` and `totalram`/`freeram` with per-UID spoofed `/proc/uptime` and `/proc/meminfo` (defeating `libfacedevice.so`).
  - `fs/proc/base.c` (`proc_pid_attr_read`): sanitized `/proc/%d/attr/prev` and `current` against `ksu`/`magisk`/`bakasu`/`sys_cfg_sync` domain leaks.
  - `mm/rom_stealth_prop.c`: expanded `/dev/__properties__/*` trie patching to scrub `persist.sys.boot.reason.history` / `sys.boot.reason*` (`reboot,adb` -> `reboot,userrequested`), hide `ro.nusantara.*`/`persist.nad.*`/`persist.sys.rom_stealth.*`/`persist.sys.always_strong.*`/`ro.twrp.*`/`ro.orangefox.*`/`init.svc.sys_cfg_*`, map `ro.serialno`/`ro.boot.serialno` fallback to per-UID `soc_serial`, expand blocked paths (`/sdcard/Fox`, `/sdcard/TWRP`, `/sdcard/OrangeFox`, `/system/bin/sys_cfg_*`, `/system/bin/sys_fs_ctl`, `/data/local/tmp/{frida,magisk,ksu,su}`), and expand `/proc/self/maps` filter.
- **Settings UI Stability & Smooth Transitions (`SettingsUiPolish.java`, `NadClearSystemOverlay`)**:
  - Fixed `SettingsHomepageActivity` `NullPointerException` (`LayoutTransition.enableTransitionType`) by preserving `main_content` `LayoutTransition`.
  - Fixed page transition flicker & choppy redraws by replacing `windowShowWallpaper=true` and translucent `#80000000` `windowBackground` in `NadClearSystemOverlay` (`Theme.DeviceDefault.Settings` & `Theme.Material.NoActionBar`) with opaque `#ff130b0c` surfaces and clearing `FLAG_SHOW_WALLPAPER` in `SettingsUiPolish`.

## v39.2 (2026-12-30)
- Kernel: upgraded to latest BakaSU (42701) + SUSFS v2.4.0 (`NonGKI_Kernel_Build_2nd`) merged cleanly with `mm/rom_stealth_prop.c`.
- Native BRENE + SUSFS v2.4.0 hardening integrated into `sys_cfg_sync` + `sys_fs_ctl` (`enable_avc_log_spoofing`, `hide_sus_mnts_for_non_su_procs`, `set_sus_path_uid_filter`, `add_sus_path_loop`, `add_sus_kstat_statically`, and dynamic `set_priority_uid_filter` via `pm list packages -U` for newly installed apps without reboot).
- `SettingsProvider.java`: hardened `getAllGlobalSettings` and `getAllSecureSettings` to filter `always_strong_*`, `rom_stealth_*`, dev, mock, and a11y keys from non-privileged callers.
- Christmas MD3 ROM Stealth UI (`RomStealthUiController.java` + `Settings_patched_native.apk`): preserved all v38 Christmas & About Phone assets bit-for-bit and added **Stay Awake on USB** toggle (`Settings.Global.STAY_ON_WHILE_PLUGGED_IN` = 7/0) under Rescue & Runtime without needing Developer Options.
- Performance: removed all temporary diagnostic hooks (`zprobe`, `ZimpeTrace`, `ZSetTrace`, `ZPropTrace`).
- Added `docs/PORTING_GUIDE_V392.md` detailing full porting workflow to other devices/ROMs.

# Changelog

Semua perubahan utama pada **ROM Stealth** dicatat di sini berdasarkan commit nyata dan hasil verifikasi build/device.

## [v39.3] - 2026-12-29 (ShopeePay `error: 90309999` Fix + Zero-Real-Location-Leak Full Isolation)

### Fixed
- **Penutupan Total Kebocoran Lokasi Asli di GMS `FusedLocationProvider`, `LocationManagerService`, Raw GNSS/NMEA, Wi-Fi Scan & Cell Tower (`StealthProfileHook.java`, `Location.java`, `LocationManagerService.java`, `GnssLocationProvider.java`, `TelephonyRegistry.java`, `TelephonyManager.java`, `WifiManager.java`, `WifiScanner.java`)**:
  - Memperbaiki bug di `LocationManagerService.handleLocationChangedLocked()` yang ikut menjatuhkan update dari `mPassiveProvider` saat `mStealthMockActive == true` (`!provider.isMock() && !provider.isPassiveLocked()`), sehingga `com.google.android.gms` (`GoogleLocationManagerService`) sekarang menerima seluruh fix mock `StealthLocation` secara real-time.
  - Memperbaiki `Location.isFromMockProvider()` dan `prepareDeliveredLocation()` agar flag `HAS_MOCK_PROVIDER_MASK` diekspos **hanya** ke `system_server` dan proses GMS FLP (`com.google.android.gms` non-`unstable`) supaya `FusedLocationProvider` otomatis masuk mode Mock Override (menggantikan baik `fine` maupun `coarse` FusedLocation dengan koordinat `StealthLocation`), sementara seluruh aplikasi user (terdaftar maupun tidak terdaftar) menerima `isFromMockProvider() == false`, bit `HAS_MOCK_PROVIDER_MASK` terhapus di `Location.CREATOR.createFromParcel()`, dan extras mock disanitasi penuh.
  - Memperbaiki `LocationProvider.onUseableChangedLocked()` agar `MockLocationProvider` untuk `gps`/`network` menjaga `Settings.Secure.LOCATION_PROVIDERS_ALLOWED` tetap `gps,network` dan menyiarkan `PROVIDERS_CHANGED_ACTION` sehingga GMS mempertahankan `enabled providers={passive, gps, fused, network}`.
  - Mengisi `Location.EXTRA_NO_GPS_LOCATION` dengan koordinat mock bersih serta menghapus cache lokasi lama saat mock aktif agar klien `ACCESS_COARSE_LOCATION` dan `updateLastLocationLocked()` tidak pernah mewarisi koordinat asli sebelumnya.
  - Menambahkan sinkronisasi status `rom_stealth_loc_active` + `LocationManagerService.isStealthMockActiveInternal()` untuk memblokir seluruh sumber triangulasi lokasi asli selama `StealthLocation` aktif:
    - Raw GNSS (`GnssLocationProvider`: `handleReportLocation`, `handleReportSvStatus`, `reportNmea`, `reportMeasurementData`, `reportNavigationMessage`, `reportLocationBatch` + `LocationManagerService.onReportLocation(List)`).
    - Wi-Fi geolocation (`WifiManager.getScanResults()` dan `WifiScanner` `getSingleScanResults`/`CMD_SCAN_RESULT`/`CMD_FULL_SCAN_RESULT`/`CMD_PNO_NETWORK_FOUND`) untuk seluruh user apps, GMS NLP, dan Qualcomm IZat (`com.qualcomm.location`), sembari mengecualikan `system_server` (`ScanRequestProxy`), `com.android.settings`, `com.android.systemui`, dan `com.android.phone` agar UI scan Wi-Fi di Settings dan auto-connect tetap berjalan normal.
    - Cell tower geolocation (`TelephonyManager`: `getAllCellInfo`, `getCellLocation`, `getNeighboringCellInfo`, kedua overload `requestCellInfoUpdate`; serta `TelephonyRegistry`: `onCellInfoChanged` & `onCellLocationChanged`).
  - `userspace/framework/patch_framework.py` & `userspace/services/patch_services.py`: menambahkan seluruh anchor otomatis + audit marker untuk `Location.java`, `TelephonyManager.java` (`getAllCellInfo`, `getCellLocation`, `getNeighboringCellInfo`, kedua overload `requestCellInfoUpdate`), `WifiManager.java`, `WifiScanner.java`, `GnssLocationProvider.java`, `TelephonyRegistry.java`, dan `LocationManagerService.java`, diverifikasi dengan 20/20 unit test (`tests/test_rom_stealth.py`).
  - Dokumentasi porting end-to-end ke ROM & HP lain: menambahkan [`docs/PORTING_OTHER_ROM.md`](docs/PORTING_OTHER_ROM.md) dan referensi [`userspace/patches/reference-aosp10/bionic_v39_3_clean.patch`](userspace/patches/reference-aosp10/bionic_v39_3_clean.patch), serta memperbarui `docs/KERNEL_GUIDE.md`, `docs/COMPATIBILITY.md`, dan `docs/DETECTOR_MATRIX.md` agar seluruh catatan `TracerPid`, clean Bionic `v39.3`, Zero-Real-Location-Leak, dan integrasi `NonGKI_Kernel_Build_2nd` (BakaSU + SUSFS `v2.4.0` / `v1.5.5`) 100% akurat.
  - Terverifikasi live di `lavender` (`ea62716`): GMS `GoogleLocationManagerService` `last location (fine)` & `last location (coarse)` serta seluruh provider `LocationManager` (`gps`/`network`/`fused`/`passive`) 100% mengikuti koordinat `StealthLocation`, `isFromMockProvider() == false`, Wi-Fi/Cell/NMEA scan = `0` untuk aplikasi, UI Settings Wi-Fi tetap menampilkan AP sekitar, Duck Detector `0 Danger / 0 Warning / 22 Ready / Clear` (`Location Risk: No local contract mismatch observed`), dan ShopeePay/GoPay/BRImo/Livin'/Play Store berjalan dengan `0` crash.
- **Eliminasi `System.loadLibrary("android_prop_compat")` & Inline Hook `.text` `libc.so` (`StealthProfileHook.java`, `SystemProperties.java`, `android_os_SystemProperties.cpp`, `bionic/libc/bionic/system_property_api.cpp`)**:
  - Root cause terverifikasi melalui uji A/B live pada ShopeePay (`com.shopeepay.id`): pemuatan `libandroid_prop_compat.so` saat `DEEP_NATIVE=1` (dan pada `isolatedProcess`) melakukan inline patching ARM64 `LDR X16; BR X16` pada 10 fungsi `.text` `libc.so` sekaligus menimbulkan ketidaksinkronan antara `linker64` `solist` dan `/proc/self/maps` yang menyembunyikan `android_prop_compat`, sehingga trigger login `LoginWithPhoneActivity` diblokir server (`error: 90309999`, `action_type: 2`).
  - Memindahkan pembacaan config kernel `prctl(0x53544C54UL)` untuk `isolatedProcess` ke `SystemProperties.readStealthKernelConf()` di `libandroid_runtime.so` (sudah dimuat oleh Zygote di semua proses tanpa SO tambahan).
  - Mengarahkan `DEEP_NATIVE` spoofed property sync ke `__bionic_set_process_prop_overrides()` (`kAsMaxProps=256`, `key[96]`, semantik upsert agar tidak terhapus oleh RKP Manufacturer, panjang return aman terhadap `PROP_VALUE_MAX`, dan wrapper `__system_property_foreach`) via `SystemProperties.setProcessNativeProps()` berpasangan dengan kernel `/dev/__properties__/*` trie patching, tanpa memodifikasi `.text` `libc.so` sama sekali.
  - Menutup 5 kebocoran properti identitas perangkat ori pada profil spoofed maupun `default` isolated:
    - `ro.board.platform`: sekarang ikut di-spoof penuh (`sm6150`, dll.) untuk seluruh panggilan native aplikasi dan child `getprop` (via fallback `prctl(0x53544C53UL)` + `__system_property_foreach`), sementara `AsIsGraphicsHalCaller()` di `bionic/libc/bionic/system_property_api.cpp` (memakai `prctl(PR_GET_NAME)` + weak `__loader_dladdr`) otomatis menjaga `RenderThread`, `hwui`, `/vendor/*`, `libhardware`, `libcutils`, `gralloc`, dan `adreno` tetap melihat platform asli (`sdm660`) tanpa crash `EGL_NOT_INITIALIZED`.
    - `ro.ril.miui.imei0` & `ro.ril.miui.imei1`: di-override dengan IMEI per-profil yang identik bit-for-bit antara Java, Bionic, dan kernel `.stealth_sprop` (`build_luhn_imei_ctl()` di `native/sys_cfg_ctl` menyamakan FNV-1a 32-bit + Luhn dengan `StealthProfileHook.buildLuhnImei()`), sekaligus menutup kebocoran child `getprop` pada profil `default` (`PRESET=stock`) dengan menghasilkan `.stealth_sprop` lengkap untuk mode `stock` dan meneruskan `SPROP_PATH` ke `/proc/stealth_uid_map`.
    - `ro.boot.cpuid`: di-override ke `0x<SOC_SERIAL>` per-profil (menutup kebocoran CPUID hardware asli di `exported2_default_prop`).
    - `ro.odm.build.version.incremental`, `ro.odm.build.id`, `ro.odm.build.version.release`, `ro.bootimage.build.*`: dibersihkan dari string `eng.androi.*` di profil spoofed maupun `default`.
    - `ro.boot.bootreason`: disanitasi ke `cold` (menutup kebocoran `reboot,adb`).
  - Terverifikasi live di `lavender` (`ea62716`): ShopeePay lolos login tanpa `error: 90309999` dan tanpa crash `RenderThread` di profil `default` maupun `TEST12` (`Mi MIX 3 5G`) dengan `Deep Native Property Sync = ON`, Duck Detector `0/0` (`22 Ready`, `Clear`), Play Integrity `STRONG`, serta BRImo & Livin' lancar.

## [v39.2] - 2026-12-29 (Duck Detector 0/0, Promon/DexGuard Banking Fix, Zero-Hole prop_area Trie & Clean Maps)

### Fixed
- **Promon SHIELD / DexGuard Self-Ptrace Compatibility (`fs/proc/array.c`, `kernel_patcher.py`)**: Menghapus spoof paksa `TracerPid: 0` untuk `uid >= 10000` yang mematahkan self-ptrace canary (`PTRACE_ATTACH` + baca `/proc/self/status`) dan memicu `ArithmeticException: divide by zero` pada BRImo (`id.co.bri.brimo`) dan Livin' by Mandiri (`id.bmri.livin`).
- **Zero-Hole `prop_area` Trie Rebuild (`kernel/common/mm/rom_stealth_prop.c`)**: Mengganti penghapusan node trie berlubang (`bt->prop = 0`) dengan rekonstruksi kontigu `rs_rebuild_prop_area_trie()` + spoof universal properti `ro.crypto.state=encrypted`, `sys.oem_unlock_allowed=0`, `ro.oem_unlock_supported=0`, USB/ADB untuk `appid >= 10000`, serta `/proc/stealth_uid_map` mode `0660` (`0:1000`).
- **Clean `/proc/self/maps` untuk Shmem Prop Shadow (`fs/proc/task_mmu.c`, `rom_stealth_prop.c`)**: Menampilkan mapping shmem properti ter-wrap sebagai `/dev/__properties__/u:object_r:*` dengan `s_dev` asli (`g_rs_props_dev`) sehingga tidak bocor teks `(deleted)` ke `getMemoryModules` / detector.
- **Default OEM Marker Xiaomi & `do_sys_open()` Fallback (`rom_stealth_prop.c`, `fs/open.c`)**: UID tanpa StealthProfile dan proses `isolatedProcess` (`u0ai*`) kini otomatis memakai marker OEM host (`xiaomi`) dan mendukung `open()` read-only dengan minimal valid ZIP EOCD untuk `.jar`.
- **Mount Filter Peer-Group Safe (`fs/proc_namespace.c`, `kernel_patcher.py`)**: Tidak lagi menyembunyikan mount `usb-ffs` / `/adb` agar tidak menimbulkan `NativeTest peer group gap` (`shared:24`) di Duck Detector.
- **Bionic In-Place `MAP_FIXED` Prop Area Remap (`userspace/patches/reference-aosp10/bionic_system_properties.patch`)**: Menjaga `libc.so` bersih dari string hook global sekaligus mencegah `SIGSEGV` pada `CachedProperty` (`tzset_unlocked`) saat remap post-fork.
- **Custom ROM Package Hiding (`RomStealth.java`, `patch_services.py`)**: Menambahkan `ALWAYS_HIDDEN_ROM_PACKAGES` (`org.omnirom.omnistyle`, `com.resukisu.resukisu`, `org.bakasu.bakasu`, `org.lineageos.settings.doze`, tema `nadclear`) agar tersembunyi dari seluruh aplikasi pihak ketiga.

## [v39.1] - 2026-12-28 (7-App RE Audit: Full isolatedProcess Identity, /proc/net/tcp, VPN & OEM/Settings Hardening)

### Added
- **Propagasi Profil Penuh untuk `isolatedProcess` (`UID 90000..99999`) Tanpa Relaksasi SELinux**:
  - `ProcessList.java` (`userspace/services/patch_services.py`): mencatat pemetaan `iso:<iso_uid>:<owner_uid>` ke `/proc/stealth_uid_map` saat proses isolated dimulai dan `iso_del:<iso_uid>` saat berakhir.
  - `kernel/common/mm/rom_stealth_prop.c`, `rom_stealth.h`, `kernel_patcher.py`: menambahkan resolver `rs_resolve_uid_locked()` pada seluruh lookup UID + flag kernel, serta `prctl(0x53544C53U)` (`.stealth_sprop` bytes) dan `prctl(0x53544C54U)` (`.stealth_profile.conf` bytes) via `rs_read_sprop_file()`.
  - `userspace/bionic/patch_bionic.py`, `native/libstealth_prop.c`, `StealthProfileHook.java`: fallback ke `prctl(0x53544C53U/54U)` ketika `isolated_app` tidak bisa membuka `/data/data/<pkg>/`, sehingga SDK anti-fraud di proses isolated (`DANA :d`, `Gojek SelinuxCarrierService`, `GoPay b.onTransact`, `ShopeePay :wvvvuvww`, `Grab :guardian`) menerima identitas spoofed yang 100% identik dengan proses utama.
- **Filter `/proc/net/tcp` (`kernel/hooks/kernel_patcher.py` -> `net/ipv4/tcp_ipv4.c`)**: menyembunyikan soket lokal port Frida (`27042`, `27043`) dan ADB (`5555`) di `tcp4_seq_show` bagi aplikasi `HIDE_DEV`.
- **Penyembunyian Transport VPN (`NetworkCapabilities.java` + `StealthProfileHook.shouldHideVpn()`)**: `hasTransport(TRANSPORT_VPN)` mengembalikan `false` untuk profil terdaftar.

### Fixed
- **Gap Properti & Settings dari Audit 7 Target App (`DANA`, `Gojek`, `GoPay`, `ShopeePay`, `Grab`, `Tokopedia`, `TikTok`)**:
  - `StealthProfileHook.java`, `libstealth_prop.c`, `rom_stealth_prop.c`, `patch_bionic.py`: menambahkan `ro.product.marketname`, `ro.mi.os.*`, `ro.build.version.oneui|oplusrom|opporom|emui|magic`, `ro.gn.*`, `ro.smartisan.*`, `ro.lenovo.*`, `ro.letv.*`, `ro.yunos.*`, `ro.aliyun.*`, serta `ro.allow.mock.location=0`, `ro.boot.selinux=enforcing`, `ro.build.selinux=1`, `ro.boot.flash.locked=1`, `ro.boot.verifiedbootstate=green`, `ro.boot.vbmeta.device_state=locked`, `ro.kernel.qemu=0`.
  - `StealthProfileHook.filterSettingForCallingUid()`: menyaring `install_non_market_apps=0`, `device_provisioned=1`, `enabled_accessibility_services=""`, `accessibility_enabled=0`, dan sanitasi `default_input_method` non-sistem saat `STRICT_APPLIST` aktif.

## [v39.0] - 2026-12-27 (Wave 2 Java & Privacy Hardening + Per-Brand OEM Virtualization)

### Added
- **Virtualisasi File Marker OEM & Cross-OEM Hiding Per-Profil (Kernel VFS + Java, Tanpa Celah Privasi)**:
  - `kernel/common/include/linux/rom_stealth.h`, `kernel/common/mm/rom_stealth_prop.c`, `kernel/hooks/kernel_patcher.py`, & `native/sys_cfg_ctl`: Kolom ke-9 (`brand`) pada `/proc/stealth_uid_map` per-UID; memblokir (`-ENOENT`) file marker OEM brand lain dan memvirtualisasikan secara konsisten (`faccessat`/`do_faccessat`, `vfs_fstatat`/`vfs_statx`, dan `do_sys_open` via `rom_stealth_open_oem_marker_file` `0444` root-owned) 16 file marker OEM (Samsung, OPPO/Realme/OnePlus, Xiaomi/MIUI, vivo, Motorola, Huawei) tanpa menaruh file global di `/system`.
- **Aktivasi Nyata `CLIP_GUARD` (`ClipboardManager.java`, `StealthProfileHook.java`)**: Meng-hook `setPrimaryClip`, `clearPrimaryClip`, `getPrimaryClip`, `getPrimaryClipDescription`, dan `hasPrimaryClip` sehingga clipboard hanya bisa dipakai di dalam proses profil yang sama dan memblokir pembacaan clipboard lintas profil/aplikasi.
- **Filter `DisplayManagerGlobal`, `AudioManager`, `UsbManager`, `ActivityManager`, `InputMethodManager`, `WifiManager`, & `InstallSourceInfo` (`patch_framework.py`, `patch_services.py`, `StealthProfileHook.java`)**:
  - `DisplayManager.getDisplays()`, `DisplayManager.getDisplay(int)`, dan `DisplayManagerGlobal.handleDisplayEvent()` menahan event `DisplayListener` untuk `TYPE_VIRTUAL`/`TYPE_OVERLAY`/`TYPE_WIFI` (`scrcpy`), menutup cabang fallback `p7 == null` pada `SHPSSDK`.
  - `AudioManager.getDevices()` memfilter `AudioDeviceInfo.TYPE_REMOTE_SUBMIX`, plus penyembunyian `volume_music_remote_submix*` di `Settings.java` dan `SettingsProvider.java`.
  - `UsbManager.getDeviceList()` & `getAccessoryList()` disembunyikan bagi profil terdaftar.
  - `ActivityManager.getRunningTasks()` & `getRunningAppProcesses()`, serta `InputMethodManager.getInputMethodList()` & `getEnabledInputMethodList()` disaring berdasarkan `STRICT_APPLIST`.
  - `WifiManager.getConfiguredNetworks()` diisolasi dan `shouldIsolateScans()` kini aktif di mode **`Stock`** maupun `Spoofed`.
  - `ApplicationPackageManager.getInstallSourceInfo()` (Android 11–14+) diselaraskan dengan `INSTALLER_PKG`.
- **Proteksi Proses `isolatedProcess="true"` / `AppZygote` (`StealthProfileHook.java`)**: Proses isolated (`Process.isIsolated()`, seperti `:wvvvuvww` pada ShopeePay) otomatis masuk mode defensif aman tanpa SELinux denial.
- **Hook Lengkap `SystemProperties.getInt()`, `getLong()`, dan `getBoolean()` (`patch_framework.py`, `StealthProfileHook.java`)**: Menutup celah divergensi pembacaan properti tipe primitif di Java.
- **Sanitasi Sticky `ACTION_BATTERY_CHANGED` (`patch_services.py`)**: Menyelaraskan `BatteryManager.EXTRA_PLUGGED` (`USB (2) -> AC (1)`) pada sticky broadcast `ActivityManagerService` bagi `hide_dev_apps` (AOSP 10–13 dan AOSP 14+ `StickyBroadcast`) agar tidak kontradiksi dengan `USB_STATE` (`connected=false`).
- **Konsistensi Kernel `CLOCK_BOOTTIME` / `CLOCK_BOOTTIME_ALARM` Tanpa Double-Shift (`kernel/time/posix-timers.c`, `rom_stealth_prop.c`, `android_os_SystemClock.cpp`, `libstealth_prop.c`)**: Meng-hook syscall `clock_gettime` (dan `clock_gettime32` di Linux 5.4–6.12+) langsung di kernel untuk `uid >= 10000` sehingga raw `svc #0` (seperti ByteDance `libmetasec_ov.so`), mode `Stock`, libc `clock_gettime`, Java `SystemClock.elapsedRealtime*()`, dan `/proc/uptime` 100% seragam. Handshake flag via `prctl(0x53544C52U, &off, &kflags)` (`__weak int rom_stealth_boottime_hook_present`) menjamin nol double-shift di userspace.

### Fixed
- **Cegah Timpa `.stealth_sprop` & Konsistensi Baseband / `SECURITY_PATCH` (`StealthProfileHook.java`, `sys_cfg_ctl`)**:
  - `writeFallbackSpoofBuildProp()` tidak lagi menimpa `.stealth_sprop` yang sudah dipre-generasi `sys_cfg_ctl` (menjaga seluruh properti `ro.boot.*` & `ro.crypto.state` tetap utuh).
  - Menyatukan tabel `Build.getRadioVersion()` dan `gsm.version.baseband` (termasuk `sm6150` dan `taro`) antara Java dan `sys_cfg_ctl`.
  - Menyelaraskan `Build.VERSION.SECURITY_PATCH` dan `ro.build.version.security_patch` dengan versi Android preset.
- **Isolasi Penuh Mode `Stock` (`StealthProfileHook.java`)**: Mode `Stock` kini ikut mengisolasi `Serial`, `IMEI`, `ICCID`, `IMSI`, `MediaDrm.securityLevel`, `WifiManager` scans/configured networks, dan `CellInfo` per profil.
- **Self-Heal `INSTALLER_PKG` & Pemisahan SoC Android 9/10 (`native/sys_cfg_ctl`)**: `publish_profile()` menyelaraskan otomatis `INSTALLER_PKG` profil lama non-Huawei/Honor dan memisahkan preset Qualcomm Android 9/10 ke `sm6150`.

## [v38.0] - 2026-12-27 (Anti-Fraud Mount/Display/Location Hardening & Keystore Residue Fix)

### Added
- **Kernel Mount Filter (`fs/proc_namespace.c` via `kernel_patcher.py`)**: Menambahkan `rom_stealth_hide_mount()` pada `show_vfsmnt()` dan `show_mountinfo()` yang mengembalikan `SEQ_SKIP` untuk proses `uid >= 10000` terhadap mount `usb-ffs`, `/adb`, `adb`, `magisk`, dan `kernelsu`, sehingga `/proc/self/mounts` dan `/proc/self/mountinfo` bersih dari jejak ADB/root di sisi aplikasi.
- **Virtual Display Filter (`DisplayManager.java` via `patch_framework.py`)**: Menyembunyikan display non-default bertipe `TYPE_VIRTUAL`, `TYPE_OVERLAY`, dan `TYPE_WIFI` (`scrcpy`/screen share) dari `getDisplays()` bagi aplikasi terdaftar (`StealthProfileHook.isEnrolled()`).
- **Android Version Match/Mismatch Badge (`DevicePickerActivity.java`)**: Mem-parsing versi Android dari fingerprint `stealth_devices.db` dan menampilkan indikator `Android <ver> (Match)` vs `(Mismatch)` serta badge `A10` agar pengguna tidak memilih preset versi OS yang bentrok dengan SDK host.

### Fixed
- **Residu Keystore 1.0 Tersembunyi Antar Profil (`native/sys_cfg_ctl`)**: Memperbaiki `swap_keystore_for_uid()` agar ikut memindahkan, mengembalikan, `chown 1017:1017`, `chmod 600`, dan `restorecon` file dotfile karakteristik keymaster `.${UID_NUM}_*` (`.<uid>_chr_*`) di `/data/misc/keystore/user_0/` bersama `${UID_NUM}_*`, menutup kebocoran metadata kunci lintas profil pada Android 10–11.
- **Auto-Enable Mock Stealth & Installer Alignment (`native/sys_cfg_ctl`)**: Menyetel otomatis `rom_stealth_hide_mock_global=1` saat unset/null di `apply_runtime_flags()` dan menyelaraskan `INSTALLER_PKG` secara otomatis antara `com.android.vending` dan `com.huawei.appmarket` saat berganti brand preset.
- **Android 10 `LocationManagerService` Path Fallback (`userspace/services/patch_services.py`)**: Menambahkan fallback otomatis ke `services/core/java/com/android/server/LocationManagerService.java` (lokasi file pada AOSP 10) selain `.../location/LocationManagerService.java` (AOSP 11).

### Verified Live (`ea62716`, `lavender`, Android 10 `SELinux Enforcing`)
- `/proc/self/mounts` & `/proc/self/mountinfo` sebagai `UID 10206`: `0` match (`CLEAN_MOUNTS_FOR_GRAB`), sedangkan `UID 0` tetap melihat `2` mount normal.
- `dumpsys location`: provider `gps`, `fused`, dan `network` terpisah dengan akurasi vertikal/kecepatan/arah realistis (`vAcc`/`sAcc`/`bAcc`) dan tanpa flag `mock`; `rom_stealth_hide_mock_global=1`.
- `SELinux=Enforcing`, `0` AVC denial `sys_cfg_sync`, dan `libTEESimulator.so` tetap aktif terinjeksi di `keystore`.

## [v36.0 - v37.0] - 2026-12-27 (Rootless SELinux `sys_cfg_sync` & Profile Switch Stability)

### Fixed
- **SELinux Policy `sys_cfg_sync.te`**: Melengkapi aturan `system_data_file:{dir,file,lnk_file}`, `stealth_data_file:{dir,file,lnk_file}`, `file_contexts_file:file`, `apk_data_file:dir`, `system_app_data_file:dir`, dan `rootfs:dir` sehingga daemon rootless berjalan dengan **0 AVC denial** dalam mode `Enforcing`.
- **Anti-Overflow 32-bit `mksh` & Stabilitas `sys_cfg_ctl` / `sys_cfg_sync`**: Memindahkan `TMPDIR` ke `/data/misc/stealth_profiles/.tmp`, mengganti heredoc `cat << EOF` ke `printf`, memperbaiki `chcon -hR` pada symlink `lib`, mencegah overflow integer 32-bit pada `INSTALL_TIME`/`UPDATE_TIME` (`${INS_SEC}000`), dan mempercepat eksekusi `sys_cfg_ctl` sekitar 4x.
- **UI `StealthProfiles` (`ProfileBridge.java`, `AppProfileDetailActivity.java`)**: Menaikkan timeout daemon `ProfileBridge` dari `8s` ke `30s` dan menambahkan fallback pembacaan UID agar tampilan detail aplikasi tidak menunjukkan `UID 0` atau timeout saat switch profil besar.

## [v33.0] - 2026-12-27 (Wave 1 Deep Per-Profile Isolation)

### Added
- **Konsistensi Jam Boot (`CLOCK_BOOTTIME` / `SystemClock.elapsedRealtime*` / `AlarmManager` / `Location`)**:
  - `kernel/common/mm/rom_stealth_prop.c` & `kernel/sys.c`: Menambahkan read-only `prctl(0x53544C52U)` (`rom_stealth_get_uptime_off_prctl`) agar proses aplikasi mengambil `UPTIME_OFF` per-UID secara non-blocking (<1 us) langsung dari kernel.
  - `frameworks/base/core/jni/android_os_SystemClock.cpp`: Menyelaraskan `@CriticalNative` `elapsedRealtime()` & `elapsedRealtimeNanos()` dengan `UPTIME_OFF` (kunci cache `pid|uid` aman terhadap `fork()` & USAP, memakai raw `syscall(__NR_clock_gettime)` saat offset aktif agar tidak terjadi double-offset dengan `libstealth_prop.c`, dan zero-overhead pass-through untuk `system_server`/non-enrolled). `CLOCK_MONOTONIC`/`uptimeMillis()` sengaja tidak disentuh agar `Choreographer`/`SurfaceFlinger`/`Handler` tetap stabil.
  - `AlarmManager.java` (A10–11 `core/java/` & A12–14+ `apex/jobscheduler/`) & `Location.java`: Kompensasi `-UPTIME_OFF` pada `setImpl()` untuk `ELAPSED_REALTIME*` agar jadwal alarm tepat waktu, dan kompensasi `+UPTIME_OFF` anti-double-shift pada `Location.CREATOR.createFromParcel()` agar umur GPS fix akurat.
  - `native/libstealth_prop.c`: Menambahkan `hook_clock_gettime()` untuk `CLOCK_BOOTTIME`/`CLOCK_BOOTTIME_ALARM` di kode native C/C++/JNI/Rust.
- **Kernel Netlink MAC, `StatFs` Storage & Hardware VFS Hardening (`rom_stealth_prop.c`, `kernel_patcher.py`)**:
  - `net/core/rtnetlink.c`: Hook `IFLA_ADDRESS` (Linux 4.4–6.12+) & `IFLA_PERM_ADDRESS` (Linux 5.4–6.12+) via `stealth_lookup_net_mac()` sehingga `getifaddrs()`, `NetworkInterface.getHardwareAddress()`, `SIOCGIFHWADDR`, `/sys/class/net/*/address`, dan `WifiInfo.getMacAddress()` identik per profil.
  - `fs/statfs.c` (`user_statfs` -> `rom_stealth_adjust_statfs`): Kolom ke-8 `STORAGE_GB` pada `/proc/stealth_uid_map`; menskalakan `f_blocks`/`f_bfree`/`f_bavail` (overflow-safe `div64_u64` untuk ARM32 & ARM64, menjamin `f_bavail <= f_bfree <= f_blocks`) dan mengacak `f_fsid` per profil di mode spoofed maupun `stock`.
  - VFS hardware serial & fingerprint blocking (`rs_is_hw_fingerprint_kpath`): Mengembalikan `-ENOENT` untuk UID terdaftar pada `/proc/partitions`, `/proc/bus/input/devices`, `/sys/class/power_supply/{battery,bms}/{charge_full,cycle_count}`, flash CID/serial (`/sys/block/...`, `/sys/class/mmc_host/...`, `/sys/devices/platform/soc/...`), dan `/sys/devices/system/cpu/.../regs/identification/{midr_el1,revidr_el1}`.
- **Strict Installed-App Isolation (`STRICT_APPLIST`, default ON `1`) & Framework Identity Gaps**:
  - `RomStealth.java`, `PackageManagerService.java` (A10–12), `ComputerEngine.java` (A13–14+), `ActivityManagerService.java`, `kernel/sys.c` (`getpriority`), `sys_cfg_ctl`, & `AppProfileDetailActivity.java`: Menyembunyikan seluruh aplikasi pihak ketiga lain (`!ps.isSystem()`, tetap mempertahankan system app & Google Play Services) dari profil terdaftar, dengan toggle per-app *"Isolate All User Apps"*.
  - `Settings.java` (`System`, `Global`, `Secure`) & `SettingsProvider.java`: Memfilter `device_name`, `bluetooth_name`, `bluetooth_address` di mode `stock` maupun spoofed (ditandai uncacheable).
  - `BluetoothAdapter.java` (A10–12 `frameworks/base` & A13–14+ Mainline `packages/modules/Bluetooth` dengan refleksi aman terhadap `sdk_version: "module_current"`): Isolasi `getAddress()`, `getName()`, dan `getBondedDevices()` (kosong untuk profil terdaftar). Mainline `packages/modules/Wifi` juga diperbarui menggunakan refleksi aman terhadap batas APEX.
  - `TelephonyManager.java`: Menghubungkan `getDeviceId()`, `getDeviceId(int)`, `getSimSerialNumber(int)`, `getSubscriberId(int)`, dan `getLine1Number(int)` (mengembalikan `""` untuk profil terdaftar; MCC/MNC operator tetap dipertahankan agar cocok dengan IP seluler).
  - `StealthProfileHook.java` (`filterPackageInfo` & `filterAccounts`): Isolasi `firstInstallTime`/`lastUpdateTime` per profil (`INSTALL_TIME`/`UPDATE_TIME`), penyaringan akun pihak ketiga asing lintas aplikasi pada `AccountManager` sambil menghormati toggle `ISOLATE_GOOGLE`, serta guardrail kompatibilitas Play Integrity / AlwaysStrong / TrickyStore (`isProtectedGoogleSystemPkg` + `isAospTestKeysSignature`: selalu melewati `com.google.android.gms`/`com.android.vending`/`com.google.android.gsf` dan mempertahankan sertifikat asli paket `"android"` pada ROM `release-keys` non-spoofed, ditambah guard `is_protected_google_pkg` di `sys_cfg_ctl`).

  - **Auto-Cleaner Blokir Key Attestation GMS Lawas (`patch_framework.py`)**: Otomatis mendeteksi dan membuang hack SafetyNet era Android 10-11 yang meng-hardcode `KM_ERROR_UNIMPLEMENTED` (`-100`) untuk `com.google.android.gms` di `frameworks/base/keystore/java/android/security/KeyStore.java`, `system/security/keystore/keystore_attestation_id.cpp`, dan wrapper `key_store_service.cpp`, sehingga modul `AlwaysStrong` / `TEESimulator` / `TrickyStore` tetap menerima panggilan Binder `attestKey()`.

## [v32.0] - 2026-12-26 (Universal Rootless & Full-Stack Mock Location)

### Added
- **Arsitektur Rootless SELinux (`sepolicy/private/`, `userspace/sepolicy/patch_sepolicy.py`)**: Domain SELinux mandiri `u:r:sys_cfg_sync:s0` (`init_daemon_domain(sys_cfg_sync)`) lengkap dengan `file_contexts`, `genfs_contexts` (`/proc/stealth_uid_map`), dan otomasi pengecualian `neverallow` agar ROM berjalan penuh tanpa KernelSU/Magisk.
- **Isolasi Google Services & Cross-Profile Penuh (Android 10–14+, mode `stock` & spoofed)**:
  - **GAID & Play Install Referrer (`BinderProxy.java`, `StealthProfileHook.java`)**: Intersep IPC `com.google.android.gms.ads.identifier.internal.IAdvertisingIdService` (`getAdvertisingId`/`isAdTrackingLimited`/`getAdvertisingIdForApp`) dengan GAID UUID v4 per-profil, serta sanitasi `IGetInstallReferrerService` ke organic referrer tanpa click-ID lintas profil.
  - **Google App Set ID (`Binder.java`, `StealthProfileHook.java`)**: Intersep callback masuk `com.google.android.gms.appset.internal.IAppSetIdCallback` dengan encoder `SafeParcel` terverifikasi (`Status` + `AppSetInfoParcel`) memakai `APP_SET_ID` per-profil.
  - **GSF `android_id` menyeluruh (`ContentResolver.java` & `ContentProviderClient.java`)**: Mencakup overload legacy 6-argumen, overload Android 8+ `Bundle queryArgs`, dan jalur `ContentProviderClient.query()` (termasuk pada mode `stock`).
  - **Keystore 2.0 SQLite per-UID (`native/sys_cfg_ctl`, `device/rom_stealth.mk`)**: Menambahkan `keystore2_export_uid`, `keystore2_delete_uid`, dan `keystore2_import_uid` terhadap `/data/misc/keystore/persistent.sqlite` (Android 12–14+) lengkap dengan preservasi BLOB biner, remapping UID/ID anti-kolisi saat restore backup `.tar.gz`, pemulihan permission `1017:1017`, dan bundling `sqlite3`.
  - **Isolasi Akun Google (`AccountManager.java`) & Chrome Custom Tabs (`ApplicationPackageManager.java`, `AppProfileDetailActivity.java`)**: Memfilter `com.google`/`com.google.work`/`com.google.android.gms*` di seluruh getter `AccountManager` (`getAccounts`, `getAccountsAsUser`, `getAccountsByTypeAsUser`, `getAccountsByTypeForPackage`, `getAccountsForPackage`) dengan toggle `ISOLATE_GOOGLE` (default aktif), plus toggle opsional `ISOLATE_CUSTOM_TABS` untuk menyembunyikan `CustomTabsService` agar login web tetap di dalam `WebView` terisolasi.
  - **Konsistensi Mode `stock` & Widevine/MAC**: Mode `stock` sekarang ikut mengisolasi `GAID`, `APP_SET_ID`, `GSF_ID`, `MEDIA_DRM_ID` (Widevine `deviceUniqueId`), dan `WifiInfo` MAC (diturunkan dari `BOOT_ID` yang sama dengan hook kernel `net-sysfs`/`SIOCGIFHWADDR`).
- **Anti-deteksi Mock Location full-stack (Android 10–14+)**:
  - `Location.java`: sanitasi `isFromMockProvider()`/`isMock()`, `setIsFromMockProvider()`/`setMock()`, `CREATOR.createFromParcel()`, `getExtras()` (hapus `mockLocation`/`isMock`/`isFromMockProvider`/`mock`), dan normalisasi `elapsedRealtimeNanos`.
  - `LocationManagerService.java` (A10–A11) & `MockLocationProvider.java` (A12–A14+): clear flag mock server-side (otomatis bersih sampai GMS `FusedLocationProviderClient`), normalisasi `ProviderProperties` GPS (`requiresSatellite=true`, `POWER_HIGH`, `ACCURACY_FINE`), dan penyembunyian custom test provider non-standar.
  - `AppOpsService.java`: menyembunyikan `OP_MOCK_LOCATION` dari query lintas-paket user app tanpa mengganggu `system_server` maupun self-check aplikasi mock GPS.
  - `PackageManagerService.java` (A10–A12) & `ComputerEngine.java` (A13–A14+): filter dinamis aplikasi pihak ketiga yang meminta `android.permission.ACCESS_MOCK_LOCATION` serta strip permission di `StealthProfileHook.filterPackageInfo()`.
  - `SettingsProvider.java` & `RomStealthFragment.java`: toggle `Hide Mock Location (System-Wide)` + picker per-app `rom_stealth_hide_mock_apps`, serta sanitasi `mock_location` dan `mock_location_app`.
- **Zero-trampoline Native 32/64-bit & Kernel `build.prop` Shadow (`bionic`, `kernel`, `sys_cfg_ctl`, `ActivityThread`)**:
  - **Bionic `system_properties.cpp` (`userspace/bionic/patch_bionic.py`)**: Menambahkan loader per-profil lock-free langsung di `libc` (`RomStealthPropEntry` yang layout-compatible dengan `struct prop_info` pada offset `0/4/96`, zero heap, zero global ctor, aman untuk `libc.so` dan static `libc.a`), membaca `/data/data/<pkg>/.stealth_sprop` lewat `prctl(0x53544C51U)` (fallback `/proc/self/cmdline`), sehingga properti profil & cross-OEM hiding aktif 0 ms pada aplikasi **32-bit maupun 64-bit** serta child process `getprop` tanpa `LD_PRELOAD` atau inline trampoline, sambil menjaga `ro.board.platform` tetap aman bagi GPU/gralloc HAL. Mendukung anchor `Read()`/`ReadCallback()` AOSP 10–11 dan 12–14+.
  - **Kernel universal `/dev/__properties__/*` trie shadow, `build.prop` shadow & `prctl(0x53544C51U)` (`mm/rom_stealth_prop.c`, `fs/open.c`, `kernel/sys.c`)**:
    - Menambahkan patcher trie Bionic `prop_area` iteratif (`rs_patch_prop_area_trie`) untuk seluruh file `/dev/__properties__/*` (`build_prop:s0`, `default_prop:s0`, `system_prop:s0`, dsb.) — mem-patch override profil dari `.stealth_sprop` (mendukung properti pendek `<92B` maupun panjang `>=92B` via `kLongFlag`), meng-unlink properti custom ROM / cross-OEM (`bt->prop = 0`), mem-mask USB/ADB, menjaga `ro.board.platform` untuk GPU HAL, dan pass-through zero-overhead jika tidak ada properti yang berubah. Menutup kebocoran raw `svc #0` `openat` + `mmap` dari SDK native/anti-fraud.
    - Menambahkan kolom ke-7 (`sprop_path`) pada `/proc/stealth_uid_map` dan membungkus buka file `/system|vendor|product|system_ext|odm/build.prop` & `/default.prop` menjadi shmem shadow root-owned `0644` di kernel.
  - **Isolasi Public Storage `/sdcard/` End-to-End (`rom_stealth_prop.c`, `fs/open.c`, `RomStealth.java`, `StealthProfileHook.java`, `libstealth_prop.c`, `ActivityManagerService`, `sys_cfg_ctl`, `AppProfileDetailActivity.java`)**:
    - Selalu memblokir & menyembunyikan `/sdcard/StealthBackups` dan `/sdcard/KuySpoof` di seluruh alias mount (`/sdcard`, `/mnt/sdcard`, `/storage/emulated/0`, `/storage/self/primary`, `/mnt/user/0/primary`, `/data/media/0`) untuk semua `uid >= 10000`.
    - Menambahkan toggle per-profil `STORAGE_ISOLATION` (default aktif `1`): me-revoke `READ/WRITE_EXTERNAL_STORAGE`, `ACCESS_MEDIA_LOCATION`, `READ_MEDIA_{IMAGES,VIDEO,AUDIO}`, menyetel AppOps `ignore` termasuk `MANAGE_EXTERNAL_STORAGE` & `LEGACY_STORAGE`, menyinkronkan `rom_stealth_iso_storage_apps` ke daftar kernel `iso_storage:`, serta memblokir akses langsung `/sdcard/...` di kernel VFS (`rom_stealth_check_open_path`, `O_DIRECTORY` root -> `-EACCES`, subpath publik & traversal `..` -> `-ENOENT`) dan userspace sambil tetap mengizinkan `Android/{data,obb,media}` serta SAF/Photo Picker.
  - **Pre-generasi `.stealth_sprop` (`native/sys_cfg_ctl`)**: `publish_profile()` kini membuat `/data/data/<pkg>/.stealth_sprop` sebelum aplikasi dibuka agar Bionic & kernel shadow langsung siap di milidetik ke-0.
  - **`ActivityThread.java` A10–A14+ (`userspace/framework/patch_framework.py`)**: Menambahkan varian 4-argumen `Process.setStartTimes` (A13–14+), `AppCompatCallbacks` (A12), fallback `Process.setArgV0`, serta hook lengkap `AndroidOs.access`/`open`/`stat`.
- **Dukungan universal Linux `4.4–6.12+` & Android `10–14+`**:
  - Sanitasi `uname`/`/proc/version` dinamis (`rom_stealth_sanitize_uts_release`, `rom_stealth_sanitize_uts_version`, `rom_stealth_format_proc_version`) menggantikan string hardcode `4.4.192` / `mi-server`.
  - Varian Linux `5.12–6.12+` di `kernel_patcher.py`: `vfs_getattr_nosec` (`mnt_userns`/`idmap`), `show_map_vma` (`file_inode(file)`), `unix_find_abstract`, `boottime.tv_sec`, `proc_do_uuid` 5.17+, `drivers/base/soc.c` `serial_number`, serta `bool filldir`/`filldir64` (`return true;`) pada Linux `6.1+`.
  - Varian Android `13–14+` di `patch_framework.py` & `patch_services.py`: `PackageInfoFlags`, refleksi `SigningDetails` (tanpa import `PackageParser`), auto-discovery Mainline `packages/modules/Wifi`, dan hook otomatis `ComputerEngine.shouldFilterApplicationInternal()`.

### Fixed
- **`native/Android.bp`, `device/rom_stealth.mk`, & `device/BoardConfigStealth.mk`**: Menambahkan modul `prebuilt_etc` untuk `privapp-permissions-stealth.xml`, memisahkan variabel board/SELinux (`BOARD_PLAT_PRIVATE_SEPOLICY_DIRS` / `SYSTEM_EXT_PRIVATE_SEPOLICY_DIRS` / `BOARD_ROOT_EXTRA_FOLDERS`) ke `device/BoardConfigStealth.mk` agar Kati Android 11–14+ bebas error readonly variable, menambahkan `mlstrustedsubject` di `sys_cfg_sync.te` & patch neverallow `system/sepolicy/private/domain.te`, menghapus entri orphan `init.sys_cfg.rc` dari `PRODUCT_PACKAGES`, dan mengubah `libandroid_prop_compat` menjadi `compile_multilib: "both"` (ARM64 + ARM32).
- **Hardening audit AOSP 10–14 & Linux 4.4–6.12+**: Memperbaiki potensi stack info leak (`= {0}`) di `newuname`, missing `<linux/cred.h>` di header kernel, `proc_do_uuid` Linux 5.17–6.12 (`uuid_string`/`buf`), atomic `btime` replacement di `fs/proc/stat.c`, `do_sys_openat2` / `soc_info_show` / `dev_get_mac_address` / `filldir64` Linux 6.1–6.6, auto-discovery `core/java/android/location/Location.java` + `getElapsedRealtimeNanos()` + `StickyBroadcast` + `SettingsProvider` A14 switch-arrow + `ComputerEngine.shouldFilterApplication` A14, lock-free `BinderProxy` descriptor lookup di `StealthProfileHook`, atomic post-fork + long `>=92B` `ReadCallback` di Bionic, dan preset `"auto"` (menggantikan `"pixel6"`) di `StealthProfiles`.
- **`native/init.sys_cfg.rc` & `native/sys_cfg_ctl`**: Menghapus `seclabel u:r:ksu:s0`, memindahkan storage utama ke `/data/misc/stealth_profiles` (dengan migrasi otomatis satu kali dari `/data/adb/stealth_profiles`), serta mendukung multi-launcher (`Launcher3`/`Trebuchet`).
- **`kernel/common/mm/rom_stealth_prop.c`**: Menambahkan `android_prop_compat` ke VMA hiding (`/proc/<pid>/maps`), serta menyembunyikan `/data/misc/stealth_profiles`, `stealth_profiles`, dan file `.stealth_*` di VFS/readdir.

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
