#!/usr/bin/env python3
"""
Patches and audits AOSP system services & SettingsProvider for ROM Stealth (Android 10-14+):
- SettingsProvider: uncacheable stealth/android_id keys, live zero-reboot SSAID override,
  Hide Dev/ADB/Mock-location/verifier_verify_adb_installs(null), Hide Accessibility.
- PackageManagerService (A10-A12) / ComputerEngine (A13+): lock-free Hide App List +
  automatic ACCESS_MOCK_LOCATION package filtering.
- LocationManagerService (A10-A11) / MockLocationProvider (A12-A14+): server-side mock flag
  clearing (covers LocationManager & GMS FusedLocationProvider), realistic GPS ProviderProperties,
  elapsedRealtimeNanos normalization, and custom test provider hiding.
- AppOpsService (A10-A14+): hide OP_MOCK_LOCATION from untrusted third-party queries without
  blocking system_server or mock-provider self-checks.
- AccessibilityManagerService: Hide Accessibility & Hide App List service filtering.
- ActivityManagerService: sticky USB_STATE broadcast sanitization + kernel UID sync.
- AdbService & AdbDebuggingManager: Auto-ADB & Auto-Approve RSA keys (ro.adb.secure=1 kept).
"""

from typing import List

from tools_common import AospEnvironment, PatchResult, apply_anchor_variants, audit_marker


REF_DIR = "userspace/patches/reference-aosp10"

SETTINGS_PROVIDER_HELPERS = """    private static boolean isStealthDevSettingKey(String name) {
        if (name == null) return false;
        return "adb_enabled".equals(name)
                || "adb_wifi_enabled".equals(name)
                || "adb_port".equals(name)
                || "development_settings_enabled".equals(name)
                || "stay_on_while_plugged_in".equals(name)
                || "wait_for_debugger".equals(name)
                || "debug_app".equals(name)
                || "oem_unlock_enabled".equals(name)
                || "verifier_verify_adb_installs".equals(name)
                || "mock_location".equals(name)
                || "mock_location_app".equals(name)
                || "usb_mass_storage_enabled".equals(name)
                || "volume_music_remote_submix".equals(name)
                || name.startsWith("volume_music_remote_submix_");
    }

    private static boolean isStealthMockSettingKey(String name) {
        return "mock_location".equals(name) || "mock_location_app".equals(name);
    }

    private static boolean isStealthA11yKey(String name) {
        return "accessibility_enabled".equals(name)
                || "enabled_accessibility_services".equals(name);
    }

    private static boolean isStealthUncacheableKey(String name) {
        return name != null && ("android_id".equals(name)
                || "device_name".equals(name)
                || "bluetooth_name".equals(name)
                || "bluetooth_address".equals(name)
                || name.startsWith("rom_stealth_")
                || isStealthDevSettingKey(name)
                || isStealthA11yKey(name));
    }

    private static boolean isStealthAbsentDevKey(String name) {
        return "verifier_verify_adb_installs".equals(name)
                || (name != null && ("volume_music_remote_submix".equals(name)
                        || name.startsWith("volume_music_remote_submix_")));
    }

    private static String getStealthSpoofValue(String name) {
        if ("adb_port".equals(name)) return "-1";
        if ("debug_app".equals(name) || "enabled_accessibility_services".equals(name)
                || "mock_location_app".equals(name)) return "";
        return "0";
    }

    private boolean isStealthHideMockGlobalLocked(int userId) {
        final SettingsState secState = mSettingsRegistry.getSettingsLocked(
                SETTINGS_TYPE_SECURE, userId);
        if (secState == null) return true;
        final Setting s = secState.getSettingLocked("rom_stealth_hide_mock_location");
        return (s == null || s.isNull()) ? true : !"0".equals(s.getValue());
    }

    private boolean isStealthCallerInListLocked(int userId, String secureListKey) {
        final int callingUid = Binder.getCallingUid();
        if (UserHandle.getAppId(callingUid) < Process.FIRST_APPLICATION_UID) {
            return false;
        }
        final String pkg = getCallingPackage();
        if (android.text.TextUtils.isEmpty(pkg) || "com.android.stealthprofiles".equals(pkg)) {
            return false;
        }
        final SettingsState secState = mSettingsRegistry.getSettingsLocked(
                SETTINGS_TYPE_SECURE, userId);
        if (secState == null) return false;
        final Setting listSetting = secState.getSettingLocked(secureListKey);
        if (listSetting == null || listSetting.isNull()) return false;
        final String csv = listSetting.getValue();
        if (android.text.TextUtils.isEmpty(csv)) return false;
        return ("," + csv + ",").contains("," + pkg + ",");
    }

    private boolean isStealthHideDevCallerLocked(int userId) {
        return isStealthCallerInListLocked(userId, "rom_stealth_hide_dev_apps");
    }

    private boolean isStealthHideMockCallerLocked(int userId) {
        final int callingUid = Binder.getCallingUid();
        if (UserHandle.getAppId(callingUid) < Process.FIRST_APPLICATION_UID) {
            return false;
        }
        return isStealthHideMockGlobalLocked(userId)
                || isStealthCallerInListLocked(userId, "rom_stealth_hide_mock_apps")
                || isStealthHideDevCallerLocked(userId);
    }

    private Setting makeStealthZeroSettingLocked(SettingsState settingsState, String name) {
        final String sv = getStealthSpoofValue(name);
        return settingsState.new Setting(name, sv, sv, "android", null, true, "0") {
            @Override
            public boolean update(String value, boolean setDefault, String packageName,
                    String tag, boolean forceNonSystemPackage) {
                return false;
            }
        };
    }
"""

