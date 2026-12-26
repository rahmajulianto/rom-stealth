<p align="center">
  <img src="assets/banner.jpg" alt="ROM Stealth - Unified Kernel and Userspace Privacy Framework for AOSP" width="100%" />
</p>

# ROM Stealth

Unified, device-agnostic, version-adaptive privacy and per-app multi-profile framework for AOSP and custom Android ROM builds.

ROM Stealth auto-detects the host device identity at runtime (`Build.MODEL`, `Build.DEVICE`, `Build.MANUFACTURER`, `ro.board.platform`, `/proc/cpuinfo`) and adapts to the target AOSP tree (`Android 10` to `14+`) and Linux kernel (`4.4` to `6.1+`) with zero device-specific hardcoding. Instead of re-debugging patches on every ROM port, `stealthctl.py` probes the source tree, applies matching anchor variants, flags exact hooks requiring manual porting (`NEEDS_PORT`) with reference diffs, audits all markers, generates OEM-coherent OTA certificates, and verifies live devices over ADB.

## Architecture

```
                         +----------------------------------+
                         |        stealthctl.py CLI         |
                         | probe | apply | audit | verify   |
                         +-----------------+----------------+
                                           |
        +----------------------------------+----------------------------------+
        |                                  |                                  |
        v                                  v                                  v
+---------------+                 +-----------------+                +----------------+
| Kernel Layer  |                 | Userspace Layer |                | Native & Apps  |
+---------------+                 +-----------------+                +----------------+
| rom_stealth.h |                 | Bionic sysprop  |                | libstealth_prop|
| rom_stealth_  |  prctl/procfs   | Init snet-safe  |   Settings     | sys_cfg_ctl    |
| prop.c (shmem)| <-------------> | ServiceManager  | <------------> | sys_cfg_sync   |
| SELinux hooks |                 | Framework hooks |   provider     | StealthProfiles|
| VFS/proc/SoC  |                 | PMS/AMS/AdbSvc  |                | Settings Hub UI|
+---------------+                 +-----------------+                +----------------+
```

## Repository Layout

| Path | Role |
| --- | --- |
| `stealthctl.py` | Main CLI for probing, patching, auditing, report parsing, and live device checks |
| `tools_common.py` | Environment detection (`PLATFORM_SDK_VERSION`, kernel `Makefile` parser, anchor patcher) |
| `config/profiles.json` | Named installation profiles (`full`, `kernel-only`, `userspace-only`, `no-ui`, `duck-zero`) |
| `config/default_hidden_packages.json` | Single source of truth for default package filtering (excludes launcher-visible apps) |
| `config/oem_signers.json` | OEM X.509 v3 ECDSA platform signer table used by `StealthProfileHook.java` |
| `device/rom_stealth.mk` | Drop-in product makefile to pull native tools, init script, permissions, and `StealthProfiles` |
| `kernel/common/` | Kernel core (`include/linux/rom_stealth.h`, `mm/rom_stealth_prop.c`) with `LINUX_VERSION_CODE` guards |
| `kernel/hooks/kernel_patcher.py` | Version-adaptive kernel patcher (independent of `CONFIG_KSU`) |
| `kernel/patches/reference-4.4-sdm660/` | Exact reference unified diffs captured from the verified `lavender` 4.4 build |
| `userspace/bionic/` | Bionic `SystemProperties` patcher (preserves thin ARM64 wrapper stubs in `system_property_api.cpp`) |
| `userspace/init/` | Serial-safe `workaround_snet_properties()` hardening without `ro.build.selinux` injection |
| `userspace/servicemanager/` | Hides `lineage*` binder services for user apps (handles Android 10 C and Android 11+ C++) |
| `userspace/framework/` | `RomStealth.java`, `StealthProfileHook.java`, and framework hook installer |
| `userspace/services/` | `SettingsProvider` (live zero-reboot SSAID), PMS/ComputerEngine, AMS, Accessibility, AdbService |
| `userspace/settings_ui/` | Material You Olive-Sage (Light and Dark) `RomStealthFragment` and bottom-sheet app picker |
| `userspace/patches/reference-aosp10/` | 16 reference unified diffs captured from verified AOSP 10 `v22` |
| `native/` | `libandroid_prop_compat` (`libstealth_prop.c`), `sys_cfg_ctl`, `sys_cfg_sync`, `init.sys_cfg.rc`, `stealth_devices.db` |
| `app/StealthProfiles/` | Source-built platform priv-app (`BUILD_PACKAGE`, dynamic host-device auto-detect, Backup/Restore `.tar.gz`) |
| `tests/` | Unit tests for report parsing, synthetic multi-kernel/multi-Android patching, and idempotency |
| `KERNEL_GUIDE.md` | Step-by-step Indonesian guide for applying, porting, building, flashing, and live-verifying kernel hooks |
| `CHANGELOG.md` | Chronological release and commit history (`v22` through `v31`) with live verification records |

