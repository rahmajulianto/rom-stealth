# Compatibility and Porting Matrix

This document lists exact API differences across Linux kernels (`4.4` to `6.1+`) and Android versions (`10` to `14+`) for every ROM Stealth hook, separating what `stealthctl.py` adapts automatically from what requires manual porting.

## Kernel Compatibility (`4.4` to `6.1+`)

Core support in `kernel/common/mm/rom_stealth_prop.c` already compiles conditionally across kernel generations using `LINUX_VERSION_CODE`:

| Symbol / API | Linux 4.4 - 4.13 | Linux 4.14 - 5.5 | Linux 5.6 - 5.19 | Linux 6.0 - 6.7 | Linux 6.8+ | Handled in `rom_stealth_prop.c` |
| --- | --- | --- | --- | --- | --- | --- |
| `kernel_read` / `kernel_write` | `(file, offset, buf, count)` | `(file, buf, count, &pos)` | `(file, buf, count, &pos)` | `(file, buf, count, &pos)` | `(file, buf, count, &pos)` | Automatic (`>= 4.14.0`) |
| `proc_create` ops struct | `struct file_operations` | `struct file_operations` | `struct proc_ops` | `struct proc_ops` | `struct proc_ops` | Automatic (`>= 5.6.0`) |
| Bounded string copy | `strlcpy` | `strlcpy` | `strlcpy` | `strscpy` | `strscpy` | Automatic (`>= 6.0.0`) |
| Inode dentry alias member | `d_u.d_alias` | `d_u.d_alias` | `d_u.d_alias` | `d_u.d_alias` | `d_alias` | Automatic (`>= 6.8.0`) |

### Kernel Hook Sites by Version

