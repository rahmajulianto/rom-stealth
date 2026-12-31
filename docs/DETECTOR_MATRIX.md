# Detector Verification Matrix

This matrix records the exact detector checks verified live on Xiaomi Redmi Note 7 (`lavender`, serial `ea62716`) running NusantaraProject LTS Android 10 (`v21b` / `v22`, Linux `4.4.247-perf`), along with the module responsible for each check.

## Live Baseline Summary (`v39.3` Final Build — `lavender` `ea62716`, 2026-12-29)

- **Duck Detector (`com.eltavine.duckdetector` `2026.12.29-0dc398fa5e3c`)**: **`0 Danger`, `0 Warning`, `22 Ready`, `0 Pending`, `Overview: Clear`** (`Bootloader: Locked and attested verified` via native AlwaysStrong + shipped `ro.boot.vbmeta.digest`, `Location Risk: No local contract mismatch observed`, `ADB Runtime: Clear`, `ART Runtime: Clear`, `Custom ROM: Clear`, `Kernel Check: Clear`).
- **Play Integrity**: `Device is certified` + `[MEETS_BASIC_INTEGRITY, MEETS_DEVICE_INTEGRITY, MEETS_STRONG_INTEGRITY]` (native `AlwaysStrongEngine` + RKP Manufacturer Auto-Match, zero Zygisk).
- **Banking & Wallet Live Check**:
  - `ShopeePay` (`com.shopeepay.id`): passes phone login to `OtpVerifyActivity` with `0` `error: 90309999` across `default`, `TEST12` (`Mi MIX 3 5G`, `DEEP_NATIVE=1`), and `TERWOK` (`Samsung SM-G9650`).
  - `BRImo` (`id.co.bri.brimo`) & `Livin' by Mandiri` (`id.bmri.livin`): pass Promon SHIELD / DexGuard self-ptrace checks (stock `TracerPid` preserved in `fs/proc/array.c`) with `0` crashes.
  - `GoPay` (`com.gojek.gopay`), `Play Store`, `StealthLocation`, `StealthProfiles`: all running cleanly with `0` `SIGSEGV`.
- **Zero-Real-Location-Leak Live Proof**: With `StealthLocation` active, GMS `FusedLocationProvider` (`fine` & `coarse`) and all `LocationManager` providers (`gps`/`network`/`fused`/`passive`) stay locked onto mock coordinates; user apps see `isFromMockProvider() == false`, `WIFI_SCAN_COUNT=0`, `CELL_ALL_COUNT=0`, `CELL_LOC=null`, `CELL_NEIGHBOR_COUNT=0`, `CELL_REQ_UPDATE_COUNT=0`, `NMEA_COUNT=0`, while `Settings -> Wi-Fi` continues scanning nearby APs normally.

### Historical Baseline (`v24` Unified Target-Hardened Build)

- **VD Infos (`ru.vd171.vdinfos.compat` v2.28, 1119 probes)**:
  - Default Stock profile on `lavender` (`v24`, auto-detected `Redmi Note 7` / `lavender`): dropped from `9` divergences (`v22`) -> `7` (`v23`) -> **`5` divergences** (`446` match), with **`0` divergences across all 13 primary categories** (`Identity` 123, `Fingerprint` 16, `Telephony / RIL` 48, `Network` 53, `Locale / Time` 3, `Boot / Kernel` 48, `Build / ROM` 261, `Hardware` 57, `Display` 3, `Sensors` 2, `Media / DRM` 3, `Storage`, `Process` 15):
    - `prop:enum_vs_getprop`: **`24` missing -> `0` missing (`MATCH`)** (`i_uid = GLOBAL_ROOT_UID` + `SystemProperties::Foreach`).
    - `integrity:rom_identity`: **`LEAK: ro.bootloader=unknown` -> `clean` (`MATCH`)** (`lavender-QKQ1.190910.002`).
    - `integrity:otacerts_signing_key`: **`O=NusantaraLTS, CN=admsoloraya` -> `O=Xiaomi Inc., OU=MIUI, CN=MIUI` (`MATCH`)**.
    - `query:receivers`: **`org.lineageos.settings.doze` -> `0` Lineage receivers**.
    - `id:meid`: dummy all-zero modem MEID (`00000000000000`) normalized to `null` in `TelephonyManager.getMeid()`.
  - Remaining `5` divergences are non-ROM-Stealth boundaries (`3` hardware TEE unlocked Bootloader, `1` API-29 Bionic `statx`/`newfstatat` `nosym`, `1` installed detector package vs SELinux-blocked `pm`).
