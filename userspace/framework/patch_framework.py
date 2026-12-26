#!/usr/bin/env python3
"""
Installs RomStealth.java & StealthProfileHook.java and hooks core framework classes:
ActivityThread, ApplicationPackageManager, Build, SystemProperties, Settings,
TelephonyManager, and AccountManager.
"""

from pathlib import Path
from typing import List

from tools_common import (
    AospEnvironment,
    PatchResult,
    REPO_ROOT,
    apply_anchor_variants,
    audit_marker,
    copy_file_idempotent,
)


REF_DIR = "userspace/patches/reference-aosp10"


def apply_framework(env: AospEnvironment, dry_run: bool = False) -> List[PatchResult]:
    fwb = env.aosp_root / "frameworks/base"
    if not fwb.is_dir():
        return [PatchResult("framework", str(fwb), "MISSING", "frameworks/base not found")]
    res: List[PatchResult] = []

    # 1. Install standalone framework stealth classes
    res.append(copy_file_idempotent(
        REPO_ROOT / "userspace/framework/RomStealth.java",
        fwb / "core/java/android/os/RomStealth.java",
        "framework.RomStealth",
        dry_run=dry_run,
    ))
    res.append(copy_file_idempotent(
        REPO_ROOT / "userspace/framework/StealthProfileHook.java",
        fwb / "core/java/android/app/StealthProfileHook.java",
        "framework.StealthProfileHook",
        dry_run=dry_run,
    ))

    # 2. ActivityThread.java: applyForPackage + AndroidOs path guard/redirect
    at = fwb / "core/java/android/app/ActivityThread.java"
    res.append(apply_anchor_variants(
        at,
        "framework.ActivityThread.apply",
        "StealthProfileHook.applyForPackage(",
        [
            (
                "aosp10..13-handleBindApplication",
                "        Process.setStartTimes(SystemClock.elapsedRealtime(), SystemClock.uptimeMillis());\n\n        mBoundApplication = data;",
                "        Process.setStartTimes(SystemClock.elapsedRealtime(), SystemClock.uptimeMillis());\n\n        if (data != null && data.appInfo != null) {\n            StealthProfileHook.applyForPackage(data.appInfo.packageName);\n        }\n        mBoundApplication = data;",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_ActivityThread.patch",
    ))
    res.append(apply_anchor_variants(
        at,
        "framework.ActivityThread.AndroidOs",
        "StealthProfileHook.resolveStealthPath(",
        [
            (
                "aosp10-AndroidOs",
                """        @Override
        public boolean access(String path, int mode) throws ErrnoException {
            if (path != null && path.startsWith(DEPRECATE_DATA_PREFIX)) {""",
                """        @Override
        public boolean access(String path, int mode) throws ErrnoException {
            String sp = StealthProfileHook.resolveStealthPath(path);
            if (StealthProfileHook.BLOCK_PATH.equals(sp)) {
                throw new ErrnoException("access", OsConstants.ENOENT);
            }
            if (sp != null) {
                path = sp;
            }
            if (path != null && path.startsWith(DEPRECATE_DATA_PREFIX)) {""",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_ActivityThread.patch",
    ))

    # 3. ApplicationPackageManager.java: OEM-coherent X.509 platform signer & pkg filter
    apm = fwb / "core/java/android/app/ApplicationPackageManager.java"
    res.append(apply_anchor_variants(
        apm,
        "framework.APM.getPackageInfoAsUser",
        "StealthProfileHook.filterPackageInfo(pi.packageName, pi);",
        [
            (
                "aosp10..12-getPackageInfoAsUser",
                """            PackageInfo pi = mPM.getPackageInfo(packageName,
                    updateFlagsForPackage(flags, userId), userId);
            if (pi != null) {
                return pi;
            }""",
                """            PackageInfo pi = mPM.getPackageInfo(packageName,
                    updateFlagsForPackage(flags, userId), userId);
            if (pi != null) {
                StealthProfileHook.filterPackageInfo(pi.packageName, pi);
                return pi;
            }""",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_ApplicationPackageManager.patch",
    ))

    res.append(apply_anchor_variants(
        apm,
        "framework.APM.getInstallerPackageName",
        "StealthProfileHook.getSpoofedInstallerPackageName(",
        [
            (
                "aosp10..12-getInstallerPackageName",
                "    public String getInstallerPackageName(String packageName) {\n        try {\n            return mPM.getInstallerPackageName(packageName);",
                "    public String getInstallerPackageName(String packageName) {\n        try {\n            return StealthProfileHook.getSpoofedInstallerPackageName(packageName, mPM.getInstallerPackageName(packageName));",
            ),
        ],
        dry_run=dry_run,
    ))

    # 4. Build.java: getSerial() & getRadioVersion()
    bld = fwb / "core/java/android/os/Build.java"
    res.append(apply_anchor_variants(
        bld,
        "framework.Build.getSerial",
        "StealthProfileHook.getSpoofedSerial()",
        [
            (
                "aosp10..14-getSerial",
                "    public static String getSerial() {\n        IDeviceIdentifiersPolicyService service =",
                "    public static String getSerial() {\n        String stealthSerial = android.app.StealthProfileHook.getSpoofedSerial();\n        if (stealthSerial != null) {\n            return stealthSerial;\n        }\n        IDeviceIdentifiersPolicyService service =",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_Build.patch",
    ))
    res.append(apply_anchor_variants(
        bld,
        "framework.Build.getRadioVersion",
        "StealthProfileHook.getSpoofedRadioVersion()",
        [
            (
                "aosp10..14-getRadioVersion",
                "    public static String getRadioVersion() {\n        String propVal = SystemProperties.get(TelephonyProperties.PROPERTY_BASEBAND_VERSION);",
                "    public static String getRadioVersion() {\n        String stealthRadio = android.app.StealthProfileHook.getSpoofedRadioVersion();\n        if (stealthRadio != null) {\n            return stealthRadio;\n        }\n        String propVal = SystemProperties.get(TelephonyProperties.PROPERTY_BASEBAND_VERSION);",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_Build.patch",
    ))

    # 5. SystemProperties.java: get(key) & get(key, def)
    sp = fwb / "core/java/android/os/SystemProperties.java"
    res.append(apply_anchor_variants(
        sp,
        "framework.SystemProperties.get",
        "StealthProfileHook.filterSystemProperty(key, native_get(key))",
        [
            (
                "aosp10..14-get1",
                "    public static String get(@NonNull String key) {\n        if (TRACK_KEY_ACCESS) onKeyAccess(key);\n        return native_get(key);\n    }",
                "    public static String get(@NonNull String key) {\n        if (TRACK_KEY_ACCESS) onKeyAccess(key);\n        return android.app.StealthProfileHook.filterSystemProperty(key, native_get(key));\n    }",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_SystemProperties.patch",
    ))
    res.append(apply_anchor_variants(
        sp,
        "framework.SystemProperties.getDef",
        "StealthProfileHook.filterSystemProperty(key, native_get(key, def))",
        [
            (
                "aosp10..14-get2",
                "    public static String get(@NonNull String key, @Nullable String def) {\n        if (TRACK_KEY_ACCESS) onKeyAccess(key);\n        return native_get(key, def);\n    }",
                "    public static String get(@NonNull String key, @Nullable String def) {\n        if (TRACK_KEY_ACCESS) onKeyAccess(key);\n        return android.app.StealthProfileHook.filterSystemProperty(key, native_get(key, def));\n    }",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_SystemProperties.patch",
    ))

    # 6. Settings.java: Secure.getStringForUser & System.getStringForUser
    st = fwb / "core/java/android/provider/Settings.java"
    res.append(apply_anchor_variants(
        st,
        "framework.Settings.Secure",
        "android.app.StealthProfileHook.filterSettingForCallingUid(\n                    name, sNameValueCache.getStringForUser(resolver, name, userHandle))",
        [
            (
                "aosp10..12-Secure.getStringForUser",
                """                        throw new SecurityException("Settings.Secure." + name
                                + " is deprecated and no longer accessible."
                                + " See API documentation for potential replacements.");
                    }
                }
            }

            return sNameValueCache.getStringForUser(resolver, name, userHandle);""",
                """                        throw new SecurityException("Settings.Secure." + name
                                + " is deprecated and no longer accessible."
                                + " See API documentation for potential replacements.");
                    }
                }
            }

            return android.app.StealthProfileHook.filterSettingForCallingUid(
                    name, sNameValueCache.getStringForUser(resolver, name, userHandle));""",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_Settings.patch",
    ))

    # 7. TelephonyManager.java: IMEI, TAC, MEID, ManufacturerCode, ICCID, IMSI
    tm = fwb / "telephony/java/android/telephony/TelephonyManager.java"
    res.append(apply_anchor_variants(
        tm,
        "framework.TelephonyManager",
        "StealthProfileHook.getSpoofedImei(",
        [
            (
                "aosp10-getImei",
                "    public String getImei(int slotIndex) {\n        ITelephony telephony = getITelephony();",
                "    public String getImei(int slotIndex) {\n        if (android.app.StealthProfileHook.isSpoofed()) {\n            return android.app.StealthProfileHook.getSpoofedImei(slotIndex);\n        }\n        ITelephony telephony = getITelephony();",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_TelephonyManager.patch",
    ))

    res.append(apply_anchor_variants(
        tm,
        "framework.TelephonyManager.getMeid",
        'meid.matches("^0+$")',
        [
            (
                "aosp10-getMeid-zero-guard",
                "        try {\n            return telephony.getMeidForSlot(slotIndex, getOpPackageName());",
                "        try {\n            String meid = telephony.getMeidForSlot(slotIndex, getOpPackageName());\n            if (meid != null && meid.matches(\"^0+$\")) return null;\n            return meid;",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_TelephonyManager.patch",
    ))
    res.append(apply_anchor_variants(
        tm,
        "framework.TelephonyManager.getAllCellInfo",
        "StealthProfileHook.shouldIsolateScans()",
        [
            (
                "aosp10-getAllCellInfo",
                "    public List<CellInfo> getAllCellInfo() {\n        try {",
                "    public List<CellInfo> getAllCellInfo() {\n        if (android.app.StealthProfileHook.shouldIsolateScans()) {\n            return java.util.Collections.emptyList();\n        }\n        try {",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_TelephonyManager.patch",
    ))

    # 8. AccountManager.java
    am = fwb / "core/java/android/accounts/AccountManager.java"
    res.append(apply_anchor_variants(
        am,
        "framework.AccountManager",
        "StealthProfileHook.filterAccounts(",
        [
            (
                "aosp10..14-getAccountsForPackage",
                "return mService.getAccountsForPackage(packageName, uid, mContext.getOpPackageName());",
                "return android.app.StealthProfileHook.filterAccounts(mService.getAccountsForPackage(packageName, uid, mContext.getOpPackageName()));",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_AccountManager.patch",
    ))

    # 9. WifiInfo.java: per-profile isolated SSID, BSSID & MAC address
    wi = fwb / "wifi/java/android/net/wifi/WifiInfo.java"
    if wi.is_file():
        res.append(apply_anchor_variants(
            wi,
            "framework.WifiInfo.getSSID",
            "StealthProfileHook.getSpoofedWifiSsid()",
            [
                (
                    "aosp10..12-getSSID",
                    "    public String getSSID() {\n        if (mWifiSsid != null) {",
                    "    public String getSSID() {\n        String ss = android.app.StealthProfileHook.getSpoofedWifiSsid();\n        if (ss != null && mWifiSsid != null) return ss;\n        if (mWifiSsid != null) {",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            wi,
            "framework.WifiInfo.getBSSID",
            "StealthProfileHook.getSpoofedWifiBssid()",
            [
                (
                    "aosp10..12-getBSSID",
                    "    public String getBSSID() {\n        return mBSSID;\n    }",
                    "    public String getBSSID() {\n        String sb = android.app.StealthProfileHook.getSpoofedWifiBssid();\n        if (sb != null && mBSSID != null) return sb;\n        return mBSSID;\n    }",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            wi,
            "framework.WifiInfo.getMacAddress",
            "StealthProfileHook.getSpoofedWifiMac()",
            [
                (
                    "aosp10..12-getMacAddress",
                    "    public String getMacAddress() {\n        return mMacAddress;\n    }",
                    "    public String getMacAddress() {\n        String sm = android.app.StealthProfileHook.getSpoofedWifiMac();\n        if (sm != null) return sm;\n        return mMacAddress;\n    }",
                ),
            ],
            dry_run=dry_run,
        ))

    # 10. WifiManager.java: isolate nearby AP scan results for spoofed profiles
    wm = fwb / "wifi/java/android/net/wifi/WifiManager.java"
    if wm.is_file():
        res.append(apply_anchor_variants(
            wm,
            "framework.WifiManager.getScanResults",
            "StealthProfileHook.shouldIsolateScans()",
            [
                (
                    "aosp10-getScanResults",
                    "    public List<ScanResult> getScanResults() {\n        android.util.SeempLog.record(55);",
                    "    public List<ScanResult> getScanResults() {\n        if (android.app.StealthProfileHook.shouldIsolateScans()) {\n            return java.util.Collections.emptyList();\n        }\n        android.util.SeempLog.record(55);",
                ),
                (
                    "aosp10-clean-getScanResults",
                    "    public List<ScanResult> getScanResults() {\n        try {",
                    "    public List<ScanResult> getScanResults() {\n        if (android.app.StealthProfileHook.shouldIsolateScans()) {\n            return java.util.Collections.emptyList();\n        }\n        try {",
                ),
            ],
            dry_run=dry_run,
        ))

    # 11. KeyguardManager.java: prevent DeviceNotSecure (30006) on unlocked test devices
    km = fwb / "core/java/android/app/KeyguardManager.java"
    if km.is_file():
        res.append(apply_anchor_variants(
            km,
            "framework.KeyguardManager.isDeviceSecure",
            "StealthProfileHook.shouldForceDeviceSecure()",
            [
                (
                    "aosp10..12-isDeviceSecure",
                    "    public boolean isDeviceSecure() {\n        return isDeviceSecure(mContext.getUserId());\n    }",
                    "    public boolean isDeviceSecure() {\n        if (StealthProfileHook.shouldForceDeviceSecure()) return true;\n        return isDeviceSecure(mContext.getUserId());\n    }",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            km,
            "framework.KeyguardManager.isKeyguardSecure",
            "StealthProfileHook.shouldForceDeviceSecure()",
            [
                (
                    "aosp10..12-isKeyguardSecure",
                    "    public boolean isKeyguardSecure() {\n        try {\n            return mWM.isKeyguardSecure(mContext.getUserId());",
                    "    public boolean isKeyguardSecure() {\n        if (StealthProfileHook.shouldForceDeviceSecure()) return true;\n        try {\n            return mWM.isKeyguardSecure(mContext.getUserId());",
                ),
            ],
            dry_run=dry_run,
        ))

    # 12. Sensor.java: normalize QTI vendor string when spoofed to non-Qualcomm brand
    sn = fwb / "core/java/android/hardware/Sensor.java"
    if sn.is_file():
        res.append(apply_anchor_variants(
            sn,
            "framework.Sensor.getVendor",
            "StealthProfileHook.getSpoofedSensorVendor(",
            [
                (
                    "aosp10..14-getVendor",
                    "    public String getVendor() {\n        return mVendor;\n    }",
                    "    public String getVendor() {\n        return android.app.StealthProfileHook.getSpoofedSensorVendor(mVendor);\n    }",
                ),
            ],
            dry_run=dry_run,
        ))

    # 13. MediaDrm.java + android_media_MediaDrm.cpp: per-profile Widevine deviceUniqueId & L1
    md_j = fwb / "media/java/android/media/MediaDrm.java"
    md_c = fwb / "media/jni/android_media_MediaDrm.cpp"
    if md_j.is_file() and md_c.is_file():
        res.append(apply_anchor_variants(
            md_j,
            "framework.MediaDrm.java",
            "StealthProfileHook.getSpoofedWidevineId()",
            [
                (
                    "aosp10-MediaDrm-wrappers",
                    "    public native String getPropertyString(@NonNull String propertyName);",
                    "    public String getPropertyString(@NonNull String propertyName) {\n        return android.app.StealthProfileHook.getSpoofedDrmPropertyString(propertyName, native_getPropertyString(propertyName));\n    }\n    private native String native_getPropertyString(@NonNull String propertyName);",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            md_j,
            "framework.MediaDrm.java.bytes",
            "native_getPropertyByteArray(",
            [
                (
                    "aosp10-MediaDrm-bytes",
                    "    public native byte[] getPropertyByteArray(String propertyName);",
                    "    public byte[] getPropertyByteArray(String propertyName) {\n        if (\"deviceUniqueId\".equals(propertyName)) {\n            byte[] sw = android.app.StealthProfileHook.getSpoofedWidevineId();\n            if (sw != null) return sw;\n        }\n        return native_getPropertyByteArray(propertyName);\n    }\n    private native byte[] native_getPropertyByteArray(String propertyName);",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            md_c,
            "framework.MediaDrm.jni",
            '"native_getPropertyByteArray"',
            [
                (
                    "aosp10-MediaDrm-jni-table-spaced",
                    '    { "getPropertyString", "(Ljava/lang/String;)Ljava/lang/String;",\n      (void *)android_media_MediaDrm_getPropertyString },\n\n    { "getPropertyByteArray", "(Ljava/lang/String;)[B",\n      (void *)android_media_MediaDrm_getPropertyByteArray },',
                    '    { "native_getPropertyString", "(Ljava/lang/String;)Ljava/lang/String;",\n      (void *)android_media_MediaDrm_getPropertyString },\n\n    { "native_getPropertyByteArray", "(Ljava/lang/String;)[B",\n      (void *)android_media_MediaDrm_getPropertyByteArray },',
                ),
                (
                    "aosp10-MediaDrm-jni-table",
                    '    { "getPropertyString", "(Ljava/lang/String;)Ljava/lang/String;",\n      (void *)android_media_MediaDrm_getPropertyString },\n    { "getPropertyByteArray", "(Ljava/lang/String;)[B",\n      (void *)android_media_MediaDrm_getPropertyByteArray },',
                    '    { "native_getPropertyString", "(Ljava/lang/String;)Ljava/lang/String;",\n      (void *)android_media_MediaDrm_getPropertyString },\n    { "native_getPropertyByteArray", "(Ljava/lang/String;)[B",\n      (void *)android_media_MediaDrm_getPropertyByteArray },',
                ),
            ],
            dry_run=dry_run,
        ))

    # 14. Debug.java: hide debugger state for enrolled stealth apps
    dbg = fwb / "core/java/android/os/Debug.java"
    if dbg.is_file():
        res.append(apply_anchor_variants(
            dbg,
            "framework.Debug.isDebuggerConnected",
            "StealthProfileHook.isEnrolled()",
            [
                (
                    "aosp10..14-isDebuggerConnected",
                    "    public static boolean isDebuggerConnected() {\n        return VMDebug.isDebuggerConnected();\n    }",
                    "    public static boolean isDebuggerConnected() {\n        if (android.app.StealthProfileHook.isEnrolled()) return false;\n        return VMDebug.isDebuggerConnected();\n    }",
                ),
            ],
            dry_run=dry_run,
        ))

    # 15. ContentResolver.java: per-profile GSF android_id isolation
    cr = fwb / "core/java/android/content/ContentResolver.java"
    if cr.is_file():
        res.append(apply_anchor_variants(
            cr,
            "framework.ContentResolver.gsf",
            "StealthProfileHook.maybeSpoofGsfCursor(",
            [
                (
                    "aosp10-query-cancellation",
                    "    public final @Nullable Cursor query(@RequiresPermission.Read @NonNull Uri uri,\n            @Nullable String[] projection, @Nullable String selection,\n            @Nullable String[] selectionArgs, @Nullable String sortOrder,\n            @Nullable CancellationSignal cancellationSignal) {\n        Bundle queryArgs = createSqlQueryBundle(selection, selectionArgs, sortOrder);",
                    "    public final @Nullable Cursor query(@RequiresPermission.Read @NonNull Uri uri,\n            @Nullable String[] projection, @Nullable String selection,\n            @Nullable String[] selectionArgs, @Nullable String sortOrder,\n            @Nullable CancellationSignal cancellationSignal) {\n        Cursor stealthGsf = android.app.StealthProfileHook.maybeSpoofGsfCursor(uri, selectionArgs);\n        if (stealthGsf != null) return stealthGsf;\n        Bundle queryArgs = createSqlQueryBundle(selection, selectionArgs, sortOrder);",
                ),
            ],
            dry_run=dry_run,
        ))

    return res


def audit_framework(env: AospEnvironment) -> List[PatchResult]:
    fwb = env.aosp_root / "frameworks/base"
    return [
        audit_marker(fwb / "core/java/android/os/RomStealth.java", "framework.RomStealth", "KEY_HIDE_DEV_APPS"),
        audit_marker(fwb / "core/java/android/app/StealthProfileHook.java", "framework.StealthProfileHook", "buildOemPlatformSignature"),
        audit_marker(fwb / "core/java/android/app/ActivityThread.java", "framework.ActivityThread", "StealthProfileHook.applyForPackage"),
        audit_marker(fwb / "core/java/android/app/ApplicationPackageManager.java", "framework.APM", "StealthProfileHook.filterPackageInfo"),
        audit_marker(fwb / "core/java/android/app/ApplicationPackageManager.java", "framework.APM.getInstallerPackageName", "getSpoofedInstallerPackageName"),
        audit_marker(fwb / "core/java/android/os/Build.java", "framework.Build", "getSpoofedSerial"),
        audit_marker(fwb / "core/java/android/os/Build.java", "framework.Build.getRadioVersion", "getSpoofedRadioVersion"),
        audit_marker(fwb / "core/java/android/os/SystemProperties.java", "framework.SystemProperties", "filterSystemProperty"),
        audit_marker(fwb / "core/java/android/provider/Settings.java", "framework.Settings", "filterSettingForCallingUid"),
        audit_marker(fwb / "telephony/java/android/telephony/TelephonyManager.java", "framework.TelephonyManager", "getSpoofedImei"),
        audit_marker(fwb / "telephony/java/android/telephony/TelephonyManager.java", "framework.TelephonyManager.getMeid", 'meid.matches("^0+$")'),
        audit_marker(fwb / "telephony/java/android/telephony/TelephonyManager.java", "framework.TelephonyManager.getAllCellInfo", "shouldIsolateScans"),
        audit_marker(fwb / "core/java/android/accounts/AccountManager.java", "framework.AccountManager", "filterAccounts"),
        audit_marker(fwb / "wifi/java/android/net/wifi/WifiInfo.java", "framework.WifiInfo", "getSpoofedWifiSsid"),
        audit_marker(fwb / "wifi/java/android/net/wifi/WifiManager.java", "framework.WifiManager", "shouldIsolateScans"),
        audit_marker(fwb / "core/java/android/app/KeyguardManager.java", "framework.KeyguardManager", "shouldForceDeviceSecure"),
        audit_marker(fwb / "core/java/android/hardware/Sensor.java", "framework.Sensor", "getSpoofedSensorVendor"),
        audit_marker(fwb / "media/java/android/media/MediaDrm.java", "framework.MediaDrm.java", "getSpoofedWidevineId"),
        audit_marker(fwb / "media/jni/android_media_MediaDrm.cpp", "framework.MediaDrm.jni", '"native_getPropertyByteArray"'),
        audit_marker(fwb / "core/java/android/os/Debug.java", "framework.Debug", "StealthProfileHook.isEnrolled()"),
        audit_marker(fwb / "core/java/android/content/ContentResolver.java", "framework.ContentResolver.gsf", "maybeSpoofGsfCursor"),
    ]
