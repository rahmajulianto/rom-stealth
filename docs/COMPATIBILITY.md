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
| Core & shmem shadow | `mm/rom_stealth_prop.c`, `include/linux/rom_stealth.h`, `mm/Makefile` | Auto | Auto | Auto | Auto | Independent of `CONFIG_KSU`; verify `CONFIG_SHMEM=y` |
| SELinux context oracle | `security/selinux/ss/services.c` | Auto (`hashtab_search(pol->p_types.table, ...)`) | Auto (`symtab_search(&pol->p_types, ...)`) | Auto (`symtab_search(&pol->p_types, ...)`) | Auto (`symtab_search(&policydb->p_types, ...)`) | Blocks `ksu`, `ksu_file`, `adbroot*`, `backuptool`, `lineage_*`, `magisk*`, `su*` for `uid >= 10000` |
| SELinux `avd.seqno` clamp | `security/selinux/selinuxfs.c` | Auto (`security_compute_av_user(ssid, ...)`) | Auto (`security_compute_av_user(fsi->state, ...)`) | Auto (`security_compute_av_user(fsi->state, ...)`) | Auto (`security_compute_av_user(&selinux_state, ...)`) | Clamps `avd.seqno = 1U` for `uid >= 10000` |
| `open` / `faccessat` + prop shadow | `fs/open.c` | Auto (`do_sys_open`, `SYSCALL_DEFINE3(faccessat)`) | Auto (`do_sys_open`, `do_faccessat`) | Auto (`do_sys_openat2` on 5.6+) | Auto (`do_sys_openat2`) | On 5.8+, `faccessat2` shares `do_faccessat`; check anchor if custom OEM patches touch `faccessat` |
| `/data/local/tmp` inode + `stat`/`readlinkat` | `fs/stat.c` | Auto (`vfs_getattr_nosec(path, stat)`, `vfs_fstatat`, `readlinkat`) | Auto (`vfs_getattr_nosec(..., request_mask, query_flags)`, `vfs_statx`) | Auto (`do_readlinkat`, `vfs_statx`) | Port `vfs_getattr_nosec` if `mnt_idmap`/`user_namespace` parameter added (5.12+/6.3+) | Reference diff: `kernel/patches/reference-4.4-sdm660/fs_stat.c.patch` |
| `statfs` / `statfs64` path block | `fs/statfs.c` | Auto (`user_statfs` / `SYSCALL_DEFINE2(statfs)`) | Auto (`user_statfs`) | Auto (`user_statfs`) | Auto (`user_statfs`) | Patching `user_statfs` covers both `statfs` and `statfs64` in one place |
| `/proc/<pid>/maps` VMA filter | `fs/proc/task_mmu.c` | Auto (`show_map_vma`) | Auto (`show_map_vma`) | Auto (`show_map_vma`) | Check `vma->vm_file` local variable naming in `show_map_vma` | Hides `frida`, `lsposed`, `magisk`, `stealth_prop`, and `/data/adb` mappings for `uid >= 10000` |
| `/proc/<pid>/map_files` filter | `fs/proc/base.c` | Auto (`proc_map_files_lookup`) | Auto (`proc_map_files_lookup`) | Auto (`proc_map_files_lookup`) | On 6.1+, `mm->mmap` linked list was replaced by Maple Tree (`VMA_ITERATOR`); port `proc_map_files_readdir` using `for_each_vma` | Reference diff: `kernel/patches/reference-4.4-sdm660/fs_proc_base.c.patch` |
| `TracerPid` zeroing | `fs/proc/array.c` | Auto (`task_state`) | Auto (`seq_put_decimal_ull`) | Auto (`seq_put_decimal_ull`) | Auto (`seq_put_decimal_ull`) | Only masks for `uid >= 10000` |
| Per-UID uptime offset | `fs/proc/uptime.c` | Auto (`get_monotonic_boottime`) | Auto (`ktime_get_boottime_ts64`) | Auto (`ktime_get_boottime_ts64`) | Auto (`ktime_get_boottime_ts64`) | Adds configured per-UID offset to `uptime.tv_sec` |
| `@jdwp-control` abstract socket | `net/unix/af_unix.c` | Auto (`unix_find_other`) | Auto (`unix_find_other`) | Auto (`unix_find_other`) | Check signature of `unix_find_other` (6.1+ splits `sunname` handling) | Returns `-ECONNREFUSED` for `uid >= 10000` |
| `prctl(0x53544C50U)` bridge & `newuname` | `kernel/sys.c` | Auto | Auto | Auto | Auto | `prctl` restricted to `uid == 0/1000`; `newuname` sanitizes `release`/`version` for `uid >= 10000`; `getpriority(PRIO_USER)` filters hidden appids |
| SoC identity, QCOM serial & `cpuinfo` | `drivers/base/soc.c`, `drivers/soc/qcom/socinfo.c`, `arch/arm64/kernel/cpuinfo.c` | Auto (QCOM 4.4) | Check `soc_info_get` / `msm_get_serial_number` / `c_show` | Check `c_show` (mainline 5.x dropped `Hardware:` line on arm64 unless vendor restores it) | Vendor-specific | `msm_get_serial_number` formats hex `soc_serial` as unsigned decimal `%u` |
| `/proc/version` sanitization | `fs/proc/version.c` | Auto (`version_proc_show`) | Auto | Auto | Auto | Strips custom build user/host/compiler banner for `uid >= 10000` |
| `getdents`/`getdents64` filter | `fs/readdir.c` | Auto (`filldir`, `filldir64`) | Auto | Auto | Check `filldir64` signature (6.1+ returns `bool`) | Hides `stealth_uid_map` and `su` entries for `uid >= 10000` |
| Per-UID `boot_id` | `drivers/char/random.c` | Auto (`proc_do_uuid`) | Auto | Auto | Auto (5.17+ check `sysctl_bootid` symbol) | Isolates `/proc/sys/kernel/random/boot_id` per-UID |
| Per-UID `wlan0`/`eth0` MAC | `net/core/net-sysfs.c`, `net/core/dev_ioctl.c` | Auto (`address_show`, `SIOCGIFHWADDR`) | Auto | Auto | Auto | Keeps sysfs MAC and ioctl MAC identical per-UID |
| Per-UID `btime` & `/proc/meminfo` RAM | `fs/proc/stat.c`, `fs/proc/meminfo.c` | Auto (`show_stat`, `meminfo_proc_show`) | Auto | Auto | Check `show_stat` format | Uses `u64` offset for `btime` and scales `MemTotal`/`MemFree`/`MemAvailable` from `ram_mb` |
| `/proc/net/arp` privacy | `net/ipv4/arp.c` | Auto (`arp_seq_show`) | Auto | Auto | Auto | Hides gateway neighbor MAC entries for active stealth profiles |