- **Duck Detector (`com.eltavine.duckdetector`, `2026.12.25-ae243daae307`)**: `22` cards scanned, **`0` software Danger**, **`0` Warning** (note: when a hidden app process like `StealthProfiles` is actively alive in memory, ensure `sys_cfg_ctl sync-kernel` has synced its UID into `g_hidden_appids` for the `getpriority(PRIO_USER)` kernel hook), `8` Clear, `13` Info, and **`1` hardware TEE Danger** (`Bootloader`).
- **Multi-Target Isolation Coverage (`v24` through `v31`)**:
  - All 11 `su` binary paths plus `/proc/stealth_uid_map` blocked in kernel `rom_stealth_is_blocked_name()`, and `stealth_uid_map`/`su` filtered in `fs/readdir.c` (`filldir`, `filldir64`).
  - Kernel per-UID isolation verified live on `ea62716` (`v31`, `UID=10117` via `run-as`): `/proc/sys/kernel/random/boot_id`, `/sys/devices/soc0/serial_number` (decimal `%u`), `/sys/devices/soc0/machine`, `/sys/devices/soc0/soc_id`, `/proc/cpuinfo` (`Hardware`), `uname` / `/proc/version`, `/proc/meminfo`, `/proc/net/arp`, `/proc/stat` `btime`, `/sys/class/net/{wlan0,eth0}/address`, and `SIOCGIFHWADDR`.
  - Framework/JNI isolation (`v28`/`v29`): `MediaDrm` (`deviceUniqueId` + `L1`), `WifiInfo` (`getSSID`/`getBSSID`/`getMacAddress`), `WifiManager.getScanResults`, `TelephonyManager.getAllCellInfo`, `KeyguardManager`, `Sensor.getVendor`, `Build.getRadioVersion`, `Debug.isDebuggerConnected`, `ContentResolver.query` (`com.google.android.gsf.gservices` `android_id`), `AndroidKeyStore`, instant live SSAID, and expanded `/sdcard/` hidden UDID cleanup (`HIDDEN_PATS`).

## Duck Detector 22-Card Matrix