| Hook Module | Target File | 4.4 / 4.9 | 4.14 / 4.19 | 5.4 / 5.10 | 5.15 / 6.1+ | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| Core & shmem shadow | `mm/rom_stealth_prop.c`, `include/linux/rom_stealth.h`, `mm/Makefile` | Auto | Auto | Auto | Auto | Independent of `CONFIG_KSU`; universal `/dev/__properties__/*` trie shadow (`short` + `kLongFlag`) + `build.prop` shadow + `iso_storage` VFS filter; verify `CONFIG_SHMEM=y` |
| SELinux context oracle | `security/selinux/ss/services.c` | Auto (`hashtab_search(pol->p_types.table, ...)`) | Auto (`symtab_search(&pol->p_types, ...)`) | Auto (`symtab_search(&pol->p_types, ...)`) | Auto (`symtab_search(&policydb->p_types, ...)`) | Blocks `ksu`, `ksu_file`, `adbroot*`, `backuptool`, `lineage_*`, `magisk*`, `su*` for `uid >= 10000` |
| SELinux `avd.seqno` clamp | `security/selinux/selinuxfs.c` | Auto (`security_compute_av_user(ssid, ...)`) | Auto (`security_compute_av_user(fsi->state, ...)`) | Auto (`security_compute_av_user(fsi->state, ...)`) | Auto (`security_compute_av_user(&selinux_state, ...)`) | Clamps `avd.seqno = 1U` for `uid >= 10000` |
| `open` / `faccessat` + prop shadow | `fs/open.c` | Auto (`do_sys_open`, `SYSCALL_DEFINE3(faccessat)`) | Auto (`do_sys_open`, `do_faccessat`) | Auto (`do_sys_openat2` on 5.6+) | Auto (`do_sys_openat2`) | Enforces `rom_stealth_check_open_path` (`iso_storage` + `O_DIRECTORY` root guard) & wraps `/dev/__properties__/*` + `build.prop` via shmem shadow |
| `/data/local/tmp` inode + `stat`/`readlinkat` | `fs/stat.c` | Auto (`vfs_getattr_nosec(path, stat)`, `vfs_fstatat`, `readlinkat`) | Auto (`vfs_getattr_nosec(..., request_mask, query_flags)`, `vfs_statx`) | Auto (`do_readlinkat`, `vfs_statx`) | Auto (`mnt_userns` on 5.12-6.2 & `idmap` on 6.3+) | Reference diff: `kernel/patches/reference-4.4-sdm660/fs_stat.c.patch` |
| `mknodat` & `do_unlinkat` errno-oracle | `fs/namei.c` | Auto (`user_path_create`, `do_unlinkat`) | Auto | Auto | Auto (`filename_create`) | **v39.5**: normalizes `-EEXIST` -> `-EACCES` on blocked paths and hides blocked/isolated paths in `do_unlinkat` (`liboecsec_ov.so`) |
| Per-UID bijective inode isolation | `fs/stat.c`, `fs/readdir.c`, `fs/proc/task_mmu.c` | Auto (`rom_stealth_adjust_inode`) | Auto | Auto | Auto | **v39.5**: deterministic per-UID XOR offset on userland `stat`/`getdents`/`/proc/maps` inodes (`libbd-install.so`) |
| Per-UID eMMC/SD CID & loop backing_file | `drivers/mmc/core/{mmc,sd}.c`, `drivers/block/loop.c` | Auto (`rom_stealth_get_mmc_cid`, `rom_stealth_loop_backing`) | Auto | Auto | Auto (`sysfs_emit`) | **v39.6**: per-UID 128-bit CID and `/sys/class/block/loop*/loop/backing_file` root-path sanitization (`libpsec.so`) |
| `statfs` / `statfs64` path block & storage scaling | `fs/statfs.c` | Auto (`user_statfs` / `SYSCALL_DEFINE2(statfs)`) | Auto (`user_statfs`) | Auto (`user_statfs`) | Auto (`user_statfs`) | Blocks stealth paths AND calls `rom_stealth_adjust_statfs()` (`div64_u64` ARM32/ARM64-safe capacity + `f_fsid` per-UID isolation) |
| `/proc/<pid>/maps` VMA filter | `fs/proc/task_mmu.c` | Auto (`show_map_vma`) | Auto (`show_map_vma`) | Auto (`show_map_vma`) | Auto (`file_inode(vma->vm_file)` & `file_inode(file)`) | Hides `frida`, `lsposed`, `magisk`, `stealth_prop`, `android_prop_compat`, and `/data/adb` mappings for `uid >= 10000` |
| `/proc/<pid>/map_files` filter | `fs/proc/base.c` | Auto (`proc_map_files_lookup`) | Auto (`proc_map_files_lookup`) | Auto (`proc_map_files_lookup`) | On 6.1+, `mm->mmap` linked list was replaced by Maple Tree (`VMA_ITERATOR`); port `proc_map_files_readdir` using `for_each_vma` | Reference diff: `kernel/patches/reference-4.4-sdm660/fs_proc_base.c.patch` |
| `TracerPid` preservation | `fs/proc/array.c` | Auto (revert to stock `tpid`) | Auto | Auto | Auto | **v39.2+**: keeps stock `TracerPid` so Promon SHIELD / DexGuard self-ptrace canaries (BRImo, Livin') pass without divide-by-zero crashes |
| Per-UID uptime offset | `fs/proc/uptime.c` | Auto (`get_monotonic_boottime`) | Auto (`ktime_get_boottime_ts64`) | Auto (`ktime_get_boottime_ts64`) | Auto (`ktime_get_boottime_ts64`) | Adds configured per-UID offset to `uptime.tv_sec` |
| `@jdwp-control` abstract socket | `net/unix/af_unix.c` | Auto (`unix_find_other`) | Auto (`unix_find_other`) | Auto (`unix_find_other`) | Auto (`unix_find_abstract` on 5.18+/6.1+) | Returns `-ECONNREFUSED` for `uid >= 10000` |
| `prctl(0x53544C50U..52U)` bridge & `newuname` | `kernel/sys.c` | Auto | Auto | Auto | Auto (dynamic `rom_stealth_sanitize_uts_*`) | `0x53544C50U` (UID sync, root/system), `0x53544C51U` (sprop path), `0x53544C52U` (uptime offset); `getpriority(PRIO_USER)` enforces `strict_al` & `hide_al` |
| SoC identity, QCOM serial & `cpuinfo` | `drivers/base/soc.c`, `drivers/soc/qcom/socinfo.c`, `arch/arm64/kernel/cpuinfo.c` | Auto (QCOM 4.4) | Auto (`drivers/base/soc.c` `serial_number` + `soc_info_get`) | Auto (`drivers/base/soc.c` `serial_number`) | Auto (`drivers/base/soc.c` `serial_number`) | Universal `serial_number` hook in `drivers/base/soc.c` plus QCOM 4.4 `msm_get_serial_number` |
| `/proc/version` sanitization | `fs/proc/version.c` | Auto (`rom_stealth_format_proc_version`) | Auto | Auto | Auto | Dynamically formats clean banner matching real kernel major.minor.patch |
| `getdents`/`getdents64` filter | `fs/readdir.c` | Auto (`filldir`, `filldir64`, `return 0`) | Auto | Auto | Auto (`bool` `filldir`/`filldir64`, `return true` on 6.1+) | Hides `stealth_uid_map`, `stealth_profiles`, `StealthBackups`, `KuySpoof`, `.stealth_*`, and `su` entries for `uid >= 10000` |
| Per-UID `boot_id` | `drivers/char/random.c` | Auto (`proc_do_uuid`) | Auto | Auto | Auto (`proc_do_uuid` 5.17+/6.1+ variant) | Isolates `/proc/sys/kernel/random/boot_id` per-UID |
| Per-UID `wlan0`/`eth0` MAC (sysfs, ioctl, rtnetlink) | `net/core/net-sysfs.c`, `net/core/dev_ioctl.c`/`dev.c`, `net/core/rtnetlink.c` | Auto (`address_show`, `SIOCGIFHWADDR`, `IFLA_ADDRESS`) | Auto | Auto (+ `IFLA_PERM_ADDRESS` 5.4+) | Auto (`dev_get_mac_address` + `IFLA_PERM_ADDRESS`) | Keeps sysfs, ioctl, `getifaddrs()`/`RTM_GETLINK`, and Java `WifiInfo` MAC identical per-UID |
| Per-UID `btime` & `/proc/meminfo` RAM | `fs/proc/stat.c`, `fs/proc/meminfo.c` | Auto (`show_stat` `jif`, `meminfo_proc_show`) | Auto | Auto (`boottime.tv_sec`) | Auto (`boottime.tv_sec`) | Uses `u64` offset for `btime` and scales `MemTotal`/`MemFree`/`MemAvailable` from `ram_mb` |
| `/proc/net/arp` privacy | `net/ipv4/arp.c` | Auto (`arp_seq_show`) | Auto | Auto | Auto | Hides gateway neighbor MAC entries for active stealth profiles |

### GKI Kernel Notes (`5.10+`)

On GKI kernels (`android12-5.10`, `android13-5.15`, `android14-6.1`), inline hooks inside core VFS (`fs/open.c`, `fs/stat.c`, `security/selinux/`) require building the kernel image from source rather than loading a pure out-of-tree `.ko` module. Also check KMI symbol list ABI checks (`ABI_DEFINITION`) if building with `kleaf` or `build.sh`.

## Android Userspace Compatibility (`10` to `14+`)

| Component | Android 10 (API 29) | Android 11 (API 30) | Android 12 / 12L (API 31-32) | Android 13 (API 33) | Android 14+ (API 34+) |
| --- | --- | --- | --- | --- | --- |
| Bionic `system_property_api.cpp` + `prop_area.cpp` | Verified (`v39.3` clean zero-inline-hook `__bionic_set_process_prop_overrides` + caller-aware `ro.board.platform` via `AsIsGraphicsHalCaller` + `MAP_FIXED` remap + `CachedProperty` uid guard; see `userspace/patches/reference-aosp10/bionic_v39_3_clean.patch`) | Auto / port `bionic_v39_3_clean.patch` | Auto / port | Auto / port | Auto / port |
| Init `property_service.cpp` | Verified (`workaround_snet_properties` serial-safe) | Auto / Skipped if stock init | Auto / Skipped if stock init | Auto / Skipped if stock init | Auto / Skipped if stock init |
| ServiceManager | Verified (`service_manager.c`, C) | Auto (`ServiceManager.cpp`, C++) | Auto (`ServiceManager.cpp`, C++) | Auto (`ServiceManager.cpp`, C++) | Auto (`ServiceManager.cpp`, C++) |
| `RomStealth.java` & `StealthProfileHook.java` | Verified | Compatible | Compatible (check `Build` reflection fields if hidden-API restrictions change) | Compatible | Compatible |
| `WifiInfo`, `WifiManager`, `BluetoothAdapter`, `KeyguardManager`, `Sensor`, `Debug`, `ContentResolver`, `ContentProviderClient` | Verified (`v28`/`v29`) | Auto (Mainline Wifi reflection + Bundle/CPC) | Auto | Auto (Mainline Bluetooth `module_current` reflection) | Auto |
| Clock Consistency (`android_os_SystemClock.cpp`, `AlarmManager.java`, `Location.java`, `libstealth_prop.c`) | Auto (`core/java/AlarmManager.java` + `@CriticalNative` JNI) | Auto | Auto (`apex/jobscheduler/.../AlarmManager.java`) | Auto | Auto |
| `Settings.java` (`Secure`/`System`/`Global`) & `TelephonyManager.java` (`IMEI`/`DeviceId`/`ICCID`/`IMSI`/`Line1Number`) | Auto | Auto | Auto | Auto | Auto |
| `WifiManager.getDhcpInfo`, `PowerProfile`, `BatteryManager` (PIPO v39.5) | Auto | Auto | Auto | Auto | Auto |
| `AccountManager` (`getUserData`/`setUserData` namespacing), `ContentResolver` cross-app block, `AppBackupUtils` Auto Backup exclusion (v39.6) | Auto | Auto | Auto | Auto | Auto |
| `BinderProxy` + `Binder` (GAID, App Set ID, Play Install Referrer) & `AccountManager` (`com.google` isolation) | Auto (`IAdvertisingIdService`, `IAppSetIdCallback` SafeParcel, `IGetInstallReferrerService`, all `AccountManager` getters) | Auto | Auto | Auto (`mAccountsForUserCache` + dual `onTransact`) | Auto |
| Per-UID Keystore isolation (`sys_cfg_ctl`) | Keystore 1.0 (`/data/misc/keystore/user_0/<uid>_*`) | Keystore 1.0 | Keystore 2.0 SQLite (`persistent.sqlite`, UID rebind + ID collision safe) | Keystore 2.0 SQLite | Keystore 2.0 SQLite |
| Legacy GMS Key Attestation Unblock (`patch_framework.py`) | Auto-cleans hardcoded `-100` (`KM_ERROR_UNIMPLEMENTED`) SafetyNet blocks in `KeyStore.java` & `system/security/keystore/` | Auto-cleans when present | N/A (Keystore2) | N/A (Keystore2) | N/A (Keystore2) |
| `MediaDrm.java` + `android_media_MediaDrm.cpp` | Verified (`v28`, 32/64-bit `libmedia_jni.so`) | Auto (verify JNI method table) | Auto | Auto | Auto |
| `ApplicationPackageManager.java` | Verified (`getPackageInfoAsUser`) | Auto | Auto | Auto (`PackageInfoFlags` overload + reflection `SigningDetails`) | Auto (`PackageInfoFlags` overload) |
| `Location.java` + `LocationManagerService` / `MockLocationProvider` + `GnssLocationProvider` + `WifiScanner` + `TelephonyRegistry` + `AppOpsService` | Verified (`v39.3` zero-real-location-leak: passive GMS FLP mock override, `isFromMockProvider` exposed only to `system_server`/GMS FLP and stripped for all user apps, raw GNSS/NMEA/SvStatus/Measurements/Navigation/Batch suppressed, Wi-Fi/Cell geolocation scans blocked while keeping Settings Wi-Fi UI working) | Auto | Auto (`isMock`, `MockLocationProvider`) | Auto (`isMock`, `MockLocationProvider`, `isOpRestrictedLocked`) | Auto |
| `SettingsProvider.java` (live SSAID + Hide Dev/Mock) | Verified | Auto | Auto | Auto | Auto |
| Package visibility filtering | Verified (`PackageManagerService.filterAppAccessLPr`) | Auto | Auto | Auto (`ComputerEngine.shouldFilterApplicationInternal()` + dynamic `ACCESS_MOCK_LOCATION` hiding) | Auto (`ComputerEngine.shouldFilterApplicationInternal()`) |
| Rootless SELinux Policy (`sepolicy/private/sys_cfg_sync.te`) | Auto (`BOARD_PLAT_PRIVATE_SEPOLICY_DIRS`) | Auto (`SYSTEM_EXT_PRIVATE_SEPOLICY_DIRS`) | Auto | Auto | Auto |
| `AccessibilityManagerService` | Reference patch (`fwb_AccessibilityManagerService.patch`) | Manual port from reference diff | Manual port | Manual port (`AccessibilityUserState` refactor) | Manual port |
| `ActivityManagerService` (`USB_STATE` + kernel UID sync) | Reference patch (`fwb_ActivityManagerService.patch`) | Manual port (check `BroadcastQueue`) | Manual port | Manual port (`BroadcastQueueModernImpl` in A14) | Manual port |
| `AdbService` & `AdbDebuggingManager` | Reference patches | Manual port (wireless ADB added in A11) | Manual port | Manual port | Manual port |
| Settings Hub UI (`RomStealthFragment`) | Verified (Light + Dark) | Auto (verify `SettingsGateway` path) | Auto (check Material 3 / Silk theme attrs) | Auto (check `SettingsGateway` / SPA) | Auto |
| `StealthProfiles.apk` | Verified (`minSdkVersion=29`) | Compatible | Compatible | Compatible (update `FLAG_MUTABLE`/`IMMUTABLE` if rebuilding from source) | Compatible |

## Porting Workflow for a New ROM or Kernel

For the complete end-to-end walkthrough for another phone/ROM (including Non-GKI `4.4`-`5.4` with `JackA1ltman/NonGKI_Kernel_Build_2nd` SUSFS `v2.4.0` + BakaSU, GKI `5.10`-`6.12`, clean Bionic `v39.3`, Native HMA, Native AlwaysStrong, Zero-Real-Location-Leak, and Device/Vendor tree wiring), see **[docs/PORTING_OTHER_ROM.md](PORTING_OTHER_ROM.md)**.

Quick summary:
1. Run `python3 stealthctl.py probe <aosp_root> --kernel-dir <kernel_dir>` to inspect exact target layout and detect `ro.build.selinux=1` leaks.
2. Run `python3 stealthctl.py apply <aosp_root> --profile full --dry-run` to see which hooks match automatically (`DRY_RUN`) and which report `NEEDS_PORT`.
3. Apply the auto-matched modules first with `python3 stealthctl.py apply <aosp_root> --profile full` and port `userspace/patches/reference-aosp10/bionic_v39_3_clean.patch` into `bionic/libc/`.
4. For every `[NEEDS_PORT]` item, open the printed reference diff under `kernel/patches/reference-4.4-sdm660/` or `userspace/patches/reference-aosp10/`, port the minimal hook to the target file, and add the new anchor tuple to the corresponding patcher script so future runs remain automatic.
5. Run `python3 stealthctl.py audit <aosp_root>` until all checks report `OK`, build the ROM, then run `verify-device` and the 6-point live verification checklist against the live device.
