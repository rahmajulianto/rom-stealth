#!/usr/bin/env python3
"""
Patches and audits AOSP system services & SettingsProvider for ROM Stealth:
- SettingsProvider: uncacheable stealth/android_id keys, live zero-reboot SSAID override,
  Hide Dev/ADB/Mock-location/verifier_verify_adb_installs(null), Hide Accessibility.
- PackageManagerService (A10-A12) / ComputerEngine (A13+): lock-free Hide App List.
- AccessibilityManagerService: Hide Accessibility & Hide App List service filtering.
- ActivityManagerService: sticky USB_STATE broadcast sanitization + kernel UID sync.
- AdbService & AdbDebuggingManager: Auto-ADB & Auto-Approve RSA keys (ro.adb.secure=1 kept).
"""

from typing import List

from tools_common import AospEnvironment, PatchResult, apply_anchor_variants, audit_marker


REF_DIR = "userspace/patches/reference-aosp10"


def apply_services(env: AospEnvironment, dry_run: bool = False) -> List[PatchResult]:
    fwb = env.aosp_root / "frameworks/base"
    res: List[PatchResult] = []

    # 1. SettingsProvider (check key stealth hooks; complex full hooks provided in reference diff)
    sp = fwb / "packages/SettingsProvider/src/com/android/providers/settings/SettingsProvider.java"
    res.append(apply_anchor_variants(
        sp,
        "services.SettingsProvider.live_ssaid",
        "rom_stealth_ssaid_",
        [
            (
                "aosp10..12-getSsaidSettingLocked",
                "        final SettingsState ssaidSettings = mSettingsRegistry.getSettingsLocked(\n                SETTINGS_TYPE_SSAID, owningUserId);\n\n        if (instantSsaid != null) {",
                """        final SettingsState ssaidSettings = mSettingsRegistry.getSettingsLocked(
                SETTINGS_TYPE_SSAID, owningUserId);

        // ROM Stealth: apply live active-profile SSAID immediately without reboot
        if (callingPkg != null && callingPkg.packageName != null
                && UserHandle.getAppId(Binder.getCallingUid()) >= Process.FIRST_APPLICATION_UID) {
            final Setting liveSsaid = mSettingsRegistry.getSettingLocked(
                    SETTINGS_TYPE_SECURE, owningUserId,
                    "rom_stealth_ssaid_" + callingPkg.packageName);
            if (liveSsaid != null && !liveSsaid.isNull()
                    && !android.text.TextUtils.isEmpty(liveSsaid.getValue())) {
                final String sv = liveSsaid.getValue();
                if (ssaid == null || !sv.equals(ssaid.getValue())) {
                    ssaidSettings.insertSettingLocked(name, sv, null, true, callingPkg.packageName);
                }
                final Setting updated = mSettingsRegistry.getSettingLocked(
                        SETTINGS_TYPE_SSAID, owningUserId, name);
                if (updated != null && !updated.isNull()) {
                    return mascaradeSsaidSetting(ssaidSettings, updated);
                }
            }
        }

        if (instantSsaid != null) {""",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_SettingsProvider.patch",
    ))

    # 2. PackageManagerService (A10-12) or ComputerEngine (A13+)
    if env.pms_kind == "pms-a10-12" and env.pms_filter_path:
        pms = env.pms_filter_path
        res.append(apply_anchor_variants(
            pms,
            "services.PMS.HideAppList",
            "isCallerInRomStealthAppListLPr",
            [
                (
                    "aosp10-filterAppAccessLPr",
                    "        // if the target and caller are the same application, don't filter\n        if (isCallerSameApp(ps.name, callingUid)) {\n            return false;\n        }",
                    """        // if the target and caller are the same application, don't filter
        if (isCallerSameApp(ps.name, callingUid)) {
            return false;
        }
        // ROM Stealth: hide BakaSU Manager & configured hidden packages from target apps
        if (UserHandle.getAppId(callingUid) >= Process.FIRST_APPLICATION_UID) {
            if (RomStealth.BAKASU_MANAGER_PKG.equals(ps.name)) {
                return true;
            }
            if ((RomStealth.isDefaultHiddenPackage(ps.name)
                    || mRomStealthHiddenPackages.contains(ps.name))
                    && isCallerInRomStealthAppListLPr(callingUid)) {
                return true;
            }
        }""",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/fwb_PackageManagerService.patch",
        ))
        res.append(apply_anchor_variants(
            pms,
            "services.PMS.PostResolutionFilter",
            "/* rom_stealth_post_resolution_filter */",
            [
                (
                    "aosp10-applyPostResolutionFilter",
                    """        for (int i = resolveInfos.size() - 1; i >= 0; i--) {
            final ResolveInfo info = resolveInfos.get(i);
            // remove locally resolved instant app web results when disabled""",
                    """        for (int i = resolveInfos.size() - 1; i >= 0; i--) {
            final ResolveInfo info = resolveInfos.get(i);
            /* rom_stealth_post_resolution_filter */
            if (UserHandle.getAppId(filterCallingUid) >= Process.FIRST_APPLICATION_UID) {
                final ComponentInfo ci = info.getComponentInfo();
                if (ci != null && ci.packageName != null) {
                    final PackageSetting rsPs = mSettings.mPackages.get(ci.packageName);
                    if (rsPs != null && filterAppAccessLPr(rsPs, filterCallingUid, userId)) {
                        resolveInfos.remove(i);
                        continue;
                    }
                }
            }
            // remove locally resolved instant app web results when disabled""",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/fwb_PackageManagerService.patch",
        ))
    elif env.pms_kind == "computer-a13+" and env.pms_filter_path:
        res.append(PatchResult(
            "services.PMS.HideAppList",
            str(env.pms_filter_path),
            "NEEDS_PORT",
            "Android 13+ moved package visibility filtering to ComputerEngine.shouldFilterApplicationInternal(); see COMPATIBILITY.md",
            f"{REF_DIR}/fwb_PackageManagerService.patch",
        ))

    # 3. AccessibilityManagerService
    a11y = fwb / "services/accessibility/java/com/android/server/accessibility/AccessibilityManagerService.java"
    res.append(apply_anchor_variants(
        a11y,
        "services.A11y.HideA11y",
        "shouldHideAccessibilityForCaller",
        [],  # Multi-method replacement: use reference diff when porting fresh tree
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_AccessibilityManagerService.patch",
    ))

    # 4. ActivityManagerService: sticky USB_STATE sanitization + kernel UID sync
    ams = fwb / "services/core/java/com/android/server/am/ActivityManagerService.java"
    res.append(apply_anchor_variants(
        ams,
        "services.AMS.UsbStateAndSync",
        "initRomStealthObservers()",
        [
            (
                "aosp10-systemReady",
                "            mAppOpsService.systemReady();\n            mSystemReady = true;\n        }",
                "            mAppOpsService.systemReady();\n            mSystemReady = true;\n        }\n        initRomStealthObservers();",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_ActivityManagerService.patch",
    ))

    # 5. AdbService & AdbDebuggingManager (Auto-ADB)
    adb_svc = fwb / "services/core/java/com/android/server/adb/AdbService.java"
    res.append(apply_anchor_variants(
        adb_svc,
        "services.AdbService.AutoAdb",
        "RomStealth.KEY_AUTO_ADB",
        [],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_AdbService.patch",
    ))
    adb_dbg = fwb / "services/core/java/com/android/server/adb/AdbDebuggingManager.java"
    res.append(apply_anchor_variants(
        adb_dbg,
        "services.AdbDebuggingManager.AutoApprove",
        "Auto-approving ADB host key",
        [],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_AdbDebuggingManager.patch",
    ))

    return res


def audit_services(env: AospEnvironment) -> List[PatchResult]:
    fwb = env.aosp_root / "frameworks/base"
    res = [
        audit_marker(fwb / "packages/SettingsProvider/src/com/android/providers/settings/SettingsProvider.java", "services.SettingsProvider.live_ssaid", "rom_stealth_ssaid_"),
        audit_marker(fwb / "packages/SettingsProvider/src/com/android/providers/settings/SettingsProvider.java", "services.SettingsProvider.hide_dev", "isStealthAbsentDevKey"),
        audit_marker(fwb / "services/accessibility/java/com/android/server/accessibility/AccessibilityManagerService.java", "services.A11y", "shouldHideAccessibilityForCaller"),
        audit_marker(fwb / "services/core/java/com/android/server/am/ActivityManagerService.java", "services.AMS.usb_sanitize", "android.hardware.usb.action.USB_STATE"),
        audit_marker(fwb / "services/core/java/com/android/server/am/ActivityManagerService.java", "services.AMS.kernel_sync", "refreshRomStealthKernelUids"),
        audit_marker(fwb / "services/core/java/com/android/server/adb/AdbService.java", "services.AdbService", "RomStealth.KEY_AUTO_ADB"),
        audit_marker(fwb / "services/core/java/com/android/server/adb/AdbDebuggingManager.java", "services.AdbDebuggingManager", "Auto-approving ADB host key"),
    ]
    if env.pms_filter_path:
        res.append(audit_marker(env.pms_filter_path, "services.PMS", "isCallerInRomStealthAppListLPr"))
        res.append(audit_marker(env.pms_filter_path, "services.PMS.PostResolutionFilter", "rom_stealth_post_resolution_filter"))
    return res