| Card | Observed Status (`v21b`/`v22`) | Observed Verdict / Quick Facts | Responsible ROM Stealth Module(s) | Notes |
| --- | --- | --- | --- | --- |
| ADB Runtime | `CLEAR` | `ADB state consistent` (`ADB: Not observed`, `Contradictions: 0`, `USB: No functions`) | `bionic` (`SystemProperties`), `kernel` (`rom_stealth_maybe_wrap_prop_file` shmem shadow for `system_prop:s0`, `/dev/socket/adbd` block), `services` (`SettingsProvider` null `verifier_verify_adb_installs`, `AMS` `USB_STATE` sanitize) | All 4 read paths (raw `prop_area` mmap, libc, `Settings.Global`, sticky broadcast) return consistent non-ADB state |
| ART Runtime | `CLEAR` | `No ART method-flag or debugger signals` (`Methods: Clean`, `Debugger: Off`) | `kernel` (`net/unix/af_unix.c` `@jdwp-control` block; **stock `TracerPid` preserved in `fs/proc/array.c` since `v39.2`** for Promon SHIELD / DexGuard self-ptrace compatibility) | No runtime ART hooking frameworks injected |
| Custom ROM | `CLEAR` | `No custom ROM signatures` (`ROMs: None`, `Build: None`, `Runtime: None`, `Native: None`) | `bionic` (`ro.nad.*`/`ro.lineage.*`/`ro.du.*` hiding), `servicemanager` (hides `lineage*` services), `kernel` (`fs/open.c` blocks `/system/addon.d`, `security/selinux` hides `lineage_*` & `backuptool`), `device/rom_stealth.mk` (`/metadata`, `/linkerconfig`), stock build props | Requires stock-like `ro.build.*` props and removing `ro.build.selinux=1` |
| Kernel Check | `CLEAR` | `No suspicious kernel markers` (`Identity: Clean`, `Boot: Clean`, `Behavior: OK`) | Stock clean kernel `uname` (no `dirty`/`lineage`/`nad`/`eng` tokens) | Verified via `stealthctl.py verify-device` |
| Play Integrity Fix | `CLEAR` | `No Play Integrity residue surfaced` (`Direct: None`, `Review: None`, `Props: Clean`, `Native: Clean`) | Clean AOSP without hardcoded `PixelPropsUtils` / PIF hooks | Hardcoded ROM spoofers were stripped prior to `v18` |
| Root Managers | `CLEAR` | `No root manager apps` (`Matches: 0`, `Concealed: 0`, `Apps checked: 231`) | `services` (`PackageManagerService` lock-free Hide App List), `kernel` (`rom_stealth_is_hidden_app_inode` for data dirs & sdcard dirs) | Always hides `BAKASU_MANAGER_PKG`; excludes launcher-visible apps from default list |
| SELinux | `CLEAR` | `Enforcing` (`Policy: Strong`, `Context: untrusted_app`) | `kernel` (`security/selinux/ss/services.c` context oracle block, `security/selinux/selinuxfs.c` `avd.seqno = 1U`, `fs/open.c` blocks vendor sepolicy CIL/file_contexts), `init` (no `ro.build.selinux`) | Zero AVC denials; `uid < 10000` unaffected so BakaSU continues operating |
| SU | `CLEAR` | `No root indicators` (`Artifacts: None`, `Daemons: None`, `Context: Normal`, `Processes: 0`) | `kernel` (`fs/open.c`, `fs/stat.c`, `fs/statfs.c` block `/data/adb`, `/sbin/su`, `/system/xbin/su`; `rom_stealth_is_hidden_dirent`) | Covers `openat`, `faccessat`, `fstatat`/`statx`, `readlinkat`, `statfs`/`statfs64`, and `getdents` |
| Dangerous Apps | `INFO` | `Behavior checks incomplete` (`Hits: 0`, `Hidden: 0`, `PM: Full 231`) | `services` (PMS Hide App List), `config/default_hidden_packages.json` | 0 hits, 0 hidden-package anomalies |
| LSPosed | `INFO` | `LSPosed scan has reduced coverage` (`Bridge: Clean`, `Packages: Clean`) | `kernel` (`selinuxfs.c` `avd.seqno = 1U`, `fs/proc/task_mmu.c` & `fs/proc/base.c` VMA hiding) | Cleared `DirtySepolicy 2.2` warning after `avd.seqno` clamp |
| Location Risk | `INFO` | `No local contract mismatch observed` | `framework` (`Location.isFromMockProvider`/`isMock`, `CREATOR.createFromParcel`, `getExtras`), `services` (`LocationManagerService`/`MockLocationProvider` mock flag clearing + realistic GPS `ProviderProperties` + custom test provider filter, `AppOpsService` `OP_MOCK_LOCATION` guard, `SettingsProvider` `mock_location`/`mock_location_app`, PMS/`ComputerEngine` dynamic `ACCESS_MOCK_LOCATION` package hiding) | Covers LocationManager, GMS FusedLocationProvider, Parcel/reflection checks, AppOps, and third-party mock apps |
| Memory | `INFO` | `Memory scan has reduced native coverage` (`Critical: Clean`, `Review: Clean`, `Hooks: Clean`) | `kernel` (`fs/proc/task_mmu.c`, `fs/proc/base.c`) | Hides `libstealth_prop`/`frida`/`lsposed`/`magisk`/`/data/adb` VMAs |
| Mount | `INFO` | `Mount observation coverage is limited` (`Critical: None`, `Review: None`) | Clean non-overlay mount table, `/data/local/tmp` inode normalized to `24` (`fs/stat.c`) | No mount warnings |
| Native Root | `INFO` | `Native root core scan has reduced coverage` (`Flags: None`, `Kernel: Clean`) | `kernel` (`fs/open.c`, `fs/stat.c`, `fs/statfs.c`, `fs/proc/`) | 0 flags |
| Network Risk | `INFO` | `Network context collected` | Standard network stack | Informational only |
| Sui | `INFO` | `Incomplete coverage` (`Critical: N/A`, `Review: N/A`, `Binder: N/A`) | `servicemanager` | No Sui binder exposure |
| System Properties | `INFO` | `System property scan has reduced coverage` (`Critical: None`, `Review: None`, `Boot: Clean`, `Build: Clean`) | `init` (serial-safe `workaround_snet_properties`, no `ro.build.selinux`, non-`unknown` `ro.bootloader`), `bionic` (`SystemProperties` + `Foreach`), `kernel` (`rom_stealth_maybe_wrap_prop_file` with `i_uid = GLOBAL_ROOT_UID` and `i_mode = S_IFREG | 0444`) | Root UID ownership on shmem shadow also resolved VD Infos `prop:enum_vs_getprop` from 24 missing keys to 0 |
| TEE | `INFO` | `Attestation aligned; probe coverage limited` (`Verdict: Aligned`, `Tier: TEE`, `Trust: Google`, `Score: 0`) | Stock hardware Keymaster TEE untouched | Aligned hardware attestation |
| Virtualization | `INFO` | `Virtualization scan has reduced coverage` (`Danger: 0`, `Review: 0`, `Host: 0`) | `kernel` (`fs/stat.c` `/data/local/tmp` inode `24`), clean hardware props | 0 findings |
| Zygisk | `INFO` | `Zygisk result needs more support` (`FD trap: Clean`, `Native: Ready`) | No Zygisk runtime loaded | Clean |
| Zygote heap residue | `INFO` | `Unsupported` | N/A on Android 10 ART | Informational |
| Bootloader | `CLEAR` (`v39.3` with AlwaysStrong) / `DANGER` (stock without keybox) | `Locked and attested verified` (`v39.3` with native AlwaysStrong + exact `ro.boot.vbmeta.digest`) | `AlwaysStrongEngine` + `KeyStore.java` + `init` (`ro.boot.vbmeta.digest`) | Without AlwaysStrong/keybox, hardware TrustZone/TEE reports unlocked `RootOfTrust` (`verifiedBootState=ORANGE`). |

