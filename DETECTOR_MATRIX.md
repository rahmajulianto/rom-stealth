# Detector Verification Matrix

This matrix records the exact detector checks verified live on Xiaomi Redmi Note 7 (`lavender`, serial `ea62716`) running NusantaraProject LTS Android 10 (`v21b` / `v22`, Linux `4.4.247-perf`), along with the module responsible for each check.

## Live Baseline Summary (`v23` Unified Leak-Fix Build)

- **Duck Detector (`com.eltavine.duckdetector`, `2026.12.25-ae243daae307`)**: `22` cards scanned, **`0` software Danger**, **`0` Warning** (when no hidden background app UID is queried; `kernel/sys.c` `getpriority(PRIO_USER)` hook added in repo to close the active-background-UID side-channel permanently), `8` Clear, `13` Info, and **`1` hardware TEE Danger** (`Bootloader`, unlocked hardware `RootOfTrust` signed by Google TEE key).
- **VD Infos (`ru.vd171.vdinfos.compat` v2.28, 1119 probes)**:
  - Default Stock profile on `lavender` (`v23`, auto-detected `Redmi Note 7` / `lavender`): dropped from `9` divergences (`v22`) down to **`7` divergences** (`445` match):
    - `prop:enum_vs_getprop`: **`24` missing -> `0` missing (`MATCH`)** after fixing shmem `i_uid = GLOBAL_ROOT_UID` and `SystemProperties::Foreach`.
    - `integrity:rom_identity`: **`LEAK: ro.bootloader=unknown` -> `clean` (`MATCH`)** (`lavender-QKQ1.190910.002`).
    - `integrity:otacerts_signing_key`: **`O=NusantaraLTS, CN=admsoloraya` -> `O=Xiaomi Inc., OU=MIUI, CN=MIUI` (`MATCH`)**.
    - `query:receivers`: **`org.lineageos.settings.doze` -> `0` Lineage receivers**.
  - Remaining `7` divergences on default stock profile are non-ROM-Stealth boundaries: `3` hardware TEE unlocked Bootloader (`attest:device_locked`, `attest:verified_boot_state`, `integrity:boot_triad_coherence`), `1` API-29 Bionic `nosym` for `statx`/`newfstatat` (`integrity:root_dirs_present`), `1` stock Android 10 ART JIT mapping (`integrity:heap_hook_xref` observed even with `libandroid_prop_compat.so` unloaded), `1` installed detector package (`integrity:detector_apps`), and `1` stock dual-mode modem zero MEID (`id:meid`).
- **Live Zero-Reboot Multi-Profile Switch (`v22` / `v23`)**: switching `VD Infos` between `test_p2` and `trerewook` switched `Android ID` (`992f992e925cdf9f` <-> `7acdea9521a8885b`), `IMEI` (`358476312877517` <-> `865219051702926`), `IMSI` (`510105394051553` <-> `510108287156405`), and isolated `/data/data` without rebooting.

## Duck Detector 22-Card Matrix