AMS_STEALTH_METHODS = """
    private volatile java.util.Set<Integer> mRomStealthHideDevUids = java.util.Collections.emptySet();

    private boolean isUidInRomStealthHideDev(int uid) {
        return UserHandle.getAppId(uid) >= Process.FIRST_APPLICATION_UID
                && mRomStealthHideDevUids.contains(uid);
    }

    private void writeKernelStealthUidList(String prefix, java.util.Set<Integer> uids) {
        StringBuilder sb = new StringBuilder();
        sb.append(prefix).append(':');
        boolean first = true;
        for (Integer u : uids) {
            if (u == null || u < Process.FIRST_APPLICATION_UID) continue;
            if (!first) sb.append(',');
            sb.append(u.intValue());
            first = false;
        }
        sb.append('\\n');
        try (java.io.FileOutputStream fos = new java.io.FileOutputStream("/proc/stealth_uid_map")) {
            fos.write(sb.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
        } catch (Throwable ignored) {
        }
    }

    private java.util.Set<Integer> resolvePackageNamesToUids(java.util.Set<String> pkgs) {
        java.util.Set<Integer> out = new java.util.HashSet<>();
        if (pkgs == null || pkgs.isEmpty() || mContext == null) return out;
        final PackageManager pm = mContext.getPackageManager();
        if (pm == null) return out;
        for (String pkg : pkgs) {
            try {
                int uid = pm.getPackageUid(pkg, 0);
                if (uid >= Process.FIRST_APPLICATION_UID) {
                    out.add(uid);
                }
            } catch (Throwable ignored) {
            }
        }
        return out;
    }

    private void refreshRomStealthKernelUids() {
        try {
            final ContentResolver cr = mContext.getContentResolver();
            java.util.Set<String> devPkgs = new java.util.HashSet<>(android.os.RomStealth.parseSet(
                    Settings.Secure.getStringForUser(cr, android.os.RomStealth.KEY_HIDE_DEV_APPS, UserHandle.USER_SYSTEM)));
            devPkgs.addAll(android.os.RomStealth.parseSet(
                    Settings.Secure.getStringForUser(cr, android.os.RomStealth.KEY_HIDE_MOCK_APPS, UserHandle.USER_SYSTEM)));
            java.util.Set<Integer> devUids = resolvePackageNamesToUids(devPkgs);
            mRomStealthHideDevUids = java.util.Collections.unmodifiableSet(devUids);
            writeKernelStealthUidList("hide_dev", devUids);

            String alCsv = Settings.Secure.getStringForUser(
                    cr, android.os.RomStealth.KEY_HIDE_APP_LIST_APPS, UserHandle.USER_SYSTEM);
            java.util.Set<Integer> alUids = resolvePackageNamesToUids(android.os.RomStealth.parseSet(alCsv));
            writeKernelStealthUidList("hide_al", alUids);

            String strictAlCsv = Settings.Secure.getStringForUser(
                    cr, android.os.RomStealth.KEY_STRICT_APPLIST_APPS, UserHandle.USER_SYSTEM);
            java.util.Set<Integer> strictAlUids = resolvePackageNamesToUids(android.os.RomStealth.parseSet(strictAlCsv));
            android.os.RomStealth.setStrictAppListUids(strictAlUids);
            writeKernelStealthUidList("strict_al", strictAlUids);

            String isoStorageCsv = Settings.Secure.getStringForUser(
                    cr, android.os.RomStealth.KEY_ISO_STORAGE_APPS, UserHandle.USER_SYSTEM);
            java.util.Set<Integer> isoStorageUids = resolvePackageNamesToUids(android.os.RomStealth.parseSet(isoStorageCsv));
            writeKernelStealthUidList("iso_storage", isoStorageUids);

            String extraCsv = Settings.Secure.getStringForUser(
                    cr, android.os.RomStealth.KEY_HIDDEN_PACKAGES, UserHandle.USER_SYSTEM);
            java.util.Set<String> hiddenPkgs = new java.util.HashSet<>(android.os.RomStealth.getDefaultHiddenPackages());
            hiddenPkgs.addAll(android.os.RomStealth.getDefaultHiddenMockPackages());
            hiddenPkgs.addAll(android.os.RomStealth.parseSet(extraCsv));
            writeKernelStealthUidList("hidden_pkgs", resolvePackageNamesToUids(hiddenPkgs));
        } catch (Throwable ignored) {
        }
    }

    private void initRomStealthObservers() {
        try {
            final ContentResolver resolver = mContext.getContentResolver();
            refreshRomStealthKernelUids();
            android.database.ContentObserver obs = new android.database.ContentObserver(mHandler) {
                @Override
                public void onChange(boolean selfChange) {
                    refreshRomStealthKernelUids();
                }
            };
            resolver.registerContentObserver(
                    Settings.Secure.getUriFor(android.os.RomStealth.KEY_HIDE_DEV_APPS),
                    false, obs, UserHandle.USER_ALL);
            resolver.registerContentObserver(
                    Settings.Secure.getUriFor(android.os.RomStealth.KEY_HIDE_MOCK_APPS),
                    false, obs, UserHandle.USER_ALL);
            resolver.registerContentObserver(
                    Settings.Secure.getUriFor(android.os.RomStealth.KEY_HIDE_APP_LIST_APPS),
                    false, obs, UserHandle.USER_ALL);
            resolver.registerContentObserver(
                    Settings.Secure.getUriFor(android.os.RomStealth.KEY_STRICT_APPLIST_APPS),
                    false, obs, UserHandle.USER_ALL);
            resolver.registerContentObserver(
                    Settings.Secure.getUriFor(android.os.RomStealth.KEY_ISO_STORAGE_APPS),
                    false, obs, UserHandle.USER_ALL);
            resolver.registerContentObserver(
                    Settings.Secure.getUriFor(android.os.RomStealth.KEY_HIDDEN_PACKAGES),
                    false, obs, UserHandle.USER_ALL);
            IntentFilter pkgFilter = new IntentFilter();
            pkgFilter.addAction(Intent.ACTION_PACKAGE_ADDED);
            pkgFilter.addAction(Intent.ACTION_PACKAGE_REMOVED);
            pkgFilter.addAction(Intent.ACTION_PACKAGE_REPLACED);
            pkgFilter.addDataScheme("package");
            mContext.registerReceiverAsUser(new BroadcastReceiver() {
                @Override
                public void onReceive(Context context, Intent intent) {
                    refreshRomStealthKernelUids();
                }
            }, UserHandle.ALL, pkgFilter, null, mHandler);
        } catch (Throwable ignored) {
        }
    }
"""