## VD Infos Key Probes

| Probe Group | Observed Status (`v22`) | Responsible Module(s) |
| --- | --- | --- |
| Identity (`Android ID`, `Serial`, `IMEI`, `MEID`, `IMSI`, `ICCID`) | 0 divergences, switches live without reboot | `native/sys_cfg_ctl`, `services/SettingsProvider.java`, `framework/StealthProfileHook.java`, `framework/Build.java`, `framework/TelephonyManager.java`, `framework/Settings.java` |
| Platform signer (`PackageInfo.signatures` for `android`) | 0 divergences (OEM X.509 v3 ECDSA cert matching profile brand) | `framework/ApplicationPackageManager.java`, `framework/StealthProfileHook.java`, `config/oem_signers.json` |
| Build & SystemProperties (`ro.product.*`, `ro.build.*`, `ro.ril.miui.*`) | 0 divergences on same-API profile | `native/libstealth_prop.c`, `bionic/system_properties.cpp`, `framework/SystemProperties.java` |
| System path visibility (`/data/adb`, `/metadata`, `/linkerconfig`, `/system/addon.d`) | 0 divergences | `kernel/fs/open.c`, `kernel/fs/stat.c`, `kernel/fs/statfs.c`, `device/rom_stealth.mk` |
| ADB / USB / Verify apps over USB | 0 divergences | `bionic/system_properties.cpp`, `kernel/mm/rom_stealth_prop.c`, `services/SettingsProvider.java`, `services/ActivityManagerService.java` |
| SoC / Hardware (`sysfs` & `/proc/cpuinfo`) | 0 divergences | `kernel/drivers/base/soc.c`, `kernel/arch/arm64/kernel/cpuinfo.c`, `kernel/mm/rom_stealth_prop.c` |
| Enumerator vs package list | 0 divergences | `services/PackageManagerService.java`, `config/default_hidden_packages.json` |
| Isolated app data per profile | Verified live (fresh `/data/data` onboarding dialog + backup `.tar.gz` + restore + delete) | `native/sys_cfg_ctl`, `app/StealthProfiles` |

## Native Raw `SVC #0` SDK Vectors (v39.3-svc0 Hardening)

