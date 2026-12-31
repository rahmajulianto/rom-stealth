<div align="center">


> **Latest Release (v40.0, 2026-12-31):** Complete **FinaSU v2.2.3 + SUSFS v2.4.0 + ROM Stealth Deduplication** (`avc_spoof` kprobe delegation, `sus_kstat` inode precedence across `stat`/`readdir`/`maps`, `setpriority`/`getpriority` symmetry, `/proc/version` SUSFS uname alignment), **AlwaysStrong RFC 5280 Hardening**, and **ArrowOS-HK UI Redesign**, verified live on `lavender` (Android 10, Linux `4.4.302-perf #28`) with **Duck Detector `2026.12.30 (Build 1310)` -> `0 Danger, 0 Warning, 22 Ready (Overview: Clear)`**.
<img src="assets/banner.jpg" alt="ROM Stealth" width="100%" />

# ROM Stealth

**Per-app multi-profile isolation and OS-level privacy stack for AOSP**

[![Android](https://img.shields.io/badge/Android-10%20to%2014%2B-3DDC84?style=flat-square&logo=android&logoColor=white)](docs/COMPATIBILITY.md)
[![Linux Kernel](https://img.shields.io/badge/Linux%20Kernel-4.4%20to%206.1%2B-FCC624?style=flat-square&logo=linux&logoColor=black)](docs/KERNEL_GUIDE.md)
[![Audit](https://img.shields.io/badge/stealthctl%20audit-80%2F80%20passed-22C55E?style=flat-square)](#quickstart)
[![Tests](https://img.shields.io/badge/unit%20tests-21%2F21%20passing-22C55E?style=flat-square)](#testing)
[![License](https://img.shields.io/badge/License-Apache%202.0-64748B?style=flat-square)](LICENSE)

[Features](#what-it-does) • [Live Proof](#live-proof) • [Quickstart](#quickstart) • [Porting ke ROM HP Lain (ID)](docs/PORTING_OTHER_ROM.md) • [Kernel Guide (ID)](docs/KERNEL_GUIDE.md) • [Compatibility](docs/COMPATIBILITY.md) • [Changelog](CHANGELOG.md)

</div>

---

## Why ROM Stealth

Most privacy patches break on every ROM port because they hardcode device names, depend on a specific root solution, or only hook Java while leaving raw syscalls and `/proc` wide open.

**ROM Stealth** solves this as one modular, version-adaptive repo:

- **Zero hardcoded devices:** reads real host hardware dynamically (`Build.*`, `ro.board.platform`, `/proc/cpuinfo`) so stock profiles always match the actual phone.
- **Root-agnostic:** zero `#ifdef CONFIG_KSU` coupling. Works identically on non-rooted, BakaSU, KernelSU, and APatch kernels.
- **Full-stack consistency:** keeps Kernel VFS/procfs/sysfs, Bionic `prop_area` mmap, Java Framework, System Services, and `/data/data` containers aligned per UID.
- **Safe multi-version porting:** `stealthctl.py` probes your AOSP/kernel tree, applies matching anchors automatically, and flags diverging hooks as `[NEEDS_PORT]` with exact reference diffs.

---

## What It Does

| Layer | Capabilities |
| --- | --- |
| **Kernel (`4.4` to `6.12+`)** | Per-UID `/proc/sys/kernel/random/boot_id`, `/sys/devices/soc0/{serial_number,machine,soc_id}`, `/proc/cpuinfo`, `/proc/meminfo` RAM scaling, `user_statfs` storage capacity & `f_fsid` isolation (`STORAGE_GB`, `div64_u64`), `/proc/uptime` & `/proc/stat` `btime` + `prctl(0x53544C52U)` uptime bridge, `wlan0`/`eth0` MAC (`net-sysfs`, `SIOCGIFHWADDR`, and `rtnetlink` `IFLA_ADDRESS`/`IFLA_PERM_ADDRESS`), `/proc/net/arp`, VFS blocking of flash CID/serial, `/proc/partitions`, `/proc/bus/input/devices`, battery wear/cycles, and `midr_el1` for enrolled UIDs, dynamic version-matching `uname`/`/proc/version`, `getdents`/`stat`/`open` hiding (`int` and Linux `6.1+` `bool` `filldir`/`filldir64`), kernel VFS public `/sdcard/` isolation (`iso_storage`), SELinux type oracle & `avd.seqno=1`, universal read-only `S_PRIVATE` shmem shadows for ALL `/dev/__properties__/*` tries AND `build.prop`, plus `prctl(0x53544C51U)` for 0 ms Bionic `.stealth_sprop` discovery, `fs/namei.c` `mknodat`/`unlinkat` differential errno-oracle hardening, deterministic per-UID bijective inode isolation (`fs/stat.c`, `fs/readdir.c`, `fs/proc/task_mmu.c`), per-UID 128-bit eMMC/SD CID isolation (`drivers/mmc/core/{mmc,sd}.c`), and `/sys/class/block/loop*/loop/backing_file` sanitization (`drivers/block/loop.c`). |
| **Userspace, Google & Mock Location (`A10` to `A14+`)** | Rootless SELinux domain `u:r:sys_cfg_sync:s0` (`sepolicy/private/`), rootless `/data/misc/stealth_profiles` store, zero-inline-hook Bionic/JNI `SystemProperties` (`__bionic_set_process_prop_overrides` + caller-aware `ro.board.platform` + `prctl(0x53544C53U/54U)` for `isolatedProcess`), aligned `CLOCK_BOOTTIME` (`android_os_SystemClock.cpp`, `AlarmManager` & `Location` compensation), `Settings` (`Secure`/`System`/`Global`), `TelephonyManager` (`IMEI`/`DeviceId`/`ICCID`/`IMSI`/`Line1Number` + cell geolocation isolation across `getAllCellInfo`, `getCellLocation`, `getNeighboringCellInfo`, `requestCellInfoUpdate`) & `TelephonyRegistry`, `BluetoothAdapter` (A10–12 + Mainline APEX reflection), `PackageInfo` per-profile install/update timestamps, strict third-party app & foreign-account isolation (`STRICT_APPLIST`, keeps system & GMS), live SSAID in `SettingsProvider`, per-profile Google isolation (GAID, App Set ID SafeParcel, organic Play Install Referrer, GSF `android_id`, Widevine `deviceUniqueId`, `AccountManager`, optional Custom Tabs, Keystore 1.0 + Keystore 2.0 SQLite, `STORAGE_ISOLATION`, `WifiManager.getDhcpInfo`, `PowerProfile`/`BatteryManager` capacity alignment, `AccountManager` `getUserData`/`setUserData` per-profile key namespacing, cross-app `ContentResolver` isolation, `AppBackupUtils` Auto Backup exclusion, and complete `sys_cfg_ctl` `ext_media`/`ext_obb`/`deep-clean` swap), zero-real-location-leak Mock Location stack (`Location`, `LocationManagerService`/`MockLocationProvider` passive GMS FLP override, `GnssLocationProvider` raw GNSS/NMEA/SvStatus/Measurements/Navigation/Batch suppression, `AppOpsService`, dynamic `ACCESS_MOCK_LOCATION` hiding), `WifiInfo`/`WifiManager`/`WifiScanner` (blocks user-app/GMS/IZat scans during mock while keeping Settings Wi-Fi UI & `ScanRequestProxy` working), OEM X.509 signers, PMS/`ComputerEngine` Hide AppList + `getpriority` guard. |
| **Multi-Profile App & UI** | Source-built `StealthProfiles` priv-app with non-destructive `/data/data` + `AndroidKeyStore` profile switching, `.tar.gz` backup/restore, 5,284-device preset DB, and Material You Light/Dark `RomStealthFragment` inside Settings. |

---


## Stack Compatibility Matrix (FinaSU, BRENE, Treat-Wheel-Zygisk)

| Stack / Module | Status with `rom-stealth` | Technical Reason |
| --- | --- | --- |
| **`LyraVoid/FinaSU` (kernel + Built-in FolkZygisk + Built-in Sui)** | **COMPATIBLE (Recommended)** | Deduplicated in v40.0+: `rom-stealth` handles VFS/SUSFS/props/uptime/hide-applist while FinaSU provides kernel SU + FolkZygisk. Keep FinaSU `mount_view_filter`, `uts_view`, and `adb_root` disabled; `avc_spoof` kprobe auto-skips under `CONFIG_KSU_SUSFS`. |
| **`rrr333nnn333/BRENE` (standalone KSU module zip)** | **REDUNDANT / DO NOT STACK** | `rom-stealth` already bundles BRENE's `susfs` binary (`/system/bin/sys_fs_ctl`) and native rules inside `sys_cfg_sync`. Installing standalone BRENE overwrites `set_priority_uid_filter`, double-spoofs props/uname, and duplicates `sus_path` loops. |
| **`PerformanC/Treat-Wheel-Zygisk`** | **HARD CONFLICT with FinaSU** | Designed specifically for ReZygisk (`PerformanC` stack). Stacking it on top of FinaSU's Built-in FolkZygisk causes double Zygote ptrace/specialization and mount-unmount races (random app crashes and broken split-APK mounts). Use ONLY one Zygisk implementation. |

## Live Proof

Measured live on Redmi Note 7 (`lavender`, Linux `4.4.247-perf`, Android 10 `v31`) comparing host `adb shell` against an enrolled `untrusted_app` (`UID=10117`) in both **Stock Isolated** and **Spoofed (8 GB)** modes:

| Surface | Host (`shell`) | Stock Isolated (`UID=10117`) | Spoofed `8 GB` (`UID=10117`) |
| --- | --- | --- | --- |
| `uname -a` | `4.4.247-perf #4 SMP ...` | `4.4.192-perf-g8a1b2c3 #1 SMP ...` | `4.4.192-perf-g8a1b2c3 #1 SMP ...` |
| `/proc/stealth_uid_map` | visible to root | `ENOENT` + hidden in `getdents64` | `ENOENT` + hidden in `getdents64` |
| `/sys/devices/soc0/serial_number` | `682150848` | `1235745551` | `1235745551` |
| `/proc/sys/kernel/random/boot_id` | `a4c6b042-...` | `6ad6fa4c-2b60-407a-8683-0af85618f24a` | `6ad6fa4c-2b60-407a-8683-0af85618f24a` |
| `/sys/devices/soc0/machine` & `soc_id` | `SDM660` / `317` | `SDM660` / `317` | `LAHAINA` / `415` |
| `/proc/meminfo` (`MemTotal`) | `3820496 kB` | `3820496 kB` | `8388608 kB` (`8.0 GB`) |

See [docs/DETECTOR_MATRIX.md](docs/DETECTOR_MATRIX.md) for the full VD Infos & Duck Detector 22-card verification table.

---

## Quickstart

### 1. Probe & preview your AOSP tree

```bash
git clone https://github.com/rahmajulianto/rom-stealth.git
python3 rom-stealth/stealthctl.py probe /path/to/aosp --kernel-dir kernel/xiaomi/sdm660
python3 rom-stealth/stealthctl.py apply /path/to/aosp --profile full --dry-run
```

Profiles in `config/profiles.json`: `full` | `kernel-only` | `userspace-only` | `no-ui` | `duck-zero` (or pick modules via `--only kernel,bionic,init`).

### 2. Apply, wire makefile & audit

```bash
python3 rom-stealth/stealthctl.py apply /path/to/aosp --profile full
python3 rom-stealth/stealthctl.py audit /path/to/aosp --kernel-dir kernel/xiaomi/sdm660
```

Add one line to your device/vendor product makefile and one line to your `BoardConfig.mk`:

```makefile
# device.mk / product makefile:
$(call inherit-product, external/rom-stealth/device/rom_stealth.mk)

# BoardConfig.mk (rootless SELinux policy + rootfs folders; Kati-safe on A10-A14+):
-include external/rom-stealth/device/BoardConfigStealth.mk
```

### 3. Build & verify on device

```bash
source build/envsetup.sh && lunch <target>
mka bootimage framework services SettingsProvider Settings StealthProfiles \
    libandroid_prop_compat sys_cfg_ctl sys_cfg_sync servicemanager init_second_stage

python3 rom-stealth/stealthctl.py verify-device --serial <adb_serial>
```

> Mau port seluruh stack (Kernel + `NonGKI_Kernel_Build_2nd` SUSFS + Bionic v39.3 + Native HMA + AlwaysStrong + Zero-Real-Location-Leak + Device/Vendor) ke **ROM dan HP lain**? Ikuti panduan lengkap langkah demi langkah di **[docs/PORTING_OTHER_ROM.md](docs/PORTING_OTHER_ROM.md)** dan **[docs/KERNEL_GUIDE.md](docs/KERNEL_GUIDE.md)**.

---

## Documentation & Reference

<details>
<summary><strong>Repository Layout</strong></summary>

| Path | Description |
| --- | --- |
| `stealthctl.py` / `tools_common.py` | CLI (`probe`, `apply`, `audit`, `verify-device`, `parse-duck`, `gen-otacerts`) and tree detector |
| `kernel/common/` | `rom_stealth.h` and `mm/rom_stealth_prop.c` (`strsep` parser, `LINUX_VERSION_CODE` guards) |
| `kernel/hooks/kernel_patcher.py` | Version-adaptive kernel patcher covering 22 hook sites |
| `kernel/patches/reference-4.4-sdm660/` | 23 verified unified diffs exported from the `v31` kernel build |
| `userspace/` | Patchers for `bionic`, `init`, `servicemanager`, `framework`, `services`, `settings_ui`, plus AOSP 10 diffs |
| `native/` | `libstealth_prop.c`, `sys_cfg_ctl`, `sys_cfg_sync`, `init.sys_cfg.rc`, `stealth_devices.db` |
| `app/StealthProfiles/` | Source-built priv-app (`BUILD_PACKAGE`, multi-profile UI, `.tar.gz` backup/restore) |
| `config/` | `profiles.json`, `default_hidden_packages.json`, `oem_signers.json` |
| `device/rom_stealth.mk` | Drop-in product makefile |
| `docs/` | [PORTING_OTHER_ROM.md](docs/PORTING_OTHER_ROM.md), [KERNEL_GUIDE.md](docs/KERNEL_GUIDE.md), [COMPATIBILITY.md](docs/COMPATIBILITY.md), [DETECTOR_MATRIX.md](docs/DETECTOR_MATRIX.md) |
| `tests/test_rom_stealth.py` | Unit tests for multi-kernel/multi-Android synthetic patching, idempotency, and report parsing |

</details>

<details>
<summary><strong>Design Invariants (Enforced by Unit Tests)</strong></summary>

1. **Zero hardcoded device identity:** `sys_cfg_ctl`, `StealthProfiles`, `StealthProfileHook.java`, and `stealth_devices.db` line 1 (`AUTO`) read the real host device dynamically.
2. **Untouched Bionic thin wrappers:** All native property filtering lives in `system_properties.cpp` so `libandroid_prop_compat` can decode the 4-instruction ARM64 stubs cleanly.
3. **Root-owned `prop_area` shmem shadow:** `rom_stealth_maybe_wrap_prop_file()` sets `i_uid = GLOBAL_ROOT_UID` and `i_mode = S_IFREG | 0444` so Bionic `prop_area::map_fd_ro()` never rejects the shadow fd.
4. **Portable kernel parsing:** `stealth_uid_map_write()` uses `strsep()` + `kstrtou32()`/`kstrtou64()` instead of `%[^|]` in `sscanf` (unsupported by Linux 4.4 `vsscanf()`).
5. **Serial-safe `init`:** `workaround_snet_properties()` never writes `ro.build.selinux` and only updates props whose current value differs.
6. **Complete PMS filtering:** Hidden packages are filtered in both `filterAppAccessLPr` and `applyPostResolutionFilter`.
7. **Live RAM + XML SSAID sync:** Switching profiles updates `SETTINGS_TYPE_SSAID` in memory immediately without rebooting.

</details>

<details>
<summary><strong>Optional: Generate Clean OEM otacerts.zip</strong></summary>

```bash
python3 rom-stealth/stealthctl.py gen-otacerts out/otacerts.zip --oem xiaomi
```

Supported OEM keys (`config/oem_signers.json`): `xiaomi`, `samsung`, `oppo`, `realme`, `oneplus`, `vivo`, `huawei`, `sony`, `motorola`, `asus`, `google`.

</details>

---

## Testing

```bash
python3 -m unittest discover -s tests -v
```


## FinaSU v2.2.3 vs SUSFS v2.4.0 vs ROM Stealth Feature Ownership (v40.0)

To eliminate double-hooking, kprobe overhead, and stat/readdir/maps drift when running FinaSU v2.2.3 alongside SUSFS v2.4.0 and ROM Stealth, each overlapping domain has a single verified owner:

| Domain | Active Owner | Recommended Toggle / Behavior |
| --- | --- | --- |
| SELinux AVC Log Spoofing | **SUSFS inline** (`enable_avc_log_spoofing=1` in `security/selinux/avc.c`) | FinaSU `avc_spoof.c` automatically skips registering the duplicate `slow_avc_audit` kprobe when `CONFIG_KSU_SUSFS` is enabled, keeping `KSU_FEATURE_AVC_SPOOF` registered for FinaSU Manager compatibility. |
| Path Hiding | **SUSFS** (global root/recovery/adb/sepolicy paths) + **ROM Stealth** (per-UID app isolation, `mknodat`/`unlinkat` oracle, `/proc/gpuinfo`) | FinaSU `path_hide.c` auto-compiles out under `CONFIG_KSU_SUSFS_SUS_PATH`; zero overlap. |
| Mount Hiding | **SUSFS** (`hide_sus_mnts_for_non_su_procs=1`) + **ROM Stealth** (`fs/proc_namespace.c`) | Keep FinaSU `mount_view_filter` OFF by default to avoid double mount filtering. |
| Inode & Stat Consistency | **SUSFS `sus_kstat`** takes precedence over **ROM Stealth `rom_stealth_adjust_inode()`** | Enforced consistently across `fs/stat.c`, `fs/readdir.c` (`filldir`/`filldir64`), and `fs/proc/task_mmu.c` (`show_map_vma`). |
| Priority UID Filtering | **SUSFS `priority_uid_filter`** (root/stealth managers) + **ROM Stealth** (`strict_applist`/`hide_applist`) | Enforced symmetrically in both `getpriority(PRIO_USER)` and `setpriority(PRIO_USER)` (`kernel/sys.c`). |
| Uname & `/proc/version` | **SUSFS `susfs_spoof_uname`** + **ROM Stealth dirty-token sanitizer** | Both `newuname()` and `/proc/version` (`fs/proc/version.c`) read the same SUSFS-adjusted UTS buffer before sanitizing build tokens. Keep FinaSU `uts_view` OFF by default. |
| SELinux Policy Hiding | **Complementary: FinaSU `selinux_hide` + ROM Stealth** | Keep both ON: FinaSU hides live KSU types via `backup_policydb` (`execmem`/`execmod` mask + constant-time `adbroot` rejection), while ROM Stealth sanitizes custom-ROM types (`services.c`) and `/proc/<pid>/attr/*`. |
| ADB & Developer Options | **ROM Stealth** (`Auto ADB & Auto-Approve`, `Hide Developer Options & ADB`) | Keep FinaSU `adb_root=0` (OFF) so `ro.adb.secure=1` and stock ADB posture remain intact. |
| Zygisk / Sui / Umount / NetIsolate | **FinaSU v2.2.3** (`Built-in FolkZygisk`, `Built-in Sui`, `kernel_umount`, `netisolate`) | Zero overlap with ROM Stealth; PID 1 `zygisk*` `TracerPid` masked selectively in `fs/proc/array.c`. |