## Quickstart

### 1. Probe a target AOSP source tree

```bash
python3 stealthctl.py probe /path/to/aosp --kernel-dir kernel/xiaomi/sdm660
```

`probe` prints the detected Android SDK version, kernel version, Bionic/Init/ServiceManager/PMS layout (`c-a10` vs `cpp-a11+`, `pms-a10-12` vs `computer-a13+`), and flags any `ro.build.selinux=1` lines left in `vendor/`.

### 2. Preview changes with dry-run

```bash
python3 stealthctl.py apply /path/to/aosp --profile full --dry-run
```

Available profiles in `config/profiles.json`:

- `full`: installs all 9 modules (`kernel`, `bionic`, `init`, `servicemanager`, `framework`, `services`, `settings_ui`, `native`, `app`).
- `kernel-only`: installs kernel core and VFS/SELinux/procfs/SoC hooks only.
- `userspace-only`: applies all userspace, native, Settings UI, and app modules without modifying the kernel.
- `no-ui`: headless stack without modifying `packages/apps/Settings`.
- `duck-zero`: minimal subset (`kernel`, `bionic`, `init`, `servicemanager`, `services`) required for clean Duck Detector software results.

You can also target or omit specific modules:

```bash
python3 stealthctl.py apply /path/to/aosp --only kernel,bionic,init
python3 stealthctl.py apply /path/to/aosp --profile full --skip settings_ui
```

Any file whose upstream context diverged on a newer Android or kernel branch prints `[NEEDS_PORT]` along with the exact reference diff path to inspect instead of applying a broken patch.

### 3. Wire the product makefile and build

Include `device/rom_stealth.mk` from your device or vendor common makefile:

```makefile
$(call inherit-product, external/rom-stealth/device/rom_stealth.mk)
```

Also remove any `ro.build.selinux=1` line reported by `probe` from your vendor makefiles so `prop_area` does not expose a synthetic SELinux property.

Typical incremental rebuild targets on AOSP 10:

```bash
source build/envsetup.sh && lunch <target>
mka bootimage framework services SettingsProvider Settings StealthProfiles \
    libandroid_prop_compat sys_cfg_ctl sys_cfg_sync servicemanager init_second_stage \
    com.android.runtime.release
```

On Android 11+, rebuild the ART/Bionic APEX module matching your tree (for example `com.android.art` or `com.android.runtime`) instead of `com.android.runtime.release`.

### 4. Audit the patched tree

```bash
python3 stealthctl.py audit /path/to/aosp --kernel-dir kernel/xiaomi/sdm660
```

Returns exit code `0` when all expected markers and files are present and no `ro.build.selinux=1` leak exists in `vendor/`.

### 5. Generate a clean OEM release `otacerts.zip` (optional)

Custom ROM build keys often embed maintainer or ROM names inside `/system/etc/security/otacerts.zip`. Generate an OEM-coherent release certificate archive matching the target hardware brand:

```bash
python3 stealthctl.py gen-otacerts out/otacerts.zip --oem xiaomi
```

Supported OEM keys come from `config/oem_signers.json` (`xiaomi`, `samsung`, `oppo`, `realme`, `oneplus`, `vivo`, `huawei`, `sony`, `motorola`, `asus`, `google`).

### 6. Verify a live device and parse reports

```bash
python3 stealthctl.py verify-device --serial <adb_serial>
python3 stealthctl.py parse-duck /path/to/duck_detector_report.txt
```

`parse-duck` separates software findings from hardware-locked TEE Bootloader attestation so regressions in ROM or kernel patches surface immediately with exit code `1`.

## Design Invariants

These constraints were learned directly from live failures across `v18` through `v23` builds and are enforced by unit tests in this repo:

1. Zero hardcoded device identity: `sys_cfg_ctl` (`detect_host_device`), `StealthProfiles` (`Build.MODEL` / `Build.DEVICE` / `Build.BOARD`), `StealthProfileHook.java`, and `stealth_devices.db` line 1 (`AUTO`) read the real host hardware dynamically so stock profiles always match the device running the ROM.
2. Keep Bionic thin wrappers untouched: `libandroid_prop_compat` (`native/libstealth_prop.c`) decodes the 4-instruction ARM64 wrapper inside `__system_property_*`. All native property filtering lives in `bionic/libc/system_properties/system_properties.cpp` (`SystemProperties::{Find,Read,ReadCallback,Get,Foreach}`), never in `system_property_api.cpp`.
3. Keep raw `prop_area` mmap, `fstat` ownership, and libc consistent: `rom_stealth_maybe_wrap_prop_file()` in `mm/rom_stealth_prop.c` clones `/dev/__properties__/u:object_r:system_prop:s0` into a read-only `S_PRIVATE` shmem file owned by `GLOBAL_ROOT_UID`/`GLOBAL_ROOT_GID` with `i_mode = S_IFREG | 0444`. Setting root ownership is required because Bionic `prop_area::map_fd_ro()` rejects files where `st_uid != 0`.
4. Preserve stock `prop_info` serials and valid `ro.bootloader` in `init`: `workaround_snet_properties()` checks `GetProperty(k, "") != val` before calling `property_set()`, never writes `ro.build.selinux`, and derives a clean `<device>-<build.id>` value only when `ro.bootloader` is empty or `unknown`.
5. Filter hidden packages in both `filterAppAccessLPr` and `applyPostResolutionFilter`: filtering `PackageManagerService` intent resolution prevents hidden packages from leaking through `queryBroadcastReceivers`, `queryIntentActivities`, or `queryIntentServices`.
6. Decouple kernel hooks from root solutions: kernel patches do not wrap ROM Stealth hooks in `#ifdef CONFIG_KSU`, so behavior is identical on non-rooted, BakaSU, KernelSU, and APatch builds.
7. Build `StealthProfiles` from source (`BUILD_PACKAGE`): compiling directly against the target ROM tree avoids API-level mismatches (such as `minSdkVersion=30` on Android 10) and eliminates stale device strings from prebuilt APKs.
8. Sync per-profile SSAID in RAM as well as XML: `sys_cfg_ctl` publishes `rom_stealth_ssaid_<pkg>` while `SettingsProvider.getSsaidSettingLocked()` updates `SETTINGS_TYPE_SSAID` live, making profile switches immediate without reboot.

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

See [KERNEL_GUIDE.md](KERNEL_GUIDE.md) for the step-by-step kernel integration tutorial, [CHANGELOG.md](CHANGELOG.md) for release history, [COMPATIBILITY.md](COMPATIBILITY.md) for kernel/Android porting rules, and [DETECTOR_MATRIX.md](DETECTOR_MATRIX.md) for the verified signal-to-hook mapping.