| Native Library / SDK | Observed Raw Syscalls / Probes | Kernel-Layer Mitigation (`v39.3-svc0`) |
| --- | --- | --- |
| `libfinitemachines.so` (Zimperium zDefend) | `openat`, `newfstatat`, `mmap`, `inotify_add_watch` (`sub_5b770c`), full `/dev/__properties__` dump (`sub_42f1b0`) | `fs/notify/inotify/inotify_user.c` blocks hidden + SUSFS paths; `mm/rom_stealth_prop.c` shmem-rebuilds `/dev/__properties__/*` trie (strips `ro.nad.*`/`ro.nusantara.*`/`init.svc.sys_cfg_*`, scrubs `persist.sys.boot.reason.history` & ADB/USB props). |
| `libc23e.so` & `libd227.so` (Twin Native RASP) | 415 raw `SVC #0` incl. `getxattr`/`lgetxattr`, `statfs`, `__system_property_foreach`/`find_nth` | `fs/xattr.c` blocks hidden + SUSFS paths (`-ENOENT`) & sanitizes suspicious `security.selinux` labels to `u:object_r:system_file:s0`; `fs/statfs.c` + `/dev/__properties__/*` kernel trie shadow. |
| `libqcyza-sp-311.so` & `libGHDSDFIUPOIFDLS8DSFN23LK.so` (Thales TPC / D1) | `openat`, `newfstatat`, `faccessat`, `opendir`/`readdir`, `__system_property_get` | `fs/open.c`, `fs/stat.c`, `fs/readdir.c` + SUSFS v2.4.0 + BRENE `add_sus_path_loop` + kernel prop trie shadow. |
| `libfacedevice.so` & `libAPSE_LEGACY_8.0.0.so` (Alipay / Zoloz) | `inotify_add_watch` (`sub_a2e0c`), `sysinfo`, `faccessat`, `/proc/self/maps`, `/proc/%d/attr/prev`, `/proc/net/unix`, `/proc/net/tcp*`, `ro.serialno` | `inotify_user.c`, `kernel/sys.c` (`rom_stealth_adjust_sysinfo`), `fs/proc/base.c` (`rom_stealth_sanitize_proc_attr`), `net/unix/af_unix.c`, `net/ipv4/tcp_ipv4.c`, `net/ipv6/tcp_ipv6.c`, expanded `rom_stealth_is_hidden_map_file`, `ro.serialno` fallback to per-UID `soc_serial`. |

## Shopee / ShopeePay & Honeypot Detector v2.6.1 Matrix (v39.4)

| Target / Probe | Mechanism | v39.4 Mitigation |
| --- | --- | --- |
| `libshpssdk.so` / `libshpssdk_bank.so` Widevine | Native NDK `AMediaDrm_getPropertyByteArray("deviceUniqueId")` | `NdkMediaDrm.cpp` hooks `deviceUniqueId` via `prctl(0x53544C54UL)` + SHA-256 bit-identical to Java `MediaDrm`. |
| Shopee `boot_count` / `Phenotype_boot_count` | `Settings.Global` persistent boot counter | Deterministic per-profile value in `StealthProfileHook.filterSettingForCallingUid()` + uncacheable in `SettingsProvider`. |
| Shopee `ro.boot.veritymode` / `ro.secureboot.lockstate` / probe paths | `/dev/__properties__` + VFS scans (`XBackup`, `edxp`, `taichi`, `thanos`, `Download/magisk*`) | Enforced in `mm/rom_stealth_prop.c` (`rs_resolve_prop_override`, `rs_check_kpath_internal`, `rom_stealth_is_hidden_dirent`). |
| Honeypot `[B6]` (`user_prio_consistency` & `live_anchor_prio`) | `getpriority(PRIO_USER)` checking `MediaProvider` & `Launcher3` | `sys_cfg_sync` passes only root/stealth/modding manager UIDs to `set_priority_uid_filter`. |
| Honeypot `[C5]` (`vfs_mount_topology`) | `tmpfs under RO partition: /vendor/dsp/cdsp/fastrpc_shell_3` | `fs/proc_namespace.c` calls `rom_stealth_hide_mount()` in all 6 `show_*`/`susfs_show_*` paths with `fastrpc_shell_3`. |

## Tokopedia & Grab / Credolab / Multi-Profile Hardening Matrix (v39.5 & v39.6)