### GKI Kernel Notes (`5.10+`)

On GKI kernels (`android12-5.10`, `android13-5.15`, `android14-6.1`), inline hooks inside core VFS (`fs/open.c`, `fs/stat.c`, `security/selinux/`) require building the kernel image from source rather than loading a pure out-of-tree `.ko` module. Also check KMI symbol list ABI checks (`ABI_DEFINITION`) if building with `kleaf` or `build.sh`.

## Android Userspace Compatibility (`10` to `14+`)

| Component | Android 10 (API 29) | Android 11 (API 30) | Android 12 / 12L (API 31-32) | Android 13 (API 33) | Android 14+ (API 34+) |
| --- | --- | --- | --- | --- | --- |
| Bionic `system_properties.cpp` | Verified (`com.android.runtime.release` APEX) | Auto (rebuild `com.android.runtime` / Bionic) | Auto | Auto | Auto (verify `ReadCallback` signature) |
| Init `property_service.cpp` | Verified (`workaround_snet_properties` serial-safe) | Auto / Skipped if stock init | Auto / Skipped if stock init | Auto / Skipped if stock init | Auto / Skipped if stock init |
| ServiceManager | Verified (`service_manager.c`, C) | Auto (`ServiceManager.cpp`, C++) | Auto (`ServiceManager.cpp`, C++) | Auto (`ServiceManager.cpp`, C++) | Auto (`ServiceManager.cpp`, C++) |
| `RomStealth.java` & `StealthProfileHook.java` | Verified | Compatible | Compatible (check `Build` reflection fields if hidden-API restrictions change) | Compatible | Compatible |
| `WifiInfo`, `WifiManager`, `KeyguardManager`, `Sensor`, `Debug`, `ContentResolver` | Verified (`v28`/`v29`) | Auto | Auto | Check `ContentResolver.query` overload | Check `ContentResolver.query` overload |
| `MediaDrm.java` + `android_media_MediaDrm.cpp` | Verified (`v28`, 32/64-bit `libmedia_jni.so`) | Auto (verify JNI method table) | Auto | Auto | Auto |
| `ApplicationPackageManager.java` | Verified (`getPackageInfoAsUser`) | Auto | Auto | Port (`PackageInfoFlags` overload in A13+) | Port (`PackageInfoFlags` overload) |
| `SettingsProvider.java` (live SSAID + Hide Dev) | Verified | Auto (same `getSsaidSettingLocked`) | Auto | Check `SettingsState` lock helper signature | Check `SettingsState` & `DeviceConfig` |
| Package visibility filtering | Verified (`PackageManagerService.filterAppAccessLPr`) | Auto | Auto | `NEEDS_PORT`: moved to `ComputerEngine.shouldFilterApplicationInternal()` | `NEEDS_PORT`: `ComputerEngine.shouldFilterApplicationInternal()` |
| `AccessibilityManagerService` | Reference patch (`fwb_AccessibilityManagerService.patch`) | Manual port from reference diff | Manual port | Manual port (`AccessibilityUserState` refactor) | Manual port |
| `ActivityManagerService` (`USB_STATE` + kernel UID sync) | Reference patch (`fwb_ActivityManagerService.patch`) | Manual port (check `BroadcastQueue`) | Manual port | Manual port (`BroadcastQueueModernImpl` in A14) | Manual port |
| `AdbService` & `AdbDebuggingManager` | Reference patches | Manual port (wireless ADB added in A11) | Manual port | Manual port | Manual port |
| Settings Hub UI (`RomStealthFragment`) | Verified (Light + Dark) | Auto (verify `SettingsGateway` path) | Auto (check Material 3 / Silk theme attrs) | Auto (check `SettingsGateway` / SPA) | Auto |
| `StealthProfiles.apk` | Verified (`minSdkVersion=29`) | Compatible | Compatible | Compatible (update `FLAG_MUTABLE`/`IMMUTABLE` if rebuilding from source) | Compatible |

## Porting Workflow for a New ROM or Kernel

1. Run `python3 stealthctl.py probe <aosp_root> --kernel-dir <kernel_dir>` to inspect exact target layout and detect `ro.build.selinux=1` leaks.
2. Run `python3 stealthctl.py apply <aosp_root> --profile full --dry-run` to see which hooks match automatically (`DRY_RUN`) and which report `NEEDS_PORT`.
3. Apply the auto-matched modules first with `python3 stealthctl.py apply <aosp_root> --profile full`.
4. For every `[NEEDS_PORT]` item, open the printed reference diff under `kernel/patches/reference-4.4-sdm660/` or `userspace/patches/reference-aosp10/`, port the minimal hook to the target file, and add the new anchor tuple to the corresponding patcher script so future runs remain automatic.
5. Run `python3 stealthctl.py audit <aosp_root>` until all checks report `OK`, build the ROM, then run `verify-device` and `parse-duck` against the live device.