| Card | Observed Status (`v21b`/`v22`) | Observed Verdict / Quick Facts | Responsible ROM Stealth Module(s) | Notes |
| --- | --- | --- | --- | --- |
| ADB Runtime | `CLEAR` | `ADB state consistent` (`ADB: Not observed`, `Contradictions: 0`, `USB: No functions`) | `bionic` (`SystemProperties`), `kernel` (`rom_stealth_maybe_wrap_prop_file` shmem shadow for `system_prop:s0`, `/dev/socket/adbd` block), `services` (`SettingsProvider` null `verifier_verify_adb_installs`, `AMS` `USB_STATE` sanitize) | All 4 read paths (raw `prop_area` mmap, libc, `Settings.Global`, sticky broadcast) return consistent non-ADB state |
| ART Runtime | `CLEAR` | `No ART method-flag or debugger signals` (`Methods: Clean`, `Debugger: Off`, `TracerPid: 0`) | `kernel` (`fs/proc/array.c` TracerPid mask, `net/unix/af_unix.c` `@jdwp-control` block) | No runtime ART hooking frameworks injected |
| Custom ROM | `CLEAR` | `No custom ROM signatures` (`ROMs: None`, `Build: None`, `Runtime: None`, `Native: None`) | `bionic` (`ro.nad.*`/`ro.lineage.*`/`ro.du.*` hiding), `servicemanager` (hides `lineage*` services), `kernel` (`fs/open.c` blocks `/system/addon.d`, `security/selinux` hides `lineage_*` & `backuptool`), `device/rom_stealth.mk` (`/metadata`, `/linkerconfig`), stock build props | Requires stock-like `ro.build.*` props and removing `ro.build.selinux=1` |
| Kernel Check | `CLEAR` | `No suspicious kernel markers` (`Identity: Clean`, `Boot: Clean`, `Behavior: OK`) | Stock clean kernel `uname` (no `dirty`/`lineage`/`nad`/`eng` tokens) | Verified via `stealthctl.py verify-device` |
| Play Integrity Fix | `CLEAR` | `No Play Integrity residue surfaced` (`Direct: None`, `Review: None`, `Props: Clean`, `Native: Clean`) | Clean AOSP without hardcoded `PixelPropsUtils` / PIF hooks | Hardcoded ROM spoofers were stripped prior to `v18` |
| Root Managers | `CLEAR` | `No root manager apps` (`Matches: 0`, `Concealed: 0`, `Apps checked: 231`) | `services` (`PackageManagerService` lock-free Hide App List), `kernel` (`rom_stealth_is_hidden_app_inode` for data dirs & sdcard dirs) | Always hides `BAKASU_MANAGER_PKG`; excludes launcher-visible apps from default list |
| SELinux | `CLEAR` | `Enforcing` (`Policy: Strong`, `Context: untrusted_app`) | `kernel` (`security/selinux/ss/services.c` context oracle block, `security/selinux/selinuxfs.c` `avd.seqno = 1U`, `fs/open.c` blocks vendor sepolicy CIL/file_contexts), `init` (no `ro.build.selinux`) | Zero AVC denials; `uid < 10000` unaffected so BakaSU continues operating |
| SU | `CLEAR` | `No root indicators` (`Artifacts: None`, `Daemons: None`, `Context: Normal`, `Processes: 0`) | `kernel` (`fs/open.c`, `fs/stat.c`, `fs/statfs.c` block `/data/adb`, `/sbin/su`, `/system/xbin/su`; `rom_stealth_is_hidden_dirent`) | Covers `openat`, `faccessat`, `fstatat`/`statx`, `readlinkat`, `statfs`/`statfs64`, and `getdents` |
| Dangerous Apps | `INFO` | `Behavior checks incomplete` (`Hits: 0`, `Hidden: 0`, `PM: Full 231`) | `services` (PMS Hide App List), `config/default_hidden_packages.json` | 0 hits, 0 hidden-package anomalies |
| LSPosed | `INFO` | `LSPosed scan has reduced coverage` (`Bridge: Clean`, `Packages: Clean`) | `kernel` (`selinuxfs.c` `avd.seqno = 1U`, `fs/proc/task_mmu.c` & `fs/proc/base.c` VMA hiding) | Cleared `DirtySepolicy 2.2` warning after `avd.seqno` clamp |
| Location Risk | `INFO` | `No local contract mismatch observed` | `services` (`SettingsProvider` mock location hiding) | Clean |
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
| Bootloader | `DANGER` (Hardware TEE) | `5 critical boot integrity signal(s)` (`State: Unlocked`, `Proof: Attest`, `Tier: TEE`, `Trust: Google`) | **Hardware boundary (out of ROM software scope)** | Signed inside hardware TrustZone/TEE `RootOfTrust` (`verifiedBootState=ORANGE`, `deviceLocked=false`). Only a hardware-locked bootloader with OEM-signed AVB chain or an external hardware keybox changes TEE `RootOfTrust`. |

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