| Target / Probe | Mechanism | v39.5 / v39.6 Mitigation |
| --- | --- | --- |
| Tokopedia `liboecsec_ov.so` (`sub_a65d8`) | Differential `errno`-oracle (`faccessat`, `mknodat`, `unlinkat` on `path` vs `path + "_bytedance"`) | `fs/namei.c` (`rom_stealth_mknodat` converts `-EEXIST` to `-EACCES` on blocked paths; `rom_stealth_unlinkat` returns `-ENOENT` on blocked/hidden paths). |
| Tokopedia `libbd-install.so` (`X.kHV` / `JNIUtils.getInInfos`) | Filesystem inode fingerprinting across profiles | Deterministic per-UID bijective `rom_stealth_adjust_inode(sb, ino)` across `fs/stat.c`, `fs/readdir.c`, and `fs/proc/task_mmu.c`. |
| Tokopedia PIPO Probe (`X.ezD`) | `WifiManager.getDhcpInfo()`, `PowerProfile.getAveragePower("battery.capacity")`, `BatteryManager.BATTERY_PROPERTY_CHARGE_COUNTER` | Per-profile `getSpoofedDhcpInfo`, `getSpoofedBatteryCapacityMah`, and `adjustBatteryChargeCounter` in `StealthProfileHook.java` + framework hooks. |
| Grab `libpsec.so` (`0x289c94`..`0x289ecc`, `sysfs`) | Hardware eMMC/SD CID (`/sys/class/block/mmcblk*/device/cid`) & `/sys/class/block/loop*/loop/backing_file` | `drivers/mmc/core/{mmc,sd}.c` (`rom_stealth_get_mmc_cid`) per-UID 128-bit CID + `drivers/block/loop.c` (`rom_stealth_loop_backing`) filtering `/data/adb`, `magisk`, `kernelsu`, `bakasu`, `apatch`, `modules`, `stealth`. |
| Cross-Profile Residue & Cloud Restore (Grab / Credolab / Tokopedia) | `AccountManager.getUserData`/`setUserData`, cross-app `ContentProvider` queries/calls, Google Auto Backup (`AppBackupUtils`), `/sdcard/Android/{media,obb}` & public storage leftovers | Per-profile `namespaceAccountKey`, `shouldBlockCrossAppProvider`, `AppBackupUtils` exclusion for `rom_stealth_ssaid_*` packages, and `sys_cfg_ctl` full swap (`ext_media`/`ext_obb`) + `deep-clean`. |


## v39.9 Live Verification — Duck Detector `2026.12.30-2c38fc8b342b (Build 1310)` + FinaSU v2.2.3

Verified live on Redmi Note 7 (`lavender`, Android 10 API 29, Linux `4.4.302-perf #27`, `Enforcing`, FinaSU `v2.2.3-a10 (33475-7)` with **Built-in FolkZygisk Injected** + **Built-in Sui 13.5.4.3** + **SUSFS v2.4.0** + **BRENE**):

- **Overall Status:** `CLEAR (OK)` — **`0 Danger`, `0 Warning`, `22 Ready`, `0 Pending`** (`Overview: Clear`).
- **SELinux (Netlink socket context oracle, `app_zygote attr/current`, `ksu_types` A/B timing, and 45-query DirtySepolicy 2.2):** `CLEAR` (constant-time post-lookup `adbroot` rejection + dynamic `policydb` perm bit masking on `< 4.17`).
- **Bootloader / Widevine DRM:** `CLEAR` (Java `MediaDrm` & NDK `AMediaDrm` `securityLevel` parity restored).
- **LSPosed / Native Root / System Properties / Memory / Zygisk / Sui:** `0 Danger`, `0 Warning` (`Shell tmp inode=24/100`, `persist.sys.usb.config=mtp` across Reflection/getprop/libc, PID 1 `zygisk*` `TracerPid` masked, WebView 159 16KB-ELF alignment tail handled cleanly).


## v40.0 Live Verification (FinaSU v2.2.3 + SUSFS v2.4.0 Deduplication & RFC 5280 Hardening)

Verified live on Redmi Note 7 (`lavender`, Android 10 API 29, Linux `4.4.302-perf #28`, `Enforcing`, FinaSU `v2.2.3-a10`, SUSFS `v2.4.0`, BRENE):

- **Duck Detector `2026.12.30-2c38fc8b342b (1310)`:** **`0 Danger`, `0 Warning`, `22 Ready`, `0 Pending`** (`Overview: Clear`, scanned `2026-12-31 12:50:27`, total time `24s`).
- **Kernel Deduplication Verified:** Single-owner inline SUSFS AVC log spoofing (FinaSU `slow_avc_audit` kprobe skipped), `sus_kstat` precedence across `fs/stat.c` + `fs/readdir.c` + `fs/proc/task_mmu.c`, symmetric `getpriority`/`setpriority` PRIO_USER filtering, and synchronized `uname(2)` / `/proc/version`.
- **AlwaysStrong RFC 5280 Hardening:** Enforced leaf `notBefore`/`notAfter` validity window clamping against issuer CA and added `AuthorityKeyIdentifier` (`OID 2.5.29.35`) derived from issuer `SubjectKeyIdentifier` (`OID 2.5.29.14`).