def apply_services(env: AospEnvironment, dry_run: bool = False) -> List[PatchResult]:
    fwb = env.aosp_root / "frameworks/base"
    res: List[PatchResult] = []

    # 1. SettingsProvider: uncacheable keys, live SSAID, Hide Dev / Mock-Location helpers & secure/global filtering
    sp = fwb / "packages/SettingsProvider/src/com/android/providers/settings/SettingsProvider.java"
    res.append(apply_anchor_variants(
        sp,
        "services.SettingsProvider.uncacheable",
        "isStealthUncacheableKey(name)",
        [
            (
                "aosp10..13-call-methods",
                """            case Settings.CALL_METHOD_GET_GLOBAL: {
                Setting setting = getGlobalSetting(name);
                return packageValueForCallResult(setting, isTrackingGeneration(args));
            }

            case Settings.CALL_METHOD_GET_SECURE: {
                Setting setting = getSecureSetting(name, requestingUserId,
                        /*enableOverride=*/ true);
                return packageValueForCallResult(setting, isTrackingGeneration(args));
            }""",
                """            case Settings.CALL_METHOD_GET_GLOBAL: {
                Setting setting = getGlobalSetting(name);
                boolean track = isTrackingGeneration(args) && !isStealthUncacheableKey(name);
                return packageValueForCallResult(setting, track);
            }

            case Settings.CALL_METHOD_GET_SECURE: {
                Setting setting = getSecureSetting(name, requestingUserId,
                        /*enableOverride=*/ true);
                boolean track = isTrackingGeneration(args) && !isStealthUncacheableKey(name);
                return packageValueForCallResult(setting, track);
            }""",
            ),
            (
                "aosp14+-call-methods-arrow",
                """            case Settings.CALL_METHOD_GET_GLOBAL -> {
                Setting setting = getGlobalSetting(name);
                return packageValueForCallResult(SETTINGS_TYPE_GLOBAL, name, requestingUserId,
                        setting, isTrackingGeneration(args));
            }
            case Settings.CALL_METHOD_GET_SECURE -> {
                Setting setting = getSecureSetting(name, requestingUserId);
                return packageValueForCallResult(SETTINGS_TYPE_SECURE, name, requestingUserId,
                        setting, isTrackingGeneration(args));
            }""",
                """            case Settings.CALL_METHOD_GET_GLOBAL -> {
                Setting setting = getGlobalSetting(name);
                boolean track = isTrackingGeneration(args) && !isStealthUncacheableKey(name);
                return packageValueForCallResult(SETTINGS_TYPE_GLOBAL, name, requestingUserId,
                        setting, track);
            }
            case Settings.CALL_METHOD_GET_SECURE -> {
                Setting setting = getSecureSetting(name, requestingUserId);
                boolean track = isTrackingGeneration(args) && !isStealthUncacheableKey(name);
                return packageValueForCallResult(SETTINGS_TYPE_SECURE, name, requestingUserId,
                        setting, track);
            }""",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_SettingsProvider.patch",
    ))
    res.append(apply_anchor_variants(
        sp,
        "services.SettingsProvider.live_ssaid",
        "rom_stealth_ssaid_",
        [
            (
                "aosp10..14-getSsaidSettingLocked",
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
    res.append(apply_anchor_variants(
        sp,
        "services.SettingsProvider.hide_dev",
        "isStealthAbsentDevKey",
        [
            (
                "aosp10..14-before-getAllGlobalSettings",
                "    private Cursor getAllGlobalSettings(String[] projection) {",
                SETTINGS_PROVIDER_HELPERS + "\n    private Cursor getAllGlobalSettings(String[] projection) {",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_SettingsProvider.patch",
    ))
    res.append(apply_anchor_variants(
        sp,
        "services.SettingsProvider.getGlobalSetting",
        "if (isStealthDevSettingKey(name)",
        [
            (
                "aosp10..14-getGlobalSetting",
                "        // Get the value.\n        synchronized (mLock) {\n            return mSettingsRegistry.getSettingLocked(SETTINGS_TYPE_GLOBAL,\n                    UserHandle.USER_SYSTEM, name);\n        }",
                """        // Get the value.
        synchronized (mLock) {
            if (isStealthDevSettingKey(name)
                    && isStealthHideDevCallerLocked(UserHandle.getCallingUserId())) {
                final SettingsState settingsState = mSettingsRegistry.getSettingsLocked(
                        SETTINGS_TYPE_GLOBAL, UserHandle.USER_SYSTEM);
                if (settingsState != null) {
                    if (isStealthAbsentDevKey(name)) {
                        return settingsState.getNullSetting();
                    }
                    return makeStealthZeroSettingLocked(settingsState, name);
                }
            }
            return mSettingsRegistry.getSettingLocked(SETTINGS_TYPE_GLOBAL,
                    UserHandle.USER_SYSTEM, name);
        }""",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_SettingsProvider.patch",
    ))
    res.append(apply_anchor_variants(
        sp,
        "services.SettingsProvider.getSecureSetting",
        "isStealthMockSettingKey(name)",
        [
            (
                "aosp10..14-getSecureSetting-lookup",
                "        // Not the SSAID; do a straight lookup\n        synchronized (mLock) {\n            return mSettingsRegistry.getSettingLocked(SETTINGS_TYPE_SECURE,\n                    owningUserId, name);\n        }",
                """        // Not the SSAID; do a straight lookup
        synchronized (mLock) {
            if ((isStealthMockSettingKey(name) && isStealthHideMockCallerLocked(owningUserId))
                    || (isStealthDevSettingKey(name) && isStealthHideDevCallerLocked(owningUserId))
                    || (isStealthA11yKey(name)
                    && isStealthCallerInListLocked(owningUserId, "rom_stealth_hide_a11y_apps"))) {
                final SettingsState secState = mSettingsRegistry.getSettingsLocked(
                        SETTINGS_TYPE_SECURE, owningUserId);
                if (secState != null) {
                    if (isStealthAbsentDevKey(name)) {
                        return secState.getNullSetting();
                    }
                    return makeStealthZeroSettingLocked(secState, name);
                }
            }
            return mSettingsRegistry.getSettingLocked(SETTINGS_TYPE_SECURE,
                    owningUserId, name);
        }""",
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
            "services.PMS.Helpers",
            "private void refreshRomStealthPackageLists(",
            [
                (
                    "aosp10..12-pms-helpers",
                    "    volatile boolean mSystemReady;",
                    """    volatile boolean mSystemReady;
    private volatile java.util.Set<String> mRomStealthHideAppListApps = java.util.Collections.emptySet();
    private volatile java.util.Set<String> mRomStealthStrictAppListApps = java.util.Collections.emptySet();
    private volatile java.util.Set<String> mRomStealthHiddenPackages = java.util.Collections.emptySet();

    private void refreshRomStealthPackageLists(ContentResolver resolver) {
        try {
            String hideList = android.provider.Settings.Secure.getStringForUser(
                    resolver, android.os.RomStealth.KEY_HIDE_APP_LIST_APPS, UserHandle.USER_SYSTEM);
            String strictList = android.provider.Settings.Secure.getStringForUser(
                    resolver, android.os.RomStealth.KEY_STRICT_APPLIST_APPS, UserHandle.USER_SYSTEM);
            String hiddenPkgs = android.provider.Settings.Secure.getStringForUser(
                    resolver, android.os.RomStealth.KEY_HIDDEN_PACKAGES, UserHandle.USER_SYSTEM);
            mRomStealthHideAppListApps = java.util.Collections.unmodifiableSet(
                    android.os.RomStealth.parseSet(hideList));
            mRomStealthStrictAppListApps = java.util.Collections.unmodifiableSet(
                    android.os.RomStealth.parseSet(strictList));
            mRomStealthHiddenPackages = java.util.Collections.unmodifiableSet(
                    android.os.RomStealth.parseSet(hiddenPkgs));
        } catch (Throwable ignored) {
        }
    }

    private boolean isCallerInRomStealthSetLPr(int callingUid, java.util.Set<String> callers) {
        if (callers.isEmpty()) {
            return false;
        }
        final Object obj = mSettings.getSettingLPr(UserHandle.getAppId(callingUid));
        if (obj instanceof PackageSetting) {
            return callers.contains(((PackageSetting) obj).name);
        } else if (obj instanceof SharedUserSetting) {
            final SharedUserSetting sus = (SharedUserSetting) obj;
            for (PackageSetting pSetting : sus.packages) {
                if (callers.contains(pSetting.name)) {
                    return true;
                }
            }
        }
        return false;
    }

    private boolean isCallerInRomStealthAppListLPr(int callingUid) {
        return isCallerInRomStealthSetLPr(callingUid, mRomStealthHideAppListApps);
    }

    private boolean isCallerInRomStealthStrictAppListLPr(int callingUid) {
        return android.os.RomStealth.isStrictAppListUid(callingUid)
                || isCallerInRomStealthSetLPr(callingUid, mRomStealthStrictAppListApps);
    }""",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/fwb_PackageManagerService.patch",
        ))
        res.append(apply_anchor_variants(
            pms,
            "services.PMS.HideAppList",
            "/* rom_stealth_pms_filter_app */",
            [
                (
                    "aosp10..12-filterAppAccessLPr",
                    "        // if the target and caller are the same application, don't filter\n        if (isCallerSameApp(ps.name, callingUid)) {\n            return false;\n        }",
                    """        // if the target and caller are the same application, don't filter
        if (isCallerSameApp(ps.name, callingUid)) {
            return false;
        }
        /* rom_stealth_pms_filter_app */
        // ROM Stealth: hide root/stealth packages and third-party ACCESS_MOCK_LOCATION apps
        if (UserHandle.getAppId(callingUid) >= Process.FIRST_APPLICATION_UID) {
            if (android.os.RomStealth.BAKASU_MANAGER_PKG.equals(ps.name)
                    || android.os.RomStealth.isAlwaysHiddenRomPackage(ps.name)) {
                return true;
            }
            if ((android.os.RomStealth.isDefaultHiddenPackage(ps.name)
                    || mRomStealthHiddenPackages.contains(ps.name))
                    && isCallerInRomStealthAppListLPr(callingUid)) {
                return true;
            }
            if (!ps.isSystem() && (isCallerInRomStealthStrictAppListLPr(callingUid)
                    || android.os.RomStealth.isDefaultHiddenMockPackage(ps.name)
                    || (ps.pkg != null && ps.pkg.requestedPermissions != null
                        && ps.pkg.requestedPermissions.contains(android.os.RomStealth.MOCK_LOCATION_PERMISSION)))) {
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
                    "aosp10..12-applyPostResolutionFilter",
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
        res.append(apply_anchor_variants(
            pms,
            "services.PMS.SystemReadyObserver",
            "refreshRomStealthPackageLists(resolver);",
            [
                (
                    "aosp10..12-systemReady",
                    "        mSystemReady = true;\n        final ContentResolver resolver = mContext.getContentResolver();",
                    """        mSystemReady = true;
        final ContentResolver resolver = mContext.getContentResolver();
        refreshRomStealthPackageLists(resolver);
        android.database.ContentObserver romStealthObserver = new android.database.ContentObserver(mHandler) {
            @Override
            public void onChange(boolean selfChange) {
                refreshRomStealthPackageLists(resolver);
            }
        };
        resolver.registerContentObserver(
                android.provider.Settings.Secure.getUriFor(android.os.RomStealth.KEY_HIDE_APP_LIST_APPS),
                false, romStealthObserver, UserHandle.USER_ALL);
        resolver.registerContentObserver(
                android.provider.Settings.Secure.getUriFor(android.os.RomStealth.KEY_STRICT_APPLIST_APPS),
                false, romStealthObserver, UserHandle.USER_ALL);
        resolver.registerContentObserver(
                android.provider.Settings.Secure.getUriFor(android.os.RomStealth.KEY_HIDDEN_PACKAGES),
                false, romStealthObserver, UserHandle.USER_ALL);""",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/fwb_PackageManagerService.patch",
        ))
    elif env.pms_kind == "computer-a13+" and env.pms_filter_path:
        ce = env.pms_filter_path
        res.append(apply_anchor_variants(
            ce,
            "services.PMS.HideAppList",
            "/* rom_stealth_a13_filter_app */",
            [
                (
                    "aosp14+-ComputerEngine.shouldFilterApplication",
                    "        // if the target and caller are the same application, don't filter\n        if (isCallerSameApp(ps.getPackageName(), callingUid)) {\n            return false;\n        }",
                    """        // if the target and caller are the same application, don't filter
        if (isCallerSameApp(ps.getPackageName(), callingUid)) {
            return false;
        }
        /* rom_stealth_a13_filter_app */
        if (UserHandle.getAppId(callingUid) >= Process.FIRST_APPLICATION_UID) {
            final String rsTargetPkg = ps.getPackageName();
            if (android.os.RomStealth.BAKASU_MANAGER_PKG.equals(rsTargetPkg)
                    || android.os.RomStealth.isDefaultHiddenPackage(rsTargetPkg)) {
                return true;
            }
            if (!ps.isSystem()) {
                if (android.os.RomStealth.isStrictAppListUid(callingUid)) {
                    return true;
                }
                final java.util.Collection<String> rsPerms =
                        (ps.getPkg() != null) ? ps.getPkg().getRequestedPermissions() : null;
                if (android.os.RomStealth.isDefaultHiddenMockPackage(rsTargetPkg)
                        || (rsPerms != null && rsPerms.contains(android.os.RomStealth.MOCK_LOCATION_PERMISSION))) {
                    return true;
                }
            }
        }""",
                ),
                (
                    "aosp13-ComputerEngine.shouldFilterApplicationInternal",
                    "        if (isCallerSameApp(targetPkgSetting.getPackageName(), callingUid)) {\n            return false;\n        }",
                    """        if (isCallerSameApp(targetPkgSetting.getPackageName(), callingUid)) {
            return false;
        }
        /* rom_stealth_a13_filter_app */
        if (UserHandle.getAppId(callingUid) >= Process.FIRST_APPLICATION_UID) {
            final String rsTargetPkg = targetPkgSetting.getPackageName();
            if (android.os.RomStealth.BAKASU_MANAGER_PKG.equals(rsTargetPkg)
                    || android.os.RomStealth.isDefaultHiddenPackage(rsTargetPkg)) {
                return true;
            }
            if (!targetPkgSetting.isSystem()) {
                if (android.os.RomStealth.isStrictAppListUid(callingUid)) {
                    return true;
                }
                final java.util.Collection<String> rsPerms =
                        (targetPkgSetting.getPkg() != null) ? targetPkgSetting.getPkg().getRequestedPermissions() : null;
                if (android.os.RomStealth.isDefaultHiddenMockPackage(rsTargetPkg)
                        || (rsPerms != null && rsPerms.contains(android.os.RomStealth.MOCK_LOCATION_PERMISSION))) {
                    return true;
                }
            }
        }""",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/fwb_PackageManagerService.patch",
        ))

    # 3. LocationManagerService (A10-A11) / MockLocationProvider (A12-A14+): server-side mock stealth
    lms = fwb / "services/core/java/com/android/server/location/LocationManagerService.java"
    if not lms.is_file():
        lms = fwb / "services/core/java/com/android/server/LocationManagerService.java"
    mlp = fwb / "services/core/java/com/android/server/location/provider/MockLocationProvider.java"
    if mlp.is_file():
        mlp_body_common = """        /* rom_stealth_clear_mock_a12 */
        boolean rsHideMock = true;
        final long rsIdent = android.os.Binder.clearCallingIdentity();
        try {
            android.app.ActivityThread rsAt = android.app.ActivityThread.currentActivityThread();
            android.content.Context rsCtx = (rsAt != null) ? rsAt.getSystemContext() : android.app.ActivityThread.currentApplication();
            if (rsCtx != null) {
                rsHideMock = android.provider.Settings.Secure.getIntForUser(
                        rsCtx.getContentResolver(),
                        android.os.RomStealth.KEY_HIDE_MOCK_LOCATION, 1,
                        android.os.UserHandle.USER_SYSTEM) != 0;
            }
        } catch (Throwable ignored) {
        } finally {
            android.os.Binder.restoreCallingIdentity(rsIdent);
        }
        location.setIsFromMockProvider(!rsHideMock);
        if (rsHideMock) {
            if (location.getElapsedRealtimeNanos() == 0) {
                location.setElapsedRealtimeNanos(android.os.SystemClock.elapsedRealtimeNanos());
            }
            if (location.getTime() == 0) {
                location.setTime(System.currentTimeMillis());
            }
            android.os.Bundle rsExtras = location.getExtras();
            if (rsExtras != null) {
                android.os.Bundle rsClean = new android.os.Bundle(rsExtras);
                rsClean.remove("mockLocation");
                rsClean.remove("isMock");
                rsClean.remove("isFromMockProvider");
                rsClean.remove("mock");
                location.setExtras(rsClean);
            }
        }"""
        res.append(apply_anchor_variants(
            mlp,
            "services.MockLocationProvider.clear_mock",
            "/* rom_stealth_clear_mock_a12 */",
            [
                (
                    "aosp12..14-setProviderLocation-legacy-flag",
                    "        Location location = new Location(l);\n        location.setIsFromMockProvider(true);",
                    "        Location location = new Location(l);\n" + mlp_body_common,
                ),
                (
                    "aosp12..14-setProviderLocation",
                    "        Location location = new Location(l);\n        location.setMock(true);",
                    "        Location location = new Location(l);\n" + mlp_body_common.replace("location.setIsFromMockProvider(!rsHideMock);", "location.setMock(!rsHideMock);"),
                ),
            ],
            dry_run=dry_run,
        ))
    if lms.is_file() and not mlp.is_file():
        res.append(apply_anchor_variants(
            lms,
            "services.LocationManagerService.clear_mock",
            "/* rom_stealth_clear_mock_a10 */",
            [
                (
                    "aosp10..11-setTestProviderLocation",
                    "        Location location = new Location(loc);\n        location.setIsFromMockProvider(true);",
                    """        Location location = new Location(loc);
        /* rom_stealth_clear_mock_a10 */
        final long rsIdent = Binder.clearCallingIdentity();
        boolean rsHideMock = true;
        try {
            rsHideMock = android.provider.Settings.Secure.getIntForUser(
                    mContext.getContentResolver(),
                    android.os.RomStealth.KEY_HIDE_MOCK_LOCATION, 1, UserHandle.USER_SYSTEM) != 0;
        } catch (Throwable ignored) {
        } finally {
            Binder.restoreCallingIdentity(rsIdent);
        }
        location.setIsFromMockProvider(!rsHideMock);
        if (rsHideMock) {
            if (location.getElapsedRealtimeNanos() == 0) {
                location.setElapsedRealtimeNanos(android.os.SystemClock.elapsedRealtimeNanos());
            }
            if (location.getTime() == 0) {
                location.setTime(System.currentTimeMillis());
            }
            android.os.Bundle rsExtras = location.getExtras();
            if (rsExtras != null) {
                android.os.Bundle rsClean = new android.os.Bundle(rsExtras);
                rsClean.remove("mockLocation");
                rsClean.remove("isMock");
                rsClean.remove("isFromMockProvider");
                rsClean.remove("mock");
                location.setExtras(rsClean);
            }
        }""",
                ),
            ],
            dry_run=dry_run,
        ))
    if lms.is_file():
        res.append(apply_anchor_variants(
            lms,
            "services.LocationManagerService.gps_props",
            "/* rom_stealth_gps_provider_props */",
            [
                (
                    "aosp10..11-addTestProvider-gps-props",
                    "        ProviderProperties properties = new ProviderProperties(\n                requiresNetwork, requiresSatellite, requiresCell, hasMonetaryCost,\n                supportsAltitude, supportsSpeed, supportsBearing, powerRequirement, accuracy);",
                    """        /* rom_stealth_gps_provider_props */
        if (LocationManager.GPS_PROVIDER.equals(name)) {
            requiresSatellite = true;
            supportsAltitude = true;
            supportsSpeed = true;
            supportsBearing = true;
            powerRequirement = Criteria.POWER_HIGH;
            accuracy = Criteria.ACCURACY_FINE;
        }
        ProviderProperties properties = new ProviderProperties(
                requiresNetwork, requiresSatellite, requiresCell, hasMonetaryCost,
                supportsAltitude, supportsSpeed, supportsBearing, powerRequirement, accuracy);""",
                ),
                (
                    "aosp12..14-addTestProvider-gps-props-real",
                    "        final LocationProviderManager manager = getOrAddLocationProviderManager(provider);\n        manager.setMockProvider(new MockLocationProvider(properties,",
                    """        /* rom_stealth_gps_provider_props */
        if (LocationManager.GPS_PROVIDER.equals(provider) && properties != null) {
            properties = new android.location.provider.ProviderProperties.Builder(properties)
                    .setHasSatelliteRequirement(true)
                    .setHasAltitudeSupport(true)
                    .setHasSpeedSupport(true)
                    .setHasBearingSupport(true)
                    .setPowerUsage(android.location.provider.ProviderProperties.POWER_USAGE_HIGH)
                    .setAccuracy(android.location.provider.ProviderProperties.ACCURACY_FINE)
                    .build();
        }
        final LocationProviderManager manager = getOrAddLocationProviderManager(provider);
        manager.setMockProvider(new MockLocationProvider(properties,""",
                ),
                (
                    "aosp12..14-addTestProvider-gps-props",
                    "        if (!canCallerAccessMockLocation(opPackageName)) {\n            throw new SecurityException(\"not allowed to perform MOCK_LOCATION\");\n        }",
                    """        if (!canCallerAccessMockLocation(opPackageName)) {
            throw new SecurityException("not allowed to perform MOCK_LOCATION");
        }
        /* rom_stealth_gps_provider_props */
        if (LocationManager.GPS_PROVIDER.equals(provider) && properties != null) {
            properties = new android.location.provider.ProviderProperties.Builder(properties)
                    .setHasSatelliteRequirement(true)
                    .setHasAltitudeSupport(true)
                    .setHasSpeedSupport(true)
                    .setHasBearingSupport(true)
                    .setPowerUsage(android.location.provider.ProviderProperties.POWER_USAGE_HIGH)
                    .setAccuracy(android.location.provider.ProviderProperties.ACCURACY_FINE)
                    .build();
        }""",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            lms,
            "services.LocationManagerService.hide_test_providers",
            "isStandardLocationProvider(",
            [
                (
                    "aosp10..11-getAllProviders",
                    "            for (LocationProvider p : mProviders) {\n                out.add(p.getName());\n            }",
                    """            final boolean rsFilterProviders = UserHandle.getAppId(Binder.getCallingUid()) >= Process.FIRST_APPLICATION_UID;
            for (LocationProvider p : mProviders) {
                if (rsFilterProviders && !android.os.RomStealth.isStandardLocationProvider(p.getName())) {
                    continue;
                }
                out.add(p.getName());
            }""",
                ),
                (
                    "aosp13..14-getAllProviders-visible",
                    "        for (LocationProviderManager manager : mProviderManagers) {\n            if (manager.isVisibleToCaller()) {\n                providers.add(manager.getName());\n            }\n        }",
                    """        final boolean rsFilterProviders = UserHandle.getAppId(Binder.getCallingUid()) >= Process.FIRST_APPLICATION_UID;
        for (LocationProviderManager manager : mProviderManagers) {
            if (rsFilterProviders && !android.os.RomStealth.isStandardLocationProvider(manager.getName())) {
                continue;
            }
            if (manager.isVisibleToCaller()) {
                providers.add(manager.getName());
            }
        }""",
                ),
                (
                    "aosp12-getAllProviders",
                    "        for (LocationProviderManager manager : mProviderManagers) {\n            providers.add(manager.getName());\n        }",
                    """        final boolean rsFilterProviders = UserHandle.getAppId(Binder.getCallingUid()) >= Process.FIRST_APPLICATION_UID;
        for (LocationProviderManager manager : mProviderManagers) {
            if (rsFilterProviders && !android.os.RomStealth.isStandardLocationProvider(manager.getName())) {
                continue;
            }
            providers.add(manager.getName());
        }""",
                ),
            ],
            dry_run=dry_run,
        ))

    # 4. AppOpsService (A10-A14+): hide OP_MOCK_LOCATION from untrusted third-party inspection
    appops = fwb / "services/core/java/com/android/server/appop/AppOpsService.java"
    if appops.is_file():
        res.append(apply_anchor_variants(
            appops,
            "services.AppOpsService.hide_mock_op",
            "/* rom_stealth_hide_mock_appop */",
            [
                (
                    "aosp10..12-checkOperation-body",
                    "        if (isOpRestrictedDueToSuspend(code, packageName, uid)) {\n            return AppOpsManager.MODE_IGNORED;\n        }",
                    """        /* rom_stealth_hide_mock_appop */
        if (code == AppOpsManager.OP_MOCK_LOCATION
                && UserHandle.getAppId(Binder.getCallingUid()) >= Process.FIRST_APPLICATION_UID
                && Binder.getCallingUid() != uid) {
            return AppOpsManager.MODE_IGNORED;
        }
        if (isOpRestrictedDueToSuspend(code, packageName, uid)) {
            return AppOpsManager.MODE_IGNORED;
        }""",
                ),
                (
                    "aosp13..14-checkOperation-body",
                    "        if (isOpRestrictedLocked(uid, code, packageName, attributionTag,",
                    """        /* rom_stealth_hide_mock_appop */
        if (code == AppOpsManager.OP_MOCK_LOCATION
                && UserHandle.getAppId(Binder.getCallingUid()) >= Process.FIRST_APPLICATION_UID
                && Binder.getCallingUid() != uid) {
            return AppOpsManager.MODE_IGNORED;
        }
        if (isOpRestrictedLocked(uid, code, packageName, attributionTag,""",
                ),
            ],
            dry_run=dry_run,
        ))

    # 5. AccessibilityManagerService
    a11y = fwb / "services/accessibility/java/com/android/server/accessibility/AccessibilityManagerService.java"
    res.append(apply_anchor_variants(
        a11y,
        "services.A11y.HideA11y",
        "shouldHideAccessibilityForCaller",
        [],  # Multi-method replacement: use reference diff when porting fresh tree
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_AccessibilityManagerService.patch",
    ))

    # 6. ActivityManagerService: sticky USB_STATE sanitization + kernel UID sync
    ams = fwb / "services/core/java/com/android/server/am/ActivityManagerService.java"
    res.append(apply_anchor_variants(
        ams,
        "services.AMS.UsbStateAndSync",
        "initRomStealthObservers()",
        [
            (
                "aosp10..12-systemReady",
                "            mAppOpsService.systemReady();\n            mSystemReady = true;\n        }",
                "            mAppOpsService.systemReady();\n            mSystemReady = true;\n        }\n        initRomStealthObservers();",
            ),
            (
                "aosp14+-systemReady-real",
                "            mAppOpsService.systemReady();\n            mProcessList.onSystemReady();\n            mAppRestrictionController.onSystemReady();\n            mSystemReady = true;\n            t.traceEnd();\n        }",
                "            mAppOpsService.systemReady();\n            mProcessList.onSystemReady();\n            mAppRestrictionController.onSystemReady();\n            mSystemReady = true;\n            t.traceEnd();\n        }\n        initRomStealthObservers();",
            ),
            (
                "aosp13-systemReady",
                "            mAppOpsService.systemReady();\n            mSystemReady = true;\n        }\n        t.traceEnd();",
                "            mAppOpsService.systemReady();\n            mSystemReady = true;\n        }\n        initRomStealthObservers();\n        t.traceEnd();",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_ActivityManagerService.patch",
    ))
    res.append(apply_anchor_variants(
        ams,
        "services.AMS.usb_sanitize",
        "android.intent.action.BATTERY_CHANGED",
        [
            (
                "aosp10..13-registerReceiver-sticky",
                "        // The first sticky in the list is returned directly back to the client.\n        Intent sticky = allSticky != null ? allSticky.get(0) : null;",
                """        if (allSticky != null && !allSticky.isEmpty()) {
            final int stealthUid = Binder.getCallingUid();
            if (isUidInRomStealthHideDev(stealthUid)) {
                for (int si = 0; si < allSticky.size(); si++) {
                    Intent st = allSticky.get(si);
                    if (st == null) continue;
                    final String stAct = st.getAction();
                    if ("android.hardware.usb.action.USB_STATE".equals(stAct)) {
                        Intent clean = new Intent(st);
                        clean.putExtra("adb", false);
                        clean.putExtra("connected", false);
                        clean.putExtra("configured", false);
                        allSticky.set(si, clean);
                    } else if ("android.intent.action.BATTERY_CHANGED".equals(stAct)
                            && st.getIntExtra("plugged", 0) == 2) {
                        Intent clean = new Intent(st);
                        clean.putExtra("plugged", 1);
                        allSticky.set(si, clean);
                    }
                }
            }
        }
        // The first sticky in the list is returned directly back to the client.
        Intent sticky = allSticky != null ? allSticky.get(0) : null;""",
            ),
            (
                "aosp10..13-registerReceiver-sticky-upgrade",
                """                    if (st != null && "android.hardware.usb.action.USB_STATE".equals(st.getAction())) {
                        Intent clean = new Intent(st);
                        clean.putExtra("adb", false);
                        clean.putExtra("connected", false);
                        clean.putExtra("configured", false);
                        allSticky.set(si, clean);
                    }""",
                """                    if (st == null) continue;
                    final String stAct = st.getAction();
                    if ("android.hardware.usb.action.USB_STATE".equals(stAct)) {
                        Intent clean = new Intent(st);
                        clean.putExtra("adb", false);
                        clean.putExtra("connected", false);
                        clean.putExtra("configured", false);
                        allSticky.set(si, clean);
                    } else if ("android.intent.action.BATTERY_CHANGED".equals(stAct)
                            && st.getIntExtra("plugged", 0) == 2) {
                        Intent clean = new Intent(st);
                        clean.putExtra("plugged", 1);
                        allSticky.set(si, clean);
                    }""",
            ),
            (
                "aosp14+-registerReceiver-sticky-broadcast",
                "        // The first sticky in the list is returned directly back to the client.\n        Intent sticky = allSticky != null ? allSticky.get(0).intent : null;",
                """        if (allSticky != null && !allSticky.isEmpty()) {
            final int stealthUid = Binder.getCallingUid();
            if (isUidInRomStealthHideDev(stealthUid)) {
                for (int si = 0; si < allSticky.size(); si++) {
                    StickyBroadcast sb = allSticky.get(si);
                    if (sb == null || sb.intent == null) continue;
                    final String stAct = sb.intent.getAction();
                    if ("android.hardware.usb.action.USB_STATE".equals(stAct)) {
                        Intent clean = new Intent(sb.intent);
                        clean.putExtra("adb", false);
                        clean.putExtra("connected", false);
                        clean.putExtra("configured", false);
                        allSticky.set(si, StickyBroadcast.create(
                                clean, sb.deferUntilActive, sb.originalCallingUid,
                                sb.originalCallingAppProcessState));
                    } else if ("android.intent.action.BATTERY_CHANGED".equals(stAct)
                            && sb.intent.getIntExtra("plugged", 0) == 2) {
                        Intent clean = new Intent(sb.intent);
                        clean.putExtra("plugged", 1);
                        allSticky.set(si, StickyBroadcast.create(
                                clean, sb.deferUntilActive, sb.originalCallingUid,
                                sb.originalCallingAppProcessState));
                    }
                }
            }
        }
        // The first sticky in the list is returned directly back to the client.
        Intent sticky = allSticky != null ? allSticky.get(0).intent : null;""",
            ),
            (
                "aosp14+-registerReceiver-sticky-broadcast-upgrade",
                """                    if (sb != null && sb.intent != null
                            && "android.hardware.usb.action.USB_STATE".equals(sb.intent.getAction())) {
                        Intent clean = new Intent(sb.intent);
                        clean.putExtra("adb", false);
                        clean.putExtra("connected", false);
                        clean.putExtra("configured", false);
                        allSticky.set(si, StickyBroadcast.create(
                                clean, sb.deferUntilActive, sb.originalCallingUid,
                                sb.originalCallingAppProcessState));
                    }""",
                """                    if (sb == null || sb.intent == null) continue;
                    final String stAct = sb.intent.getAction();
                    if ("android.hardware.usb.action.USB_STATE".equals(stAct)) {
                        Intent clean = new Intent(sb.intent);
                        clean.putExtra("adb", false);
                        clean.putExtra("connected", false);
                        clean.putExtra("configured", false);
                        allSticky.set(si, StickyBroadcast.create(
                                clean, sb.deferUntilActive, sb.originalCallingUid,
                                sb.originalCallingAppProcessState));
                    } else if ("android.intent.action.BATTERY_CHANGED".equals(stAct)
                            && sb.intent.getIntExtra("plugged", 0) == 2) {
                        Intent clean = new Intent(sb.intent);
                        clean.putExtra("plugged", 1);
                        allSticky.set(si, StickyBroadcast.create(
                                clean, sb.deferUntilActive, sb.originalCallingUid,
                                sb.originalCallingAppProcessState));
                    }""",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_ActivityManagerService.patch",
    ))
    if ams.is_file():
        ams_txt = ams.read_text(encoding="utf-8", errors="ignore")
        if "refreshRomStealthKernelUids" in ams_txt:
            res.append(PatchResult("services.AMS.kernel_sync", str(ams), "ALREADY", "Marker 'refreshRomStealthKernelUids' present", f"{REF_DIR}/fwb_ActivityManagerService.patch"))
        else:
            last_brace = ams_txt.rfind("}")
            if last_brace != -1:
                if dry_run:
                    res.append(PatchResult("services.AMS.kernel_sync", str(ams), "DRY_RUN", "Would inject AMS stealth kernel UID sync methods", f"{REF_DIR}/fwb_ActivityManagerService.patch"))
                else:
                    from tools_common import ensure_unix_write
                    ensure_unix_write(ams, ams_txt[:last_brace] + AMS_STEALTH_METHODS + "\n" + ams_txt[last_brace:])
                    res.append(PatchResult("services.AMS.kernel_sync", str(ams), "APPLIED", "Injected AMS stealth kernel UID sync methods", f"{REF_DIR}/fwb_ActivityManagerService.patch"))
            else:
                res.append(PatchResult("services.AMS.kernel_sync", str(ams), "NEEDS_PORT", "No closing brace in ActivityManagerService.java", f"{REF_DIR}/fwb_ActivityManagerService.patch"))
    else:
        res.append(PatchResult("services.AMS.kernel_sync", str(ams), "MISSING", "Target file not found", f"{REF_DIR}/fwb_ActivityManagerService.patch"))

    # 7. AdbService & AdbDebuggingManager (Auto-ADB)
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

    # 8. ProcessList.java: propagate isolatedProcess UID -> owner UID to /proc/stealth_uid_map
    pl = fwb / "services/core/java/com/android/server/am/ProcessList.java"
    if pl.is_file():
        res.append(apply_anchor_variants(
            pl,
            "services.ProcessList.isolated_add",
            "/* rom_stealth_isolated_add */",
            [
                (
                    "aosp10..14-mIsolatedProcesses-put",
                    "        if (proc.isolated) {\n            mIsolatedProcesses.put(proc.uid, proc);\n        }",
                    "        if (proc.isolated) {\n            mIsolatedProcesses.put(proc.uid, proc);\n            /* rom_stealth_isolated_add */\n            if (proc.info != null && proc.info.uid >= Process.FIRST_APPLICATION_UID) {\n                try (java.io.FileOutputStream fos = new java.io.FileOutputStream(\"/proc/stealth_uid_map\")) {\n                    String line = \"iso:\" + proc.uid + \":\" + proc.info.uid + \"\\n\";\n                    fos.write(line.getBytes(java.nio.charset.StandardCharsets.UTF_8));\n                } catch (Throwable ignored) {}\n            }\n        }",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            pl,
            "services.ProcessList.isolated_remove",
            "/* rom_stealth_isolated_del */",
            [
                (
                    "aosp10..14-mIsolatedProcesses-remove",
                    "        mIsolatedProcesses.remove(uid);",
                    "        /* rom_stealth_isolated_del */\n        if (mIsolatedProcesses.get(uid) != null) {\n            try (java.io.FileOutputStream fos = new java.io.FileOutputStream(\"/proc/stealth_uid_map\")) {\n                String line = \"iso_del:\" + uid + \"\\n\";\n                fos.write(line.getBytes(java.nio.charset.StandardCharsets.UTF_8));\n            } catch (Throwable ignored) {}\n        }\n        mIsolatedProcesses.remove(uid);",
                ),
            ],
            dry_run=dry_run,
        ))

    # 9. GnssLocationProvider.java: suppress real GNSS/NMEA/SvStatus/Measurements/Navigation/Batch while StealthLocation mock is active
    glp = fwb / "services/core/java/com/android/server/location/GnssLocationProvider.java"
    if not glp.is_file():
        glp = fwb / "services/core/java/com/android/server/location/gnss/GnssLocationProvider.java"
    if glp.is_file():
        glp_txt = glp.read_text(encoding="utf-8", errors="ignore")
        if "private void handleReportLocation(boolean hasLatLong, Location location) {" in glp_txt:
            res.append(apply_anchor_variants(
                glp,
                "services.GnssLocationProvider.reportLocation",
                "/* rom_stealth_gnss_loc */",
                [
                    (
                        "aosp10..11-handleReportLocation",
                        "    private void handleReportLocation(boolean hasLatLong, Location location) {\n        if (location.hasSpeed()) {",
                        "    private void handleReportLocation(boolean hasLatLong, Location location) {\n        /* rom_stealth_gnss_loc */\n        if (com.android.server.LocationManagerService.isStealthMockActiveInternal()) {\n            return;\n        }\n        if (location.hasSpeed()) {",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "private void handleReportSvStatus(SvStatusInfo info) {" in glp_txt:
            res.append(apply_anchor_variants(
                glp,
                "services.GnssLocationProvider.reportSvStatus",
                "/* rom_stealth_gnss_sv */",
                [
                    (
                        "aosp10..11-handleReportSvStatus",
                        "    private void handleReportSvStatus(SvStatusInfo info) {\n        mGnssStatusListenerHelper.onSvStatusChanged(",
                        "    private void handleReportSvStatus(SvStatusInfo info) {\n        /* rom_stealth_gnss_sv */\n        if (com.android.server.LocationManagerService.isStealthMockActiveInternal()) {\n            return;\n        }\n        mGnssStatusListenerHelper.onSvStatusChanged(",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "private void reportNmea(long timestamp) {" in glp_txt:
            res.append(apply_anchor_variants(
                glp,
                "services.GnssLocationProvider.reportNmea",
                "/* rom_stealth_gnss_nmea */",
                [
                    (
                        "aosp10..11-reportNmea",
                        "    @NativeEntryPoint\n    private void reportNmea(long timestamp) {\n        if (!mItarSpeedLimitExceeded) {",
                        "    @NativeEntryPoint\n    private void reportNmea(long timestamp) {\n        /* rom_stealth_gnss_nmea */\n        if (!mItarSpeedLimitExceeded\n                && !com.android.server.LocationManagerService.isStealthMockActiveInternal()) {",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "private void reportMeasurementData(GnssMeasurementsEvent event) {" in glp_txt:
            res.append(apply_anchor_variants(
                glp,
                "services.GnssLocationProvider.reportMeasurementData",
                "/* rom_stealth_gnss_meas */",
                [
                    (
                        "aosp10..11-reportMeasurementData",
                        "    @NativeEntryPoint\n    private void reportMeasurementData(GnssMeasurementsEvent event) {\n        if (!mItarSpeedLimitExceeded) {",
                        "    @NativeEntryPoint\n    private void reportMeasurementData(GnssMeasurementsEvent event) {\n        /* rom_stealth_gnss_meas */\n        if (!mItarSpeedLimitExceeded\n                && !com.android.server.LocationManagerService.isStealthMockActiveInternal()) {",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "private void reportNavigationMessage(GnssNavigationMessage event) {" in glp_txt:
            res.append(apply_anchor_variants(
                glp,
                "services.GnssLocationProvider.reportNavigationMessage",
                "/* rom_stealth_gnss_nav */",
                [
                    (
                        "aosp10..11-reportNavigationMessage",
                        "    @NativeEntryPoint\n    private void reportNavigationMessage(GnssNavigationMessage event) {\n        if (!mItarSpeedLimitExceeded) {",
                        "    @NativeEntryPoint\n    private void reportNavigationMessage(GnssNavigationMessage event) {\n        /* rom_stealth_gnss_nav */\n        if (!mItarSpeedLimitExceeded\n                && !com.android.server.LocationManagerService.isStealthMockActiveInternal()) {",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "private void reportLocationBatch(Location[] locationArray) {" in glp_txt:
            res.append(apply_anchor_variants(
                glp,
                "services.GnssLocationProvider.reportLocationBatch",
                "/* rom_stealth_gnss_batch */",
                [
                    (
                        "aosp10..11-reportLocationBatch",
                        "    @NativeEntryPoint\n    private void reportLocationBatch(Location[] locationArray) {\n        List<Location> locations = new ArrayList<>(Arrays.asList(locationArray));",
                        "    @NativeEntryPoint\n    private void reportLocationBatch(Location[] locationArray) {\n        /* rom_stealth_gnss_batch */\n        if (com.android.server.LocationManagerService.isStealthMockActiveInternal()) {\n            return;\n        }\n        List<Location> locations = new ArrayList<>(Arrays.asList(locationArray));",
                    ),
                ],
                dry_run=dry_run,
            ))

    # 10. TelephonyRegistry.java: suppress real cell tower broadcasts to non-core listeners while StealthLocation mock is active
    tr = fwb / "services/core/java/com/android/server/TelephonyRegistry.java"
    if tr.is_file():
        tr_txt = tr.read_text(encoding="utf-8", errors="ignore")
        if "private final Context mContext;" in tr_txt and "Integer.toHexString(events)" in tr_txt:
            res.append(apply_anchor_variants(
                tr,
                "services.TelephonyRegistry.stealth_cell_helper",
                "shouldSuppressCellLocationForStealth(",
                [
                    (
                        "aosp10..11-Record-helper",
                        """                    + " events=" + Integer.toHexString(events) + "}";
        }
    }

    private final Context mContext;""",
                        """                    + " events=" + Integer.toHexString(events) + "}";
        }
    }

    private static boolean shouldSuppressCellLocationForStealth(Record r) {
        if (r == null || !LocationManagerService.isStealthMockActiveInternal()) {
            return false;
        }
        String pkg = r.callingPackage;
        if ("android".equals(pkg)
                || "com.android.phone".equals(pkg)
                || "com.android.systemui".equals(pkg)
                || "com.android.settings".equals(pkg)
                || "com.android.server.telecom".equals(pkg)) {
            return false;
        }
        return true;
    }

    private final Context mContext;""",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "r.callback.onCellInfoChanged(cellInfo);" in tr_txt:
            res.append(apply_anchor_variants(
                tr,
                "services.TelephonyRegistry.notifyCellInfo",
                "/* rom_stealth_tr_cell_info */",
                [
                    (
                        "aosp10..11-notifyCellInfo",
                        "                            r.callback.onCellInfoChanged(cellInfo);",
                        "                            /* rom_stealth_tr_cell_info */\n                            r.callback.onCellInfoChanged(shouldSuppressCellLocationForStealth(r)\n                                    ? java.util.Collections.emptyList()\n                                    : cellInfo);",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "r.callback.onCellLocationChanged(new Bundle(cellLocation));" in tr_txt:
            res.append(apply_anchor_variants(
                tr,
                "services.TelephonyRegistry.notifyCellLocation",
                "/* rom_stealth_tr_cell_loc */",
                [
                    (
                        "aosp10..11-notifyCellLocation",
                        "                            r.callback.onCellLocationChanged(new Bundle(cellLocation));",
                        "                            /* rom_stealth_tr_cell_loc */\n                            if (!shouldSuppressCellLocationForStealth(r)) {\n                                r.callback.onCellLocationChanged(new Bundle(cellLocation));\n                            }",
                    ),
                ],
                dry_run=dry_run,
            ))

    # 11. LocationManagerService.java (A10-11): passive passthrough + mock gps/network provider settings sync
    if lms.is_file():
        lms_txt = lms.read_text(encoding="utf-8", errors="ignore")
        if "if (mStealthMockActive && mStealthMockLocation != null && !provider.isMock()) {" in lms_txt:
            res.append(apply_anchor_variants(
                lms,
                "services.LocationManagerService.passive_passthrough",
                "!provider.isPassiveLocked()",
                [
                    (
                        "aosp10..11-allow-passive-mock",
                        "        if (mStealthMockActive && mStealthMockLocation != null && !provider.isMock()) {",
                        "        if (mStealthMockActive && mStealthMockLocation != null\n                && !provider.isMock() && !provider.isPassiveLocked()) {",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "if (mIsManagedBySettings) {" in lms_txt and "LOCATION_PROVIDERS_ALLOWED" in lms_txt:
            res.append(apply_anchor_variants(
                lms,
                "services.LocationManagerService.mock_providers_allowed",
                "(isMock() && (GPS_PROVIDER.equals(mName) || NETWORK_PROVIDER.equals(mName)))",
                [
                    (
                        "aosp10..11-keep-providers-allowed-for-mock",
                        "            if (mIsManagedBySettings) {",
                        "            if (mIsManagedBySettings\n                    || (isMock() && (GPS_PROVIDER.equals(mName) || NETWORK_PROVIDER.equals(mName)))) {",
                    ),
                ],
                dry_run=dry_run,
            ))

    # 13. AppBackupUtils.java: exclude enrolled multi-profile apps from Google Auto Backup (v39.6)
    abu = fwb / "services/backup/java/com/android/server/backup/utils/AppBackupUtils.java"
    if abu.is_file():
        res.append(apply_anchor_variants(
            abu,
            "services.AppBackupUtils.exclude_stealth",
            "rom_stealth_ssaid_",
            [
                (
                    "aosp10..14-appIsEligibleForBackup",
                    "        if ((app.flags & ApplicationInfo.FLAG_ALLOW_BACKUP) == 0) {\n            return false;\n        }\n\n        // 2. they run as a system-level uid",
                    "        if ((app.flags & ApplicationInfo.FLAG_ALLOW_BACKUP) == 0) {\n            return false;\n        }\n        // 1b. ROM Stealth: exclude multi-profile enrolled apps from Google Auto Backup\n        if (app.packageName != null && !UserHandle.isCore(app.uid)) {\n            try {\n                android.app.Application sysApp = android.app.ActivityThread.currentApplication();\n                if (sysApp != null) {\n                    String ssaid = android.provider.Settings.Secure.getString(\n                            sysApp.getContentResolver(), \"rom_stealth_ssaid_\" + app.packageName);\n                    if (ssaid != null && !ssaid.isEmpty()) {\n                        return false;\n                    }\n                }\n            } catch (Throwable ignored) {\n            }\n        }\n\n        // 2. they run as a system-level uid",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/Grab_Credolab_MultiProfile_v396.patch",
        ))

    return res


def audit_services(env: AospEnvironment) -> List[PatchResult]:
    fwb = env.aosp_root / "frameworks/base"
    res = [
        audit_marker(fwb / "packages/SettingsProvider/src/com/android/providers/settings/SettingsProvider.java", "services.SettingsProvider.live_ssaid", "rom_stealth_ssaid_"),
        audit_marker(fwb / "packages/SettingsProvider/src/com/android/providers/settings/SettingsProvider.java", "services.SettingsProvider.hide_dev", "isStealthAbsentDevKey"),
        audit_marker(fwb / "packages/SettingsProvider/src/com/android/providers/settings/SettingsProvider.java", "services.SettingsProvider.mock", "isStealthMockSettingKey"),
        audit_marker(fwb / "services/accessibility/java/com/android/server/accessibility/AccessibilityManagerService.java", "services.A11y", "shouldHideAccessibilityForCaller"),
        audit_marker(fwb / "services/core/java/com/android/server/am/ActivityManagerService.java", "services.AMS.usb_sanitize", "android.intent.action.BATTERY_CHANGED"),
        audit_marker(fwb / "services/core/java/com/android/server/am/ActivityManagerService.java", "services.AMS.kernel_sync", "refreshRomStealthKernelUids"),
        audit_marker(fwb / "services/core/java/com/android/server/am/ActivityManagerService.java", "services.AMS.iso_storage", "KEY_ISO_STORAGE_APPS"),
        audit_marker(fwb / "services/core/java/com/android/server/am/ActivityManagerService.java", "services.AMS.strict_applist", "KEY_STRICT_APPLIST_APPS"),
        audit_marker(fwb / "services/core/java/com/android/server/adb/AdbService.java", "services.AdbService", "RomStealth.KEY_AUTO_ADB"),
        audit_marker(fwb / "services/core/java/com/android/server/adb/AdbDebuggingManager.java", "services.AdbDebuggingManager", "Auto-approving ADB host key"),
        audit_marker(fwb / "services/core/java/com/android/server/am/ProcessList.java", "services.ProcessList.isolated_add", "rom_stealth_isolated_add"),
        audit_marker(fwb / "services/core/java/com/android/server/am/ProcessList.java", "services.ProcessList.isolated_remove", "rom_stealth_isolated_del"),
    ]
    lms = fwb / "services/core/java/com/android/server/location/LocationManagerService.java"
    if not lms.is_file():
        lms = fwb / "services/core/java/com/android/server/LocationManagerService.java"
    mlp = fwb / "services/core/java/com/android/server/location/provider/MockLocationProvider.java"
    appops = fwb / "services/core/java/com/android/server/appop/AppOpsService.java"
    if mlp.is_file():
        res.append(audit_marker(mlp, "services.MockLocationProvider.clear_mock", "rom_stealth_clear_mock_a12"))
    elif lms.is_file():
        res.append(audit_marker(lms, "services.LocationManagerService.clear_mock", "rom_stealth_clear_mock_a10"))
    if lms.is_file():
        res.append(audit_marker(lms, "services.LocationManagerService.gps_props", "rom_stealth_gps_provider_props"))
        res.append(audit_marker(lms, "services.LocationManagerService.hide_test_providers", "isStandardLocationProvider"))
    if appops.is_file():
        res.append(audit_marker(appops, "services.AppOpsService.hide_mock_op", "rom_stealth_hide_mock_appop"))
    glp = fwb / "services/core/java/com/android/server/location/GnssLocationProvider.java"
    if not glp.is_file():
        glp = fwb / "services/core/java/com/android/server/location/gnss/GnssLocationProvider.java"
    if glp.is_file():
        res.append(audit_marker(glp, "services.GnssLocationProvider.stealth_suppress", "isStealthMockActiveInternal"))
    tr = fwb / "services/core/java/com/android/server/TelephonyRegistry.java"
    if tr.is_file():
        res.append(audit_marker(tr, "services.TelephonyRegistry.stealth_cell_suppress", "shouldSuppressCellLocationForStealth"))
    if env.pms_filter_path:
        if env.pms_kind == "computer-a13+":
            res.append(audit_marker(env.pms_filter_path, "services.PMS", "rom_stealth_a13_filter_app"))
        else:
            res.append(audit_marker(env.pms_filter_path, "services.PMS", "isCallerInRomStealthAppListLPr"))
            res.append(audit_marker(env.pms_filter_path, "services.PMS.PostResolutionFilter", "rom_stealth_post_resolution_filter"))
    abu = fwb / "services/backup/java/com/android/server/backup/utils/AppBackupUtils.java"
    if abu.is_file():
        res.append(audit_marker(abu, "services.AppBackupUtils.exclude_stealth", "rom_stealth_ssaid_"))
    return res
