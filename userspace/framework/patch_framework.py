#!/usr/bin/env python3
"""
Installs RomStealth.java & StealthProfileHook.java and hooks core framework classes:
ActivityThread, ApplicationPackageManager, Build, SystemProperties, Settings,
TelephonyManager, and AccountManager.
"""

from pathlib import Path
import re
from typing import List

from tools_common import (
    AospEnvironment,
    PatchResult,
    REPO_ROOT,
    apply_anchor_variants,
    audit_marker,
    copy_file_idempotent,
    ensure_unix_write,
)


REF_DIR = "userspace/patches/reference-aosp10"

_RX_JAVA_GMS_ATTEST_BLOCK = re.compile(
    r"(?:^[ \t]*//[^\n]*(?i:SafetyNet|Google Play Services|attestation|GMS)[^\n]*\n)?"
    r"^[ \t]*if\s*\([^\n]*\"com\.google\.android\.gms(?:\.unstable)?\"[^\n]*\)\s*"
    r"(?:\{\s*\n[ \t]*return\s+(?:KeymasterDefs\.KM_ERROR_UNIMPLEMENTED|-100)\s*;\s*\n[ \t]*\}|"
    r"return\s+(?:KeymasterDefs\.KM_ERROR_UNIMPLEMENTED|-100)\s*;)\s*\n?",
    re.MULTILINE,
)

_RX_CPP_AAID_GMS_BLOCK = re.compile(
    r"(?:^[ \t]*//[^\n]*(?i:SafetyNet|Google Play Services|attestation|GMS)[^\n]*\n)?"
    r"^[ \t]*if\s*\([^\n]*\"com\.google\.android\.gms(?:\.unstable)?\"[^\n]*\)\s*"
    r"(?:\{\s*\n[ \t]*return\s+(?:KM_ERROR_UNIMPLEMENTED|ErrorCode::UNIMPLEMENTED|-100)\s*;\s*\n[ \t]*\}|"
    r"return\s+(?:KM_ERROR_UNIMPLEMENTED|ErrorCode::UNIMPLEMENTED|-100)\s*;)\s*\n?",
    re.MULTILINE,
)

_RX_CPP_KSS_UNIMPL_WRAPPER = re.compile(
    r"([ \t]*)if\s*\(!asn1_attestation_id_result\.isOk\(\)\)\s*\{\s*\n"
    r"[ \t]*if\s*\(asn1_attestation_id_result\.status\(\)\s*==\s*KM_ERROR_UNIMPLEMENTED\)\s*\{\s*\n"
    r"[ \t]*return\s+KeyStoreServiceReturnCode\(KM_ERROR_UNIMPLEMENTED\);\s*\n"
    r"[ \t]*\}\s*else\s*\{\s*\n"
    r"[ \t]*ALOGE\(\"failed to gather attestation_id\"\);\s*\n"
    r"(?:[ \t]*//[^\n]*\n)?"
    r"[ \t]*asn1_attestation_id_result\s*=\s*std::vector<uint8_t>\(\);\s*\n"
    r"[ \t]*\}\s*\n"
    r"[ \t]*\}",
    re.MULTILINE,
)


def _clean_regex_block(
    target: Path,
    component: str,
    rx: re.Pattern,
    replacement: str,
    dry_run: bool,
    detail_found: str,
) -> PatchResult:
    txt = target.read_text(encoding="utf-8", errors="ignore")
    matches = list(rx.finditer(txt))
    if not matches:
        return PatchResult(component, str(target), "ALREADY", "No hardcoded GMS key attestation block present")
    if dry_run:
        return PatchResult(component, str(target), "DRY_RUN", f"Would remove {len(matches)} {detail_found}")
    updated = rx.sub(replacement, txt)
    ensure_unix_write(target, updated)
    return PatchResult(component, str(target), "APPLIED", f"Removed {len(matches)} {detail_found}")


def _clean_legacy_gms_attestation_blocks(env: AospEnvironment, dry_run: bool = False) -> List[PatchResult]:
    """
    Remove legacy 2020-2021 SafetyNet hacks that hardcode KM_ERROR_UNIMPLEMENTED (-100)
    for com.google.android.gms in Android 10/11 KeyStore.java and native keystore.
    Without removing these, TEESimulator / TrickyStore / AlwaysStrong never receive
    attestKey() Binder calls on affected custom ROMs.
    """
    res: List[PatchResult] = []
    ks_java = env.aosp_root / "frameworks/base/keystore/java/android/security/KeyStore.java"
    if ks_java.is_file():
        res.append(_clean_regex_block(
            ks_java,
            "framework.KeyStore.gms_attest_unblock",
            _RX_JAVA_GMS_ATTEST_BLOCK,
            "",
            dry_run=dry_run,
            detail_found="legacy GMS attestKey() -100 block(s)",
        ))

    ks_aaid = env.aosp_root / "system/security/keystore/keystore_attestation_id.cpp"
    if ks_aaid.is_file():
        res.append(_clean_regex_block(
            ks_aaid,
            "keystore.aaid.gms_attest_unblock",
            _RX_CPP_AAID_GMS_BLOCK,
            "",
            dry_run=dry_run,
            detail_found="legacy GMS gather_attestation_application_id() KM_ERROR_UNIMPLEMENTED block(s)",
        ))

    ks_svc = env.aosp_root / "system/security/keystore/key_store_service.cpp"
    if ks_svc.is_file():
        res.append(_clean_regex_block(
            ks_svc,
            "keystore.service.gms_attest_unblock",
            _RX_CPP_KSS_UNIMPL_WRAPPER,
            (
                r"\1if (!asn1_attestation_id_result.isOk()) {\n"
                r'\1    ALOGE("failed to gather attestation_id");\n'
                r"\1    // Couldn't get attestation ID; just use an empty one rather than failing.\n"
                r"\1    asn1_attestation_id_result = std::vector<uint8_t>();\n"
                r"\1}"
            ),
            dry_run=dry_run,
            detail_found="legacy KM_ERROR_UNIMPLEMENTED propagation wrapper(s)",
        ))
    return res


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

    # 2. ActivityThread.java: applyForPackage (A10-A14+) + AndroidOs path guard/redirect (access, open, stat)
    at = fwb / "core/java/android/app/ActivityThread.java"
    res.append(apply_anchor_variants(
        at,
        "framework.ActivityThread.apply",
        "StealthProfileHook.applyForPackage(",
        [
            (
                "aosp10..11-handleBindApplication",
                "        Process.setStartTimes(SystemClock.elapsedRealtime(), SystemClock.uptimeMillis());\n\n        mBoundApplication = data;",
                "        Process.setStartTimes(SystemClock.elapsedRealtime(), SystemClock.uptimeMillis());\n\n        if (data != null && data.appInfo != null) {\n            StealthProfileHook.applyForPackage(data.appInfo.packageName);\n        }\n        mBoundApplication = data;",
            ),
            (
                "aosp12-handleBindApplication",
                "        Process.setStartTimes(SystemClock.elapsedRealtime(), SystemClock.uptimeMillis());\n\n        AppCompatCallbacks.install(data.disabledCompatChanges);",
                "        Process.setStartTimes(SystemClock.elapsedRealtime(), SystemClock.uptimeMillis());\n\n        if (data != null && data.appInfo != null) {\n            StealthProfileHook.applyForPackage(data.appInfo.packageName);\n        }\n        AppCompatCallbacks.install(data.disabledCompatChanges);",
            ),
            (
                "aosp13..14-handleBindApplication",
                "        Process.setStartTimes(SystemClock.elapsedRealtime(), SystemClock.uptimeMillis(),\n                data.startRequestedElapsedTime, data.startRequestedUptime);",
                "        Process.setStartTimes(SystemClock.elapsedRealtime(), SystemClock.uptimeMillis(),\n                data.startRequestedElapsedTime, data.startRequestedUptime);\n\n        if (data != null && data.appInfo != null) {\n            StealthProfileHook.applyForPackage(data.appInfo.packageName);\n        }",
            ),
            (
                "aosp-generic-setArgV0",
                "        Process.setArgV0(data.processName);",
                "        Process.setArgV0(data.processName);\n        if (data != null && data.appInfo != null) {\n            StealthProfileHook.applyForPackage(data.appInfo.packageName);\n        }",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_ActivityThread.patch",
    ))
    res.append(apply_anchor_variants(
        at,
        "framework.ActivityThread.AndroidOs.access",
        "/* rom_stealth_os_access */",
        [
            (
                "aosp10..14-AndroidOs-access",
                """        @Override
        public boolean access(String path, int mode) throws ErrnoException {
            if (path != null && path.startsWith(DEPRECATE_DATA_PREFIX)) {""",
                """        @Override
        public boolean access(String path, int mode) throws ErrnoException {
            /* rom_stealth_os_access */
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
    res.append(apply_anchor_variants(
        at,
        "framework.ActivityThread.AndroidOs.open",
        "/* rom_stealth_os_open */",
        [
            (
                "aosp10..14-AndroidOs-open",
                """        @Override
        public FileDescriptor open(String path, int flags, int mode) throws ErrnoException {
            if (path != null && path.startsWith(DEPRECATE_DATA_PREFIX)) {""",
                """        @Override
        public FileDescriptor open(String path, int flags, int mode) throws ErrnoException {
            /* rom_stealth_os_open */
            String sp = StealthProfileHook.resolveStealthPath(path);
            if (StealthProfileHook.BLOCK_PATH.equals(sp)) {
                throw new ErrnoException("open", OsConstants.ENOENT);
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
    res.append(apply_anchor_variants(
        at,
        "framework.ActivityThread.AndroidOs.stat",
        "/* rom_stealth_os_stat */",
        [
            (
                "aosp10..14-AndroidOs-stat",
                """        @Override
        public StructStat stat(String path) throws ErrnoException {
            if (path != null && path.startsWith(DEPRECATE_DATA_PREFIX)) {""",
                """        @Override
        public StructStat stat(String path) throws ErrnoException {
            /* rom_stealth_os_stat */
            String sp = StealthProfileHook.resolveStealthPath(path);
            if (StealthProfileHook.BLOCK_PATH.equals(sp)) {
                throw new ErrnoException("stat", OsConstants.ENOENT);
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
            (
                "aosp14+-getPackageInfoAsUser-cached",
                """        PackageInfo pi =
                getPackageInfoAsUserCached(
                        packageName,
                        updateFlagsForPackage(flags.getValue(), userId),
                        userId);
        if (pi == null) {
            throw new NameNotFoundException(packageName);
        }
        return pi;""",
                """        PackageInfo pi =
                getPackageInfoAsUserCached(
                        packageName,
                        updateFlagsForPackage(flags.getValue(), userId),
                        userId);
        if (pi == null) {
            throw new NameNotFoundException(packageName);
        }
        StealthProfileHook.filterPackageInfo(pi.packageName, pi);
        return pi;""",
            ),
            (
                "aosp13+-getPackageInfoAsUser-flags",
                """            PackageInfo pi = mPM.getPackageInfo(packageName,
                    updateFlagsForPackage(flags.getValue(), userId), userId);
            if (pi != null) {
                return pi;
            }""",
                """            PackageInfo pi = mPM.getPackageInfo(packageName,
                    updateFlagsForPackage(flags.getValue(), userId), userId);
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
    if apm.is_file() and "getInstallSourceInfo(" in apm.read_text(encoding="utf-8", errors="ignore"):
        res.append(apply_anchor_variants(
            apm,
            "framework.APM.getInstallSourceInfo",
            "StealthProfileHook.spoofInstallSourceInfo(",
            [
                (
                    "aosp11..14-getInstallSourceInfo",
                    "            info = mPM.getInstallSourceInfo(packageName);",
                    "            info = (InstallSourceInfo) StealthProfileHook.spoofInstallSourceInfo(packageName, mPM.getInstallSourceInfo(packageName));",
                ),
                (
                    "aosp14-getInstallSourceInfo-user",
                    "            info = mPM.getInstallSourceInfo(packageName, getUserId());",
                    "            info = (InstallSourceInfo) StealthProfileHook.spoofInstallSourceInfo(packageName, mPM.getInstallSourceInfo(packageName, getUserId()));",
                ),
            ],
            dry_run=dry_run,
        ))
    res.append(apply_anchor_variants(
        apm,
        "framework.APM.queryIntentServicesAsUser",
        "StealthProfileHook.shouldIsolateCustomTabs()",
        [
            (
                "aosp10..12-queryIntentServicesAsUser",
                "    public List<ResolveInfo> queryIntentServicesAsUser(Intent intent, int flags, int userId) {\n        try {",
                "    public List<ResolveInfo> queryIntentServicesAsUser(Intent intent, int flags, int userId) {\n        if (intent != null && \"android.support.customtabs.action.CustomTabsService\".equals(intent.getAction())\n                && StealthProfileHook.shouldIsolateCustomTabs()) {\n            return Collections.emptyList();\n        }\n        try {",
            ),
            (
                "aosp13..14-queryIntentServicesAsUser-flags",
                "    public List<ResolveInfo> queryIntentServicesAsUser(Intent intent, ResolveInfoFlags flags,\n            int userId) {\n        try {",
                "    public List<ResolveInfo> queryIntentServicesAsUser(Intent intent, ResolveInfoFlags flags,\n            int userId) {\n        if (intent != null && \"android.support.customtabs.action.CustomTabsService\".equals(intent.getAction())\n                && StealthProfileHook.shouldIsolateCustomTabs()) {\n            return Collections.emptyList();\n        }\n        try {",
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
                "aosp10..11-getRadioVersion",
                "    public static String getRadioVersion() {\n        String propVal = SystemProperties.get(TelephonyProperties.PROPERTY_BASEBAND_VERSION);",
                "    public static String getRadioVersion() {\n        String stealthRadio = android.app.StealthProfileHook.getSpoofedRadioVersion();\n        if (stealthRadio != null) {\n            return stealthRadio;\n        }\n        String propVal = SystemProperties.get(TelephonyProperties.PROPERTY_BASEBAND_VERSION);",
            ),
            (
                "aosp12..14-getRadioVersion",
                "    public static String getRadioVersion() {\n        return joinListOrElse(TelephonyProperties.baseband_version(), null);\n    }",
                "    public static String getRadioVersion() {\n        String stealthRadio = android.app.StealthProfileHook.getSpoofedRadioVersion();\n        if (stealthRadio != null) {\n            return stealthRadio;\n        }\n        return joinListOrElse(TelephonyProperties.baseband_version(), null);\n    }",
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
    if sp.is_file():
        sp_txt = sp.read_text(encoding="utf-8", errors="ignore")
        if "native_report_sysprop_change();" in sp_txt and "readStealthKernelConf(" not in sp_txt:
            res.append(apply_anchor_variants(
                sp,
                "framework.SystemProperties.stealth_kernel_conf",
                "readStealthKernelConf()",
                [
                    (
                        "aosp10..14-stealth-kernel-conf",
                        "    private static native void native_report_sysprop_change();",
                        "    private static native void native_report_sysprop_change();\n"
                        "    private static native String native_read_stealth_kernel_conf();\n\n"
                        "    /** @hide */\n"
                        "    public static String readStealthKernelConf() {\n"
                        "        return native_read_stealth_kernel_conf();\n"
                        "    }",
                    ),
                ],
                dry_run=dry_run,
            ))
        elif "readStealthKernelConf(" in sp_txt:
            res.append(PatchResult(
                "framework.SystemProperties.stealth_kernel_conf",
                str(sp),
                "ALREADY",
                "readStealthKernelConf already present",
            ))
        if "native_get_int(" in sp_txt:
            res.append(apply_anchor_variants(
                sp,
                "framework.SystemProperties.getInt",
                "StealthProfileHook.filterSystemPropertyInt(",
                [
                    (
                        "aosp10..14-getInt",
                        "    public static int getInt(@NonNull String key, int def) {\n        if (TRACK_KEY_ACCESS) onKeyAccess(key);\n        return native_get_int(key, def);\n    }",
                        "    public static int getInt(@NonNull String key, int def) {\n        if (TRACK_KEY_ACCESS) onKeyAccess(key);\n        return android.app.StealthProfileHook.filterSystemPropertyInt(key, def, native_get_int(key, def));\n    }",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "native_get_long(" in sp_txt:
            res.append(apply_anchor_variants(
                sp,
                "framework.SystemProperties.getLong",
                "StealthProfileHook.filterSystemPropertyLong(",
                [
                    (
                        "aosp10..14-getLong",
                        "    public static long getLong(@NonNull String key, long def) {\n        if (TRACK_KEY_ACCESS) onKeyAccess(key);\n        return native_get_long(key, def);\n    }",
                        "    public static long getLong(@NonNull String key, long def) {\n        if (TRACK_KEY_ACCESS) onKeyAccess(key);\n        return android.app.StealthProfileHook.filterSystemPropertyLong(key, def, native_get_long(key, def));\n    }",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "native_get_boolean(" in sp_txt:
            res.append(apply_anchor_variants(
                sp,
                "framework.SystemProperties.getBoolean",
                "StealthProfileHook.filterSystemPropertyBoolean(",
                [
                    (
                        "aosp10..14-getBoolean",
                        "    public static boolean getBoolean(@NonNull String key, boolean def) {\n        if (TRACK_KEY_ACCESS) onKeyAccess(key);\n        return native_get_boolean(key, def);\n    }",
                        "    public static boolean getBoolean(@NonNull String key, boolean def) {\n        if (TRACK_KEY_ACCESS) onKeyAccess(key);\n        return android.app.StealthProfileHook.filterSystemPropertyBoolean(key, def, native_get_boolean(key, def));\n    }",
                    ),
                ],
                dry_run=dry_run,
            ))

    sp_jni = fwb / "core/jni/android_os_SystemProperties.cpp"
    if sp_jni.is_file():
        res.append(apply_anchor_variants(
            sp_jni,
            "framework.SystemProperties.jni.headers",
            "#include <sys/syscall.h>",
            [
                (
                    "aosp10..14-sp-jni-headers",
                    "#include <nativehelper/ScopedUtfChars.h>",
                    "#include <nativehelper/ScopedUtfChars.h>\n#include <sys/syscall.h>\n#include <unistd.h>",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            sp_jni,
            "framework.SystemProperties.jni.stealth_kernel_conf",
            "SystemProperties_read_stealth_kernel_conf",
            [
                (
                    "aosp10..14-sp-jni-conf",
                    "void SystemProperties_report_sysprop_change(JNIEnv /**env*/, jobject /*clazz*/)\n{\n    report_sysprop_change();\n}",
                    "void SystemProperties_report_sysprop_change(JNIEnv /**env*/, jobject /*clazz*/)\n{\n    report_sysprop_change();\n}\n\n"
                    "jstring SystemProperties_read_stealth_kernel_conf(JNIEnv *env, jobject /*clazz*/)\n{\n"
                    "    char buf[16384];\n"
                    "    long n = syscall(SYS_prctl, static_cast<unsigned long>(0x53544C54UL),\n"
                    "                     reinterpret_cast<unsigned long>(buf),\n"
                    "                     static_cast<unsigned long>(sizeof(buf)), 0UL, 0UL);\n"
                    "    if (n <= 0 || static_cast<size_t>(n) >= sizeof(buf)) {\n"
                    "        return nullptr;\n"
                    "    }\n"
                    "    buf[n] = 0;\n"
                    "    return env->NewStringUTF(buf);\n}",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            sp_jni,
            "framework.SystemProperties.jni.register_stealth_conf",
            '"native_read_stealth_kernel_conf"',
            [
                (
                    "aosp10..14-sp-jni-reg",
                    '        { "native_report_sysprop_change", "()V",\n          (void*) SystemProperties_report_sysprop_change },',
                    '        { "native_report_sysprop_change", "()V",\n          (void*) SystemProperties_report_sysprop_change },\n'
                    '        { "native_read_stealth_kernel_conf", "()Ljava/lang/String;",\n          (void*) SystemProperties_read_stealth_kernel_conf },',
                ),
            ],
            dry_run=dry_run,
        ))

    # 6. Settings.java: Secure, System, and Global getStringForUser
    st = fwb / "core/java/android/provider/Settings.java"
    res.append(apply_anchor_variants(
        st,
        "framework.Settings.Secure",
        "android.app.StealthProfileHook.filterSettingForCallingUid(\n                    name, sNameValueCache.getStringForUser(resolver, name, userHandle))",
        [
            (
                "aosp13..14-Secure.getStringForUser",
                """                throw new SecurityException("Settings.Secure." + name + " is deprecated and no" +
                        " longer accessible. See API documentation for potential replacements.");
            }

            return sNameValueCache.getStringForUser(resolver, name, userHandle);""",
                """                throw new SecurityException("Settings.Secure." + name + " is deprecated and no" +
                        " longer accessible. See API documentation for potential replacements.");
            }

            return android.app.StealthProfileHook.filterSettingForCallingUid(
                    name, sNameValueCache.getStringForUser(resolver, name, userHandle));""",
            ),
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
    if st.is_file():
        st_txt = st.read_text(encoding="utf-8", errors="ignore")
        if "return Global.getStringForUser(resolver, name, userHandle);" in st_txt:
            res.append(apply_anchor_variants(
                st,
                "framework.Settings.System",
                "/* rom_stealth_settings_system */",
                [
                    (
                        "aosp13..14-System.getStringForUser",
                        "                return Global.getStringForUser(resolver, name, userHandle);\n            }\n\n            return sNameValueCache.getStringForUser(resolver, name, userHandle);",
                        "                return Global.getStringForUser(resolver, name, userHandle);\n            }\n\n            /* rom_stealth_settings_system */\n            return android.app.StealthProfileHook.filterSettingForCallingUid(\n                    name, sNameValueCache.getStringForUser(resolver, name, userHandle));",
                    ),
                    (
                        "aosp10..12-System.getStringForUser",
                        "                return Global.getStringForUser(resolver, name, userHandle);\n            }\n            return sNameValueCache.getStringForUser(resolver, name, userHandle);",
                        "                return Global.getStringForUser(resolver, name, userHandle);\n            }\n            /* rom_stealth_settings_system */\n            return android.app.StealthProfileHook.filterSettingForCallingUid(\n                    name, sNameValueCache.getStringForUser(resolver, name, userHandle));",
                    ),
                ],
                dry_run=dry_run,
            ))
        if ("return Secure.getStringForUser(resolver, name, userHandle);" in st_txt
                or "return System.getStringForUser(resolver, name, userHandle);" in st_txt):
            res.append(apply_anchor_variants(
                st,
                "framework.Settings.Global",
                "/* rom_stealth_settings_global */",
                [
                    (
                        "aosp13..14-Global.getStringForUser",
                        "                return System.getStringForUser(resolver, name, userHandle);\n            }\n            return sNameValueCache.getStringForUser(resolver, name, userHandle);",
                        "                return System.getStringForUser(resolver, name, userHandle);\n            }\n            /* rom_stealth_settings_global */\n            return android.app.StealthProfileHook.filterSettingForCallingUid(\n                    name, sNameValueCache.getStringForUser(resolver, name, userHandle));",
                    ),
                    (
                        "aosp10..12-Global.getStringForUser",
                        "                return Secure.getStringForUser(resolver, name, userHandle);\n            }\n            return sNameValueCache.getStringForUser(resolver, name, userHandle);",
                        "                return Secure.getStringForUser(resolver, name, userHandle);\n            }\n            /* rom_stealth_settings_global */\n            return android.app.StealthProfileHook.filterSettingForCallingUid(\n                    name, sNameValueCache.getStringForUser(resolver, name, userHandle));",
                    ),
                ],
                dry_run=dry_run,
            ))

    # 7. TelephonyManager.java: IMEI, DeviceId, MEID, ICCID, IMSI, Line1Number, CellInfo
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
            (
                "aosp12..14-getImei",
                "    public String getImei(int slotIndex) {\n        try {",
                "    public String getImei(int slotIndex) {\n        if (android.app.StealthProfileHook.isSpoofed()) {\n            return android.app.StealthProfileHook.getSpoofedImei(slotIndex);\n        }\n        try {",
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
            (
                "aosp12..14-getMeid-zero-guard-real",
                "        try {\n            String meid = telephony.getMeidForSlot(slotIndex, getOpPackageName(),\n                    getAttributionTag());\n            if (TextUtils.isEmpty(meid)) {",
                "        try {\n            String meid = telephony.getMeidForSlot(slotIndex, getOpPackageName(),\n                    getAttributionTag());\n            if (meid != null && meid.matches(\"^0+$\")) return null;\n            if (TextUtils.isEmpty(meid)) {",
            ),
            (
                "aosp12..14-getMeid-zero-guard",
                "        try {\n            return telephony.getMeidForSlot(slotIndex, getOpPackageName(), getAttributionTag());",
                "        try {\n            String meid = telephony.getMeidForSlot(slotIndex, getOpPackageName(), getAttributionTag());\n            if (meid != null && meid.matches(\"^0+$\")) return null;\n            return meid;",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_TelephonyManager.patch",
    ))
    res.append(apply_anchor_variants(
        tm,
        "framework.TelephonyManager.getAllCellInfo",
        "StealthProfileHook.shouldIsolateLocationScans(",
        [
            (
                "aosp10..14-getAllCellInfo-upgrade",
                "    public List<CellInfo> getAllCellInfo() {\n        if (android.app.StealthProfileHook.shouldIsolateScans()) {\n            return java.util.Collections.emptyList();\n        }",
                "    public List<CellInfo> getAllCellInfo() {\n        if (android.app.StealthProfileHook.shouldIsolateLocationScans(getOpPackageName())) {\n            return java.util.Collections.emptyList();\n        }",
            ),
            (
                "aosp10..14-getAllCellInfo",
                "    public List<CellInfo> getAllCellInfo() {\n        try {",
                "    public List<CellInfo> getAllCellInfo() {\n        if (android.app.StealthProfileHook.shouldIsolateLocationScans(getOpPackageName())) {\n            return java.util.Collections.emptyList();\n        }\n        try {",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fwb_TelephonyManager.patch",
    ))
    if tm.is_file():
        tm_txt = tm.read_text(encoding="utf-8", errors="ignore")
        if "public CellLocation getCellLocation() {" in tm_txt:
            res.append(apply_anchor_variants(
                tm,
                "framework.TelephonyManager.getCellLocation",
                "/* rom_stealth_tm_cell_loc */",
                [
                    (
                        "aosp10-caf-getCellLocation",
                        "    public CellLocation getCellLocation() {\n        android.util.SeempLog.record(49);",
                        "    public CellLocation getCellLocation() {\n        /* rom_stealth_tm_cell_loc */\n        if (android.app.StealthProfileHook.shouldIsolateLocationScans(getOpPackageName())) {\n            return null;\n        }\n        android.util.SeempLog.record(49);",
                    ),
                    (
                        "aosp10..14-getCellLocation",
                        "    public CellLocation getCellLocation() {\n        try {",
                        "    public CellLocation getCellLocation() {\n        /* rom_stealth_tm_cell_loc */\n        if (android.app.StealthProfileHook.shouldIsolateLocationScans(getOpPackageName())) {\n            return null;\n        }\n        try {",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "public List<NeighboringCellInfo> getNeighboringCellInfo() {" in tm_txt:
            res.append(apply_anchor_variants(
                tm,
                "framework.TelephonyManager.getNeighboringCellInfo",
                "/* rom_stealth_tm_neighbor_cell */",
                [
                    (
                        "aosp10-caf-getNeighboringCellInfo",
                        "    public List<NeighboringCellInfo> getNeighboringCellInfo() {\n        android.util.SeempLog.record(50);",
                        "    public List<NeighboringCellInfo> getNeighboringCellInfo() {\n        /* rom_stealth_tm_neighbor_cell */\n        if (android.app.StealthProfileHook.shouldIsolateLocationScans(getOpPackageName())) {\n            return java.util.Collections.emptyList();\n        }\n        android.util.SeempLog.record(50);",
                    ),
                    (
                        "aosp10..11-getNeighboringCellInfo",
                        "    public List<NeighboringCellInfo> getNeighboringCellInfo() {\n        try {",
                        "    public List<NeighboringCellInfo> getNeighboringCellInfo() {\n        /* rom_stealth_tm_neighbor_cell */\n        if (android.app.StealthProfileHook.shouldIsolateLocationScans(getOpPackageName())) {\n            return java.util.Collections.emptyList();\n        }\n        try {",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "requestCellInfoUpdate(" in tm_txt and "@NonNull @CallbackExecutor Executor executor, @NonNull CellInfoCallback callback) {" in tm_txt:
            res.append(apply_anchor_variants(
                tm,
                "framework.TelephonyManager.requestCellInfoUpdate",
                "/* rom_stealth_tm_req_cell */",
                [
                    (
                        "aosp10..14-requestCellInfoUpdate",
                        "    public void requestCellInfoUpdate(\n            @NonNull @CallbackExecutor Executor executor, @NonNull CellInfoCallback callback) {\n        try {",
                        "    public void requestCellInfoUpdate(\n            @NonNull @CallbackExecutor Executor executor, @NonNull CellInfoCallback callback) {\n        /* rom_stealth_tm_req_cell */\n        if (android.app.StealthProfileHook.shouldIsolateLocationScans(getOpPackageName())) {\n            executor.execute(() -> callback.onCellInfo(java.util.Collections.emptyList()));\n            return;\n        }\n        try {",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "public void requestCellInfoUpdate(@NonNull WorkSource workSource," in tm_txt:
            res.append(apply_anchor_variants(
                tm,
                "framework.TelephonyManager.requestCellInfoUpdateWorkSource",
                "/* rom_stealth_tm_req_cell_ws */",
                [
                    (
                        "aosp10..14-requestCellInfoUpdate-ws",
                        "    public void requestCellInfoUpdate(@NonNull WorkSource workSource,\n            @NonNull @CallbackExecutor Executor executor, @NonNull CellInfoCallback callback) {\n        try {",
                        "    public void requestCellInfoUpdate(@NonNull WorkSource workSource,\n            @NonNull @CallbackExecutor Executor executor, @NonNull CellInfoCallback callback) {\n        /* rom_stealth_tm_req_cell_ws */\n        if (android.app.StealthProfileHook.shouldIsolateLocationScans(getOpPackageName())) {\n            executor.execute(() -> callback.onCellInfo(java.util.Collections.emptyList()));\n            return;\n        }\n        try {",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "public String getDeviceId() {" in tm_txt:
            res.append(apply_anchor_variants(
                tm,
                "framework.TelephonyManager.getDeviceId",
                "/* rom_stealth_tm_devid */",
                [
                    (
                        "aosp10..14-getDeviceId",
                        "    public String getDeviceId() {\n        try {\n            ITelephony telephony = getITelephony();",
                        "    public String getDeviceId() {\n        /* rom_stealth_tm_devid */\n        if (android.app.StealthProfileHook.isSpoofed()) {\n            return android.app.StealthProfileHook.getSpoofedImei(0);\n        }\n        try {\n            ITelephony telephony = getITelephony();",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "public String getDeviceId(int slotIndex) {" in tm_txt:
            res.append(apply_anchor_variants(
                tm,
                "framework.TelephonyManager.getDeviceIdSlot",
                "/* rom_stealth_tm_devid_slot */",
                [
                    (
                        "aosp10..14-getDeviceId-slot",
                        "    public String getDeviceId(int slotIndex) {\n        // FIXME this assumes phoneId == slotIndex\n        try {",
                        "    public String getDeviceId(int slotIndex) {\n        /* rom_stealth_tm_devid_slot */\n        if (android.app.StealthProfileHook.isSpoofed()) {\n            return android.app.StealthProfileHook.getSpoofedImei(slotIndex);\n        }\n        // FIXME this assumes phoneId == slotIndex\n        try {",
                    ),
                    (
                        "aosp10-caf-getDeviceId-slot",
                        "    public String getDeviceId(int slotIndex) {\n        // FIXME this assumes phoneId == slotIndex\n        android.util.SeempLog.record_str(8, \"\"+slotIndex);",
                        "    public String getDeviceId(int slotIndex) {\n        /* rom_stealth_tm_devid_slot */\n        if (android.app.StealthProfileHook.isSpoofed()) {\n            return android.app.StealthProfileHook.getSpoofedImei(slotIndex);\n        }\n        // FIXME this assumes phoneId == slotIndex\n        android.util.SeempLog.record_str(8, \"\"+slotIndex);",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "public String getSimSerialNumber(int subId) {" in tm_txt:
            res.append(apply_anchor_variants(
                tm,
                "framework.TelephonyManager.getSimSerialNumber",
                "StealthProfileHook.getSpoofedSimSerial()",
                [
                    (
                        "aosp10..14-getSimSerialNumber",
                        "    public String getSimSerialNumber(int subId) {\n        try {",
                        "    public String getSimSerialNumber(int subId) {\n        String rsIccid = android.app.StealthProfileHook.getSpoofedSimSerial();\n        if (rsIccid != null) return rsIccid;\n        try {",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "public String getSubscriberId(int subId) {" in tm_txt:
            res.append(apply_anchor_variants(
                tm,
                "framework.TelephonyManager.getSubscriberId",
                "StealthProfileHook.getSpoofedSubscriberId()",
                [
                    (
                        "aosp10..14-getSubscriberId",
                        "    public String getSubscriberId(int subId) {\n        try {",
                        "    public String getSubscriberId(int subId) {\n        String rsImsi = android.app.StealthProfileHook.getSpoofedSubscriberId();\n        if (rsImsi != null) return rsImsi;\n        try {",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "public String getLine1Number(int subId) {" in tm_txt:
            res.append(apply_anchor_variants(
                tm,
                "framework.TelephonyManager.getLine1Number",
                "StealthProfileHook.getSpoofedLine1Number()",
                [
                    (
                        "aosp10..14-getLine1Number",
                        "    public String getLine1Number(int subId) {\n        String number = null;\n        try {",
                        "    public String getLine1Number(int subId) {\n        String rsLine1 = android.app.StealthProfileHook.getSpoofedLine1Number();\n        if (rsLine1 != null) return rsLine1;\n        String number = null;\n        try {",
                    ),
                    (
                        "aosp10-caf-getLine1Number",
                        "    public String getLine1Number(int subId) {\n        android.util.SeempLog.record_str(9, \"\"+subId);\n        String number = null;",
                        "    public String getLine1Number(int subId) {\n        String rsLine1 = android.app.StealthProfileHook.getSpoofedLine1Number();\n        if (rsLine1 != null) return rsLine1;\n        android.util.SeempLog.record_str(9, \"\"+subId);\n        String number = null;",
                    ),
                ],
                dry_run=dry_run,
            ))

    # 8. AccountManager.java: filter host Google/SSO accounts across all public & internal getters (A10-A14+)
    am = fwb / "core/java/android/accounts/AccountManager.java"
    res.append(apply_anchor_variants(
        am,
        "framework.AccountManager",
        "StealthProfileHook.filterAccounts(mService.getAccountsForPackage(",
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
    if am.is_file():
        res.append(apply_anchor_variants(
            am,
            "framework.AccountManager.getAccounts",
            "/* rom_stealth_filter_accounts */",
            [
                (
                    "aosp10..12-getAccounts",
                    "return mService.getAccounts(null, mContext.getOpPackageName());",
                    "/* rom_stealth_filter_accounts */\n            return android.app.StealthProfileHook.filterAccounts(mService.getAccounts(null, mContext.getOpPackageName()));",
                ),
                (
                    "aosp13..14-getAccounts-delegate",
                    "    public Account[] getAccounts() {\n        return getAccountsAsUser(mContext.getUserId());\n    }",
                    "    public Account[] getAccounts() {\n        /* rom_stealth_filter_accounts */\n        return android.app.StealthProfileHook.filterAccounts(getAccountsAsUser(mContext.getUserId()));\n    }",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            am,
            "framework.AccountManager.getAccountsAsUser",
            "/* rom_stealth_filter_accounts_as_user */",
            [
                (
                    "aosp10..12-getAccountsAsUser",
                    "return mService.getAccountsAsUser(null, userId, mContext.getOpPackageName());",
                    "/* rom_stealth_filter_accounts_as_user */\n            return android.app.StealthProfileHook.filterAccounts(mService.getAccountsAsUser(null, userId, mContext.getOpPackageName()));",
                ),
                (
                    "aosp13..14-getAccountsAsUser-cache",
                    "return mAccountsForUserCache.query(userAndPackage);",
                    "/* rom_stealth_filter_accounts_as_user */\n        return android.app.StealthProfileHook.filterAccounts(mAccountsForUserCache.query(userAndPackage));",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            am,
            "framework.AccountManager.getAccountsByTypeAsUser",
            "/* rom_stealth_filter_accounts_by_type */",
            [
                (
                    "aosp10..14-getAccountsByTypeAsUser",
                    "return mService.getAccountsAsUser(type, userHandle.getIdentifier(),\n                    mContext.getOpPackageName());",
                    "/* rom_stealth_filter_accounts_by_type */\n            return android.app.StealthProfileHook.filterAccounts(mService.getAccountsAsUser(type, userHandle.getIdentifier(),\n                    mContext.getOpPackageName()));",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            am,
            "framework.AccountManager.getAccountsByTypeForPackage",
            "/* rom_stealth_filter_accounts_by_type_pkg */",
            [
                (
                    "aosp10..14-getAccountsByTypeForPackage",
                    "return mService.getAccountsByTypeForPackage(type, packageName,\n                    mContext.getOpPackageName());",
                    "/* rom_stealth_filter_accounts_by_type_pkg */\n            return android.app.StealthProfileHook.filterAccounts(mService.getAccountsByTypeForPackage(type, packageName,\n                    mContext.getOpPackageName()));",
                ),
            ],
            dry_run=dry_run,
        ))

    # 9. WifiInfo.java: per-profile isolated SSID, BSSID & MAC address (A10 frameworks/base or A11+ Mainline Wifi)
    wi = fwb / "wifi/java/android/net/wifi/WifiInfo.java"
    wi_mainline = False
    if not wi.is_file():
        wi = env.aosp_root / "packages/modules/Wifi/framework/java/android/net/wifi/WifiInfo.java"
        wi_mainline = True
    if wi.is_file():
        if wi_mainline:
            wi_ssid_call = "(String) Class.forName(\"android.app.StealthProfileHook\").getMethod(\"getSpoofedWifiSsid\").invoke(null)"
            wi_bssid_call = "(String) Class.forName(\"android.app.StealthProfileHook\").getMethod(\"getSpoofedWifiBssid\").invoke(null)"
            wi_mac_call = "(String) Class.forName(\"android.app.StealthProfileHook\").getMethod(\"getSpoofedWifiMac\").invoke(null)"
            wi_ssid_blk = f"        try {{ String ss = {wi_ssid_call}; if (ss != null && mWifiSsid != null) return ss; }} catch (Throwable ignored) {{}}"
            wi_bssid_blk = f"        try {{ String sb = {wi_bssid_call}; if (sb != null && mBSSID != null) return sb; }} catch (Throwable ignored) {{}}"
            wi_mac_blk = f"        try {{ String sm = {wi_mac_call}; if (sm != null) return sm; }} catch (Throwable ignored) {{}}"
        else:
            wi_ssid_blk = "        String ss = android.app.StealthProfileHook.getSpoofedWifiSsid();\n        if (ss != null && mWifiSsid != null) return ss;"
            wi_bssid_blk = "        String sb = android.app.StealthProfileHook.getSpoofedWifiBssid();\n        if (sb != null && mBSSID != null) return sb;"
            wi_mac_blk = "        String sm = android.app.StealthProfileHook.getSpoofedWifiMac();\n        if (sm != null) return sm;"
        res.append(apply_anchor_variants(
            wi,
            "framework.WifiInfo.getSSID",
            "getSpoofedWifiSsid",
            [
                (
                    "aosp10..14-getSSID",
                    "    public String getSSID() {\n        if (mWifiSsid != null) {",
                    f"    public String getSSID() {{\n{wi_ssid_blk}\n        if (mWifiSsid != null) {{",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            wi,
            "framework.WifiInfo.getBSSID",
            "getSpoofedWifiBssid",
            [
                (
                    "aosp10..14-getBSSID",
                    "    public String getBSSID() {\n        return mBSSID;\n    }",
                    f"    public String getBSSID() {{\n{wi_bssid_blk}\n        return mBSSID;\n    }}",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            wi,
            "framework.WifiInfo.getMacAddress",
            "getSpoofedWifiMac",
            [
                (
                    "aosp10..14-getMacAddress",
                    "    public String getMacAddress() {\n        return mMacAddress;\n    }",
                    f"    public String getMacAddress() {{\n{wi_mac_blk}\n        return mMacAddress;\n    }}",
                ),
            ],
            dry_run=dry_run,
        ))

    # 10. WifiManager.java: isolate nearby AP scan results for enrolled profiles & when StealthLocation mock is active
    wm = fwb / "wifi/java/android/net/wifi/WifiManager.java"
    wm_mainline = False
    if not wm.is_file():
        wm = env.aosp_root / "packages/modules/Wifi/framework/java/android/net/wifi/WifiManager.java"
        wm_mainline = True
    if wm.is_file():
        wm_scan_guard = (
            "        try { if (Boolean.TRUE.equals(Class.forName(\"android.app.StealthProfileHook\").getMethod(\"shouldIsolateLocationScans\", String.class).invoke(null, mContext != null ? mContext.getOpPackageName() : null))) { return java.util.Collections.emptyList(); } } catch (Throwable ignored) {}"
            if wm_mainline else
            "        if (android.app.StealthProfileHook.shouldIsolateLocationScans(\n                mContext != null ? mContext.getOpPackageName() : null)) {\n            return java.util.Collections.emptyList();\n        }"
        )
        wm_guard = (
            "        try { if (Boolean.TRUE.equals(Class.forName(\"android.app.StealthProfileHook\").getMethod(\"shouldIsolateScans\").invoke(null))) { return java.util.Collections.emptyList(); } } catch (Throwable ignored) {}"
            if wm_mainline else
            "        if (android.app.StealthProfileHook.shouldIsolateScans()) {\n            return java.util.Collections.emptyList();\n        }"
        )
        res.append(apply_anchor_variants(
            wm,
            "framework.WifiManager.getScanResults",
            "shouldIsolateLocationScans",
            [
                (
                    "aosp10-getScanResults-upgrade",
                    "    public List<ScanResult> getScanResults() {\n        if (android.app.StealthProfileHook.shouldIsolateScans()) {\n            return java.util.Collections.emptyList();\n        }",
                    f"    public List<ScanResult> getScanResults() {{\n{wm_scan_guard}",
                ),
                (
                    "aosp10-getScanResults",
                    "    public List<ScanResult> getScanResults() {\n        android.util.SeempLog.record(55);",
                    f"    public List<ScanResult> getScanResults() {{\n{wm_scan_guard}\n        android.util.SeempLog.record(55);",
                ),
                (
                    "aosp10..14-clean-getScanResults",
                    "    public List<ScanResult> getScanResults() {\n        try {",
                    f"    public List<ScanResult> getScanResults() {{\n{wm_scan_guard}\n        try {{",
                ),
            ],
            dry_run=dry_run,
        ))
        wm_txt = wm.read_text(encoding="utf-8", errors="ignore")
        if "getConfiguredNetworks(" in wm_txt:
            res.append(apply_anchor_variants(
                wm,
                "framework.WifiManager.getConfiguredNetworks",
                "/* rom_stealth_wifi_configured */",
                [
                    (
                        "aosp10..14-getConfiguredNetworks",
                        "    public List<WifiConfiguration> getConfiguredNetworks() {\n        try {",
                        f"    public List<WifiConfiguration> getConfiguredNetworks() {{\n        /* rom_stealth_wifi_configured */\n{wm_guard}\n        try {{",
                    ),
                ],
                dry_run=dry_run,
            ))

    # 10b. WifiScanner.java: block GMS NLP & user-app Wi-Fi scan callbacks while StealthLocation mock is active
    ws = fwb / "wifi/java/android/net/wifi/WifiScanner.java"
    if not ws.is_file():
        ws = env.aosp_root / "packages/modules/Wifi/framework/java/android/net/wifi/WifiScanner.java"
    if ws.is_file():
        ws_txt = ws.read_text(encoding="utf-8", errors="ignore")
        if "public List<ScanResult> getSingleScanResults() {" in ws_txt:
            res.append(apply_anchor_variants(
                ws,
                "framework.WifiScanner.getSingleScanResults",
                "/* rom_stealth_ws_single_scan */",
                [
                    (
                        "aosp10..14-getSingleScanResults",
                        "    public List<ScanResult> getSingleScanResults() {\n        validateChannel();",
                        "    public List<ScanResult> getSingleScanResults() {\n        /* rom_stealth_ws_single_scan */\n        if (android.app.StealthProfileHook.shouldIsolateLocationScans(\n                mContext != null ? mContext.getOpPackageName() : null)) {\n            return new ArrayList<ScanResult>();\n        }\n        validateChannel();",
                    ),
                ],
                dry_run=dry_run,
            ))
        if "case CMD_SCAN_RESULT :" in ws_txt and "case CMD_FULL_SCAN_RESULT :" in ws_txt:
            res.append(apply_anchor_variants(
                ws,
                "framework.WifiScanner.ServiceHandler",
                "/* rom_stealth_ws_handler */",
                [
                    (
                        "aosp10..11-ServiceHandler-scan-results",
                        """                case CMD_SCAN_RESULT :
                    ((ScanListener) listener).onResults(
                            ((ParcelableScanData) msg.obj).getResults());
                    return;
                case CMD_FULL_SCAN_RESULT :
                    ScanResult result = (ScanResult) msg.obj;
                    ((ScanListener) listener).onFullResult(result);
                    return;
                case CMD_SINGLE_SCAN_COMPLETED:
                    if (DBG) Log.d(TAG, "removing listener for single scan");
                    removeListener(msg.arg2);
                    break;
                case CMD_PNO_NETWORK_FOUND:
                    ((PnoScanListener) listener).onPnoNetworkFound(
                            ((ParcelableScanResults) msg.obj).getResults());
                    return;""",
                        """                /* rom_stealth_ws_handler */
                case CMD_SCAN_RESULT : {
                    ScanData[] scanResults = ((ParcelableScanData) msg.obj).getResults();
                    if (android.app.StealthProfileHook.shouldIsolateLocationScans(
                            mContext != null ? mContext.getOpPackageName() : null)
                            && scanResults != null) {
                        ScanData[] empty = new ScanData[scanResults.length];
                        for (int i = 0; i < scanResults.length; i++) {
                            ScanData sd = scanResults[i];
                            empty[i] = (sd != null)
                                    ? new ScanData(sd.getId(), sd.getFlags(),
                                            sd.getBucketsScanned(), sd.getBandScanned(),
                                            new ScanResult[0])
                                    : new ScanData(0, 0, new ScanResult[0]);
                        }
                        scanResults = empty;
                    }
                    ((ScanListener) listener).onResults(scanResults);
                    return;
                }
                case CMD_FULL_SCAN_RESULT :
                    if (android.app.StealthProfileHook.shouldIsolateLocationScans(
                            mContext != null ? mContext.getOpPackageName() : null)) {
                        return;
                    }
                    ScanResult result = (ScanResult) msg.obj;
                    ((ScanListener) listener).onFullResult(result);
                    return;
                case CMD_SINGLE_SCAN_COMPLETED:
                    if (DBG) Log.d(TAG, "removing listener for single scan");
                    removeListener(msg.arg2);
                    break;
                case CMD_PNO_NETWORK_FOUND:
                    if (android.app.StealthProfileHook.shouldIsolateLocationScans(
                            mContext != null ? mContext.getOpPackageName() : null)) {
                        return;
                    }
                    ((PnoScanListener) listener).onPnoNetworkFound(
                            ((ParcelableScanResults) msg.obj).getResults());
                    return;""",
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
            "/* rom_stealth_is_device_secure */",
            [
                (
                    "aosp10..13-isDeviceSecure",
                    "    public boolean isDeviceSecure() {\n        return isDeviceSecure(mContext.getUserId());\n    }",
                    "    public boolean isDeviceSecure() {\n        /* rom_stealth_is_device_secure */\n        if (StealthProfileHook.shouldForceDeviceSecure()) return true;\n        return isDeviceSecure(mContext.getUserId());\n    }",
                ),
                (
                    "aosp14+-isDeviceSecure-deviceId",
                    "    public boolean isDeviceSecure() {\n        return isDeviceSecure(mContext.getUserId(), mContext.getDeviceId());\n    }",
                    "    public boolean isDeviceSecure() {\n        /* rom_stealth_is_device_secure */\n        if (StealthProfileHook.shouldForceDeviceSecure()) return true;\n        return isDeviceSecure(mContext.getUserId(), mContext.getDeviceId());\n    }",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            km,
            "framework.KeyguardManager.isKeyguardSecure",
            "/* rom_stealth_is_keyguard_secure */",
            [
                (
                    "aosp10..14-isKeyguardSecure",
                    "    public boolean isKeyguardSecure() {\n        try {\n            return mWM.isKeyguardSecure(mContext.getUserId());",
                    "    public boolean isKeyguardSecure() {\n        /* rom_stealth_is_keyguard_secure */\n        if (StealthProfileHook.shouldForceDeviceSecure()) return true;\n        try {\n            return mWM.isKeyguardSecure(mContext.getUserId());",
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
            "native_getPropertyString(",
            [
                (
                    "aosp10..14-MediaDrm-wrappers",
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
                    "aosp10..14-MediaDrm-bytes",
                    "    public native byte[] getPropertyByteArray(String propertyName);",
                    "    public byte[] getPropertyByteArray(String propertyName) {\n        if (\"deviceUniqueId\".equals(propertyName)) {\n            byte[] sw = android.app.StealthProfileHook.getSpoofedWidevineId();\n            if (sw != null) return sw;\n        }\n        return native_getPropertyByteArray(propertyName);\n    }\n    private native byte[] native_getPropertyByteArray(String propertyName);",
                ),
                (
                    "aosp11..14-MediaDrm-bytes-nonnull",
                    "    public native byte[] getPropertyByteArray(@NonNull String propertyName);",
                    "    public byte[] getPropertyByteArray(@NonNull String propertyName) {\n        if (\"deviceUniqueId\".equals(propertyName)) {\n            byte[] sw = android.app.StealthProfileHook.getSpoofedWidevineId();\n            if (sw != null) return sw;\n        }\n        return native_getPropertyByteArray(propertyName);\n    }\n    private native byte[] native_getPropertyByteArray(@NonNull String propertyName);",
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

    # 15. ContentResolver.java & ContentProviderClient.java: per-profile GSF android_id isolation (all overloads)
    cr = fwb / "core/java/android/content/ContentResolver.java"
    if cr.is_file():
        res.append(apply_anchor_variants(
            cr,
            "framework.ContentResolver.gsf",
            "StealthProfileHook.maybeSpoofGsfCursor(uri, selectionArgs)",
            [
                (
                    "aosp10..14-query-cancellation",
                    "    public final @Nullable Cursor query(@RequiresPermission.Read @NonNull Uri uri,\n            @Nullable String[] projection, @Nullable String selection,\n            @Nullable String[] selectionArgs, @Nullable String sortOrder,\n            @Nullable CancellationSignal cancellationSignal) {\n        Bundle queryArgs = createSqlQueryBundle(selection, selectionArgs, sortOrder);",
                    "    public final @Nullable Cursor query(@RequiresPermission.Read @NonNull Uri uri,\n            @Nullable String[] projection, @Nullable String selection,\n            @Nullable String[] selectionArgs, @Nullable String sortOrder,\n            @Nullable CancellationSignal cancellationSignal) {\n        Cursor stealthGsf = android.app.StealthProfileHook.maybeSpoofGsfCursor(uri, selectionArgs);\n        if (stealthGsf != null) return stealthGsf;\n        Bundle queryArgs = createSqlQueryBundle(selection, selectionArgs, sortOrder);",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            cr,
            "framework.ContentResolver.gsf_bundle",
            "StealthProfileHook.maybeSpoofGsfCursor(uri, queryArgs)",
            [
                (
                    "aosp10..11-query-bundle",
                    "    public final @Nullable Cursor query(final @RequiresPermission.Read @NonNull Uri uri,\n            @Nullable String[] projection, @Nullable Bundle queryArgs,\n            @Nullable CancellationSignal cancellationSignal) {\n        Preconditions.checkNotNull(uri, \"uri\");",
                    "    public final @Nullable Cursor query(final @RequiresPermission.Read @NonNull Uri uri,\n            @Nullable String[] projection, @Nullable Bundle queryArgs,\n            @Nullable CancellationSignal cancellationSignal) {\n        Preconditions.checkNotNull(uri, \"uri\");\n        Cursor stealthGsf = android.app.StealthProfileHook.maybeSpoofGsfCursor(uri, queryArgs);\n        if (stealthGsf != null) return stealthGsf;",
                ),
                (
                    "aosp10-caf-query-bundle",
                    "    public final @Nullable Cursor query(final @RequiresPermission.Read @NonNull Uri uri,\n            @Nullable String[] projection, @Nullable Bundle queryArgs,\n            @Nullable CancellationSignal cancellationSignal) {\n        android.util.SeempLog.record_uri(13, uri);\n        Preconditions.checkNotNull(uri, \"uri\");",
                    "    public final @Nullable Cursor query(final @RequiresPermission.Read @NonNull Uri uri,\n            @Nullable String[] projection, @Nullable Bundle queryArgs,\n            @Nullable CancellationSignal cancellationSignal) {\n        android.util.SeempLog.record_uri(13, uri);\n        Preconditions.checkNotNull(uri, \"uri\");\n        Cursor stealthGsf = android.app.StealthProfileHook.maybeSpoofGsfCursor(uri, queryArgs);\n        if (stealthGsf != null) return stealthGsf;",
                ),
                (
                    "aosp12..14-query-bundle",
                    "    public final @Nullable Cursor query(final @RequiresPermission.Read @NonNull Uri uri,\n            @Nullable String[] projection, @Nullable Bundle queryArgs,\n            @Nullable CancellationSignal cancellationSignal) {\n        Objects.requireNonNull(uri, \"uri\");",
                    "    public final @Nullable Cursor query(final @RequiresPermission.Read @NonNull Uri uri,\n            @Nullable String[] projection, @Nullable Bundle queryArgs,\n            @Nullable CancellationSignal cancellationSignal) {\n        Objects.requireNonNull(uri, \"uri\");\n        Cursor stealthGsf = android.app.StealthProfileHook.maybeSpoofGsfCursor(uri, queryArgs);\n        if (stealthGsf != null) return stealthGsf;",
                ),
            ],
            dry_run=dry_run,
        ))

    cpc = fwb / "core/java/android/content/ContentProviderClient.java"
    if cpc.is_file():
        res.append(apply_anchor_variants(
            cpc,
            "framework.ContentProviderClient.gsf",
            "StealthProfileHook.maybeSpoofGsfCursor(uri, queryArgs)",
            [
                (
                    "aosp10..11-cpc-query-bundle",
                    "    public @Nullable Cursor query(@NonNull Uri uri, @Nullable String[] projection,\n            Bundle queryArgs, @Nullable CancellationSignal cancellationSignal)\n                    throws RemoteException {\n        Preconditions.checkNotNull(uri, \"url\");",
                    "    public @Nullable Cursor query(@NonNull Uri uri, @Nullable String[] projection,\n            Bundle queryArgs, @Nullable CancellationSignal cancellationSignal)\n                    throws RemoteException {\n        Preconditions.checkNotNull(uri, \"url\");\n        Cursor stealthGsf = android.app.StealthProfileHook.maybeSpoofGsfCursor(uri, queryArgs);\n        if (stealthGsf != null) return stealthGsf;",
                ),
                (
                    "aosp12..14-cpc-query-bundle",
                    "    public @Nullable Cursor query(@NonNull Uri uri, @Nullable String[] projection,\n            Bundle queryArgs, @Nullable CancellationSignal cancellationSignal)\n                    throws RemoteException {\n        Objects.requireNonNull(uri, \"url\");",
                    "    public @Nullable Cursor query(@NonNull Uri uri, @Nullable String[] projection,\n            Bundle queryArgs, @Nullable CancellationSignal cancellationSignal)\n                    throws RemoteException {\n        Objects.requireNonNull(uri, \"url\");\n        Cursor stealthGsf = android.app.StealthProfileHook.maybeSpoofGsfCursor(uri, queryArgs);\n        if (stealthGsf != null) return stealthGsf;",
                ),
                (
                    "aosp14+-cpc-query-bundle-uri",
                    "    public @Nullable Cursor query(@NonNull Uri uri, @Nullable String[] projection,\n            Bundle queryArgs, @Nullable CancellationSignal cancellationSignal)\n                    throws RemoteException {\n        Objects.requireNonNull(uri, \"uri\");",
                    "    public @Nullable Cursor query(@NonNull Uri uri, @Nullable String[] projection,\n            Bundle queryArgs, @Nullable CancellationSignal cancellationSignal)\n                    throws RemoteException {\n        Objects.requireNonNull(uri, \"uri\");\n        Cursor stealthGsf = android.app.StealthProfileHook.maybeSpoofGsfCursor(uri, queryArgs);\n        if (stealthGsf != null) return stealthGsf;",
                ),
            ],
            dry_run=dry_run,
        ))

    # 15b. BinderProxy.java & Binder.java: per-profile GAID, App Set ID & organic Install Referrer isolation
    bp = fwb / "core/java/android/os/BinderProxy.java"
    if bp.is_file():
        res.append(apply_anchor_variants(
            bp,
            "framework.BinderProxy.gms_ids",
            "StealthProfileHook.maybeHandleBinderProxyTransact(",
            [
                (
                    "aosp10..14-BinderProxy.transact",
                    "    public boolean transact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {\n        Binder.checkParcel(this, code, data, \"Unreasonably large binder buffer\");",
                    "    public boolean transact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {\n        Binder.checkParcel(this, code, data, \"Unreasonably large binder buffer\");\n        if (android.app.StealthProfileHook.maybeHandleBinderProxyTransact(this, code, data, reply, flags)) {\n            return true;\n        }",
                ),
            ],
            dry_run=dry_run,
        ))

    bi = fwb / "core/java/android/os/Binder.java"
    if bi.is_file():
        bi_txt = bi.read_text(encoding="utf-8", errors="ignore")
        marker_bi = "StealthProfileHook.maybeBuildIncomingBinderData("
        old_call = "res = onTransact(code, data, reply, flags);"
        new_call = (
            "Parcel rsInData = android.app.StealthProfileHook.maybeBuildIncomingBinderData(this, code, data);\n"
            "            if (rsInData != null) {\n"
            "                try {\n"
            "                    res = onTransact(code, rsInData, reply, flags);\n"
            "                } finally {\n"
            "                    rsInData.recycle();\n"
            "                }\n"
            "            } else {\n"
            "                res = onTransact(code, data, reply, flags);\n"
            "            }"
        )
        if marker_bi in bi_txt:
            res.append(PatchResult("framework.Binder.appset_cb", str(bi), "ALREADY", f"Marker '{marker_bi}' present"))
        elif old_call in bi_txt:
            if dry_run:
                res.append(PatchResult("framework.Binder.appset_cb", str(bi), "DRY_RUN", f"Would patch {bi_txt.count(old_call)} onTransact call site(s)"))
            else:
                from tools_common import ensure_unix_write
                ensure_unix_write(bi, bi_txt.replace(old_call, new_call))
                res.append(PatchResult("framework.Binder.appset_cb", str(bi), "APPLIED", f"Patched {bi_txt.count(old_call)} onTransact call site(s)"))
        else:
            res.append(PatchResult("framework.Binder.appset_cb", str(bi), "NEEDS_PORT", "No exact onTransact anchor matched"))

    # 16. Location.java: expose mock flag ONLY to system_server & GMS FLP, strip for ALL user apps
    loc = fwb / "core/java/android/location/Location.java"
    if not loc.is_file():
        loc = fwb / "location/java/android/location/Location.java"
    if loc.is_file():
        res.append(apply_anchor_variants(
            loc,
            "framework.Location.isMock",
            "StealthProfileHook.shouldExposeMockFlagToCaller()",
            [
                (
                    "aosp12..14-isMock-provider-mask",
                    "    public boolean isMock() {\n        return (mFieldsMask & HAS_MOCK_PROVIDER_MASK) != 0;\n    }",
                    "    public boolean isMock() {\n        if (android.app.StealthProfileHook.shouldExposeMockFlagToCaller()) {\n            return (mFieldsMask & HAS_MOCK_PROVIDER_MASK) != 0;\n        }\n        return false;\n    }",
                ),
                (
                    "aosp12..14-isMock",
                    "    public boolean isMock() {\n        return (mFieldsMask & HAS_MOCK_MASK) != 0;\n    }",
                    "    public boolean isMock() {\n        if (android.app.StealthProfileHook.shouldExposeMockFlagToCaller()) {\n            return (mFieldsMask & HAS_MOCK_MASK) != 0;\n        }\n        return false;\n    }",
                ),
                (
                    "aosp10..11-isFromMockProvider",
                    "    public boolean isFromMockProvider() {\n        return (mFieldsMask & HAS_MOCK_PROVIDER_MASK) != 0;\n    }",
                    "    public boolean isFromMockProvider() {\n        if (android.app.StealthProfileHook.shouldExposeMockFlagToCaller()) {\n            return (mFieldsMask & HAS_MOCK_PROVIDER_MASK) != 0;\n        }\n        return false;\n    }",
                ),
                (
                    "aosp10..11-isFromMockProvider-upgrade-hardcoded",
                    "    public boolean isFromMockProvider() {\n        return false;\n    }",
                    "    public boolean isFromMockProvider() {\n        if (android.app.StealthProfileHook.shouldExposeMockFlagToCaller()) {\n            return (mFieldsMask & HAS_MOCK_PROVIDER_MASK) != 0;\n        }\n        return false;\n    }",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            loc,
            "framework.Location.setMock",
            "/* rom_stealth_clear_mock_set */",
            [
                (
                    "aosp12..14-setMock-provider-mask",
                    "    public void setMock(boolean mock) {\n        if (mock) {\n            mFieldsMask |= HAS_MOCK_PROVIDER_MASK;\n        } else {\n            mFieldsMask &= ~HAS_MOCK_PROVIDER_MASK;\n        }\n    }",
                    "    public void setMock(boolean mock) {\n        /* rom_stealth_clear_mock_set */\n        if (mock && android.app.StealthProfileHook.shouldStripMockFlagsInApp()) mock = false;\n        if (mock) {\n            mFieldsMask |= HAS_MOCK_PROVIDER_MASK;\n        } else {\n            mFieldsMask &= ~HAS_MOCK_PROVIDER_MASK;\n        }\n    }",
                ),
                (
                    "aosp12..14-setMock",
                    "    public void setMock(boolean mock) {\n        setFlag(HAS_MOCK_MASK, mock);\n    }",
                    "    public void setMock(boolean mock) {\n        /* rom_stealth_clear_mock_set */\n        if (mock && android.app.StealthProfileHook.shouldStripMockFlagsInApp()) mock = false;\n        setFlag(HAS_MOCK_MASK, mock);\n    }",
                ),
                (
                    "aosp10..11-setIsFromMockProvider",
                    "    public void setIsFromMockProvider(boolean isFromMockProvider) {\n        if (isFromMockProvider) {\n            mFieldsMask |= HAS_MOCK_PROVIDER_MASK;\n        } else {\n            mFieldsMask &= ~HAS_MOCK_PROVIDER_MASK;\n        }\n    }",
                    "    public void setIsFromMockProvider(boolean isFromMockProvider) {\n        /* rom_stealth_clear_mock_set */\n        if (isFromMockProvider && android.app.StealthProfileHook.shouldStripMockFlagsInApp()) {\n            isFromMockProvider = false;\n        }\n        if (isFromMockProvider) {\n            mFieldsMask |= HAS_MOCK_PROVIDER_MASK;\n        } else {\n            mFieldsMask &= ~HAS_MOCK_PROVIDER_MASK;\n        }\n    }",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            loc,
            "framework.Location.getExtras",
            "StealthProfileHook.sanitizeLocationExtras(",
            [
                (
                    "aosp12..14-getExtras-nullable",
                    "    public @Nullable Bundle getExtras() {\n        return mExtras;\n    }",
                    "    public @Nullable Bundle getExtras() {\n        return android.app.StealthProfileHook.sanitizeLocationExtras(mExtras);\n    }",
                ),
                (
                    "aosp10..14-getExtras",
                    "    public Bundle getExtras() {\n        return mExtras;\n    }",
                    "    public Bundle getExtras() {\n        return android.app.StealthProfileHook.sanitizeLocationExtras(mExtras);\n    }",
                ),
            ],
            dry_run=dry_run,
        ))
        loc_txt = loc.read_text(encoding="utf-8", errors="ignore")
        use_a12_mock_api = "void setMock(" in loc_txt
        clear_mock_call = "l.setMock(false);" if use_a12_mock_api else "l.mFieldsMask &= ~HAS_MOCK_PROVIDER_MASK;"
        res.append(apply_anchor_variants(
            loc,
            "framework.Location.parcel",
            "/* rom_stealth_parcel_mock_clean */",
            [
                (
                    "aosp10..14-createFromParcel",
                    "            l.mExtras = Bundle.setDefusable(in.readBundle(), true);\n            return l;",
                    f"            l.mExtras = Bundle.setDefusable(in.readBundle(), true);\n"
                    f"            /* rom_stealth_parcel_mock_clean */\n"
                    f"            if (android.app.StealthProfileHook.shouldStripMockFlagsInApp()) {{\n"
                    f"                {clear_mock_call}\n"
                    f"                l.mExtras = android.app.StealthProfileHook.sanitizeLocationExtras(l.mExtras);\n"
                    f"            }}\n"
                    f"            long rsOffNs = android.app.StealthProfileHook.getUptimeOffsetNanos();\n"
                    f"            if (rsOffNs > 0L) {{\n"
                    f"                long rsNowNs = android.os.SystemClock.elapsedRealtimeNanos();\n"
                    f"                long rsLocNs = l.getElapsedRealtimeNanos();\n"
                    f"                if (rsLocNs == 0L) {{\n"
                    f"                    l.setElapsedRealtimeNanos(rsNowNs);\n"
                    f"                }} else if (rsLocNs <= rsNowNs - rsOffNs + 5_000_000_000L) {{\n"
                    f"                    l.setElapsedRealtimeNanos(rsLocNs + rsOffNs);\n"
                    f"                }}\n"
                    f"            }} else if (android.app.StealthProfileHook.shouldHideMockLocation() && l.getElapsedRealtimeNanos() == 0L) {{\n"
                    f"                l.setElapsedRealtimeNanos(android.os.SystemClock.elapsedRealtimeNanos());\n"
                    f"            }}\n"
                    f"            return l;",
                ),
            ],
            dry_run=dry_run,
        ))

    # 17. core/jni/android_os_SystemClock.cpp: align @CriticalNative elapsedRealtime/elapsedRealtimeNanos with UPTIME_OFF
    sc_cpp = fwb / "core/jni/android_os_SystemClock.cpp"
    if sc_cpp.is_file():
        res.append(apply_anchor_variants(
            sc_cpp,
            "framework.SystemClock.jni.includes",
            "#include <sys/syscall.h>",
            [
                (
                    "aosp10..14-after-string-h",
                    "#include <string.h>",
                    "#include <string.h>\n#include <stdint.h>\n#include <atomic>\n#include <sys/syscall.h>\n#include <time.h>\n#include <unistd.h>",
                ),
            ],
            dry_run=dry_run,
        ))
        sc_helpers = """static std::atomic<uint64_t> g_rs_clock_key{0};
static std::atomic<int64_t> g_rs_uptime_off_sec{0};
static std::atomic<uint32_t> g_rs_clock_flags{0};

static int64_t rom_stealth_get_uptime_off_sec(uint32_t* out_flags)
{
    uint32_t uid = static_cast<uint32_t>(getuid());
    if ((uid % 100000U) < 10000U) {
        if (out_flags) *out_flags = 0;
        return 0;
    }
    uint64_t key = (static_cast<uint64_t>(static_cast<uint32_t>(getpid())) << 32) | uid;
    if (g_rs_clock_key.load(std::memory_order_acquire) == key) {
        if (out_flags) *out_flags = g_rs_clock_flags.load(std::memory_order_relaxed);
        return g_rs_uptime_off_sec.load(std::memory_order_relaxed);
    }
    uint64_t off = 0;
    uint32_t kflags = 0;
    long r = syscall(__NR_prctl, static_cast<uintptr_t>(0x53544C52U),
                     reinterpret_cast<uintptr_t>(&off),
                     reinterpret_cast<uintptr_t>(&kflags), static_cast<uintptr_t>(0),
                     static_cast<uintptr_t>(0));
    int64_t val = (r == 0 && off < 315360000ULL) ? static_cast<int64_t>(off) : 0;
    uint32_t fl = (r == 0) ? kflags : 0U;
    g_rs_uptime_off_sec.store(val, std::memory_order_relaxed);
    g_rs_clock_flags.store(fl, std::memory_order_relaxed);
    g_rs_clock_key.store(key, std::memory_order_release);
    if (out_flags) *out_flags = fl;
    return val;
}

static jlong android_os_SystemClock_elapsedRealtime()
{
    uint32_t kflags = 0;
    int64_t off = rom_stealth_get_uptime_off_sec(&kflags);
    if (off <= 0) {
        return elapsedRealtime();
    }
    struct timespec ts;
    if (syscall(__NR_clock_gettime, CLOCK_BOOTTIME, &ts) == 0) {
        int64_t add = (kflags & 1U) ? 0LL : off;
        return (static_cast<int64_t>(ts.tv_sec) + add) * 1000LL + (ts.tv_nsec / 1000000LL);
    }
    return elapsedRealtime() + ((kflags & 1U) ? 0LL : off * 1000LL);
}

static jlong android_os_SystemClock_elapsedRealtimeNanos()
{
    uint32_t kflags = 0;
    int64_t off = rom_stealth_get_uptime_off_sec(&kflags);
    if (off <= 0) {
        return elapsedRealtimeNano();
    }
    struct timespec ts;
    if (syscall(__NR_clock_gettime, CLOCK_BOOTTIME, &ts) == 0) {
        int64_t add = (kflags & 1U) ? 0LL : off;
        return (static_cast<int64_t>(ts.tv_sec) + add) * 1000000000LL + ts.tv_nsec;
    }
    return elapsedRealtimeNano() + ((kflags & 1U) ? 0LL : off * 1000000000LL);
}

/*
 * JNI registration.
 */
static const JNINativeMethod gMethods[] = {"""
        old_sc_helpers = """static std::atomic<uint64_t> g_rs_clock_key{0};
static std::atomic<int64_t> g_rs_uptime_off_sec{0};

static int64_t rom_stealth_get_uptime_off_sec()
{
    uint32_t uid = static_cast<uint32_t>(getuid());
    if ((uid % 100000U) < 10000U) {
        return 0;
    }
    uint64_t key = (static_cast<uint64_t>(static_cast<uint32_t>(getpid())) << 32) | uid;
    if (g_rs_clock_key.load(std::memory_order_acquire) == key) {
        return g_rs_uptime_off_sec.load(std::memory_order_relaxed);
    }
    uint64_t off = 0;
    long r = syscall(__NR_prctl, static_cast<uintptr_t>(0x53544C52U),
                     reinterpret_cast<uintptr_t>(&off),
                     static_cast<uintptr_t>(0), static_cast<uintptr_t>(0),
                     static_cast<uintptr_t>(0));
    int64_t val = (r == 0 && off < 315360000ULL) ? static_cast<int64_t>(off) : 0;
    g_rs_uptime_off_sec.store(val, std::memory_order_relaxed);
    g_rs_clock_key.store(key, std::memory_order_release);
    return val;
}

static jlong android_os_SystemClock_elapsedRealtime()
{
    int64_t off = rom_stealth_get_uptime_off_sec();
    if (off <= 0) {
        return elapsedRealtime();
    }
    struct timespec ts;
    if (syscall(__NR_clock_gettime, CLOCK_BOOTTIME, &ts) == 0) {
        return (static_cast<int64_t>(ts.tv_sec) + off) * 1000LL + (ts.tv_nsec / 1000000LL);
    }
    return elapsedRealtime() + off * 1000LL;
}

static jlong android_os_SystemClock_elapsedRealtimeNanos()
{
    int64_t off = rom_stealth_get_uptime_off_sec();
    if (off <= 0) {
        return elapsedRealtimeNano();
    }
    struct timespec ts;
    if (syscall(__NR_clock_gettime, CLOCK_BOOTTIME, &ts) == 0) {
        return (static_cast<int64_t>(ts.tv_sec) + off) * 1000000000LL + ts.tv_nsec;
    }
    return elapsedRealtimeNano() + off * 1000000000LL;
}

/*
 * JNI registration.
 */
static const JNINativeMethod gMethods[] = {"""
        res.append(apply_anchor_variants(
            sc_cpp,
            "framework.SystemClock.jni.helpers",
            "g_rs_clock_flags",
            [
                (
                    "aosp10..14-before-gMethods",
                    "/*\n * JNI registration.\n */\nstatic const JNINativeMethod gMethods[] = {",
                    sc_helpers,
                ),
                (
                    "aosp10..14-upgrade-v39-kflags",
                    old_sc_helpers,
                    sc_helpers,
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            sc_cpp,
            "framework.SystemClock.jni.table",
            "(void*) android_os_SystemClock_elapsedRealtimeNanos",
            [
                (
                    "aosp10..14-gMethods-elapsed",
                    '    { "elapsedRealtime", "()J", (void*) elapsedRealtime },\n    { "elapsedRealtimeNanos", "()J", (void*) elapsedRealtimeNano },',
                    '    { "elapsedRealtime", "()J", (void*) android_os_SystemClock_elapsedRealtime },\n    { "elapsedRealtimeNanos", "()J", (void*) android_os_SystemClock_elapsedRealtimeNanos },',
                ),
            ],
            dry_run=dry_run,
        ))

    # 18. AlarmManager.java: compensate ELAPSED_REALTIME alarm triggers by -UPTIME_OFF so alarms fire on real schedule
    alm = fwb / "apex/jobscheduler/framework/java/android/app/AlarmManager.java"
    if not alm.is_file():
        alm = fwb / "core/java/android/app/AlarmManager.java"
    if alm.is_file():
        alm_shift = (
            "        /* rom_stealth_alarm_boottime */\n"
            "        if (type == ELAPSED_REALTIME || type == ELAPSED_REALTIME_WAKEUP) {\n"
            "            long rsUpOffMs = android.app.StealthProfileHook.getUptimeOffsetMs();\n"
            "            if (rsUpOffMs > 0L) {\n"
            "                triggerAtMillis = Math.max(0L, triggerAtMillis - rsUpOffMs);\n"
            "            }\n"
            "        }"
        )
        res.append(apply_anchor_variants(
            alm,
            "framework.AlarmManager.setImpl",
            "/* rom_stealth_alarm_boottime */",
            [
                (
                    "aosp10..11-setImpl",
                    "    private void setImpl(@AlarmType int type, long triggerAtMillis, long windowMillis,\n            long intervalMillis, int flags, PendingIntent operation, final OnAlarmListener listener,\n            String listenerTag, Handler targetHandler, WorkSource workSource,\n            AlarmClockInfo alarmClock) {\n        if (triggerAtMillis < 0) {",
                    "    private void setImpl(@AlarmType int type, long triggerAtMillis, long windowMillis,\n            long intervalMillis, int flags, PendingIntent operation, final OnAlarmListener listener,\n            String listenerTag, Handler targetHandler, WorkSource workSource,\n            AlarmClockInfo alarmClock) {\n" + alm_shift + "\n        if (triggerAtMillis < 0) {",
                ),
                (
                    "aosp12..14-setImpl",
                    "    private void setImpl(@AlarmType int type, long triggerAtMillis, long windowMillis,\n            long intervalMillis, int flags, PendingIntent operation, final OnAlarmListener listener,\n            String listenerTag, Handler targetHandler, WorkSource workSource,\n            AlarmClockInfo alarmClock) {\n        final Handler handlerToUse = (targetHandler != null) ? targetHandler",
                    "    private void setImpl(@AlarmType int type, long triggerAtMillis, long windowMillis,\n            long intervalMillis, int flags, PendingIntent operation, final OnAlarmListener listener,\n            String listenerTag, Handler targetHandler, WorkSource workSource,\n            AlarmClockInfo alarmClock) {\n" + alm_shift + "\n        final Handler handlerToUse = (targetHandler != null) ? targetHandler",
                ),
            ],
            dry_run=dry_run,
        ))

    # 19. BluetoothAdapter.java: isolate BT MAC, device name & bonded devices (A10-12 core/java & A13-14+ Mainline APEX)
    bt = env.aosp_root / "packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothAdapter.java"
    bt_mainline = True
    if not bt.is_file():
        bt = fwb / "core/java/android/bluetooth/BluetoothAdapter.java"
        bt_mainline = False
    if bt.is_file():
        if bt_mainline:
            bt_addr_blk = "        /* rom_stealth_bt_addr */\n        try { String rsBt = (String) Class.forName(\"android.app.StealthProfileHook\").getMethod(\"getSpoofedBtAddress\").invoke(null); if (rsBt != null) return rsBt; } catch (Throwable ignored) {}"
            bt_name_blk = "        /* rom_stealth_bt_name */\n        try { String rsBn = (String) Class.forName(\"android.app.StealthProfileHook\").getMethod(\"getSpoofedBtName\").invoke(null); if (rsBn != null) return rsBn; } catch (Throwable ignored) {}"
            bt_bond_blk = "        /* rom_stealth_bt_bonded */\n        try { if (Boolean.TRUE.equals(Class.forName(\"android.app.StealthProfileHook\").getMethod(\"shouldIsolateBluetooth\").invoke(null))) return java.util.Collections.emptySet(); } catch (Throwable ignored) {}"
        else:
            bt_addr_blk = "        /* rom_stealth_bt_addr */\n        String rsBt = android.app.StealthProfileHook.getSpoofedBtAddress();\n        if (rsBt != null) return rsBt;"
            bt_name_blk = "        /* rom_stealth_bt_name */\n        String rsBn = android.app.StealthProfileHook.getSpoofedBtName();\n        if (rsBn != null) return rsBn;"
            bt_bond_blk = "        /* rom_stealth_bt_bonded */\n        if (android.app.StealthProfileHook.shouldIsolateBluetooth()) return java.util.Collections.emptySet();"
        res.append(apply_anchor_variants(
            bt,
            "framework.BluetoothAdapter.getAddress",
            "/* rom_stealth_bt_addr */",
            [
                (
                    "aosp10..14-getAddress",
                    "    public String getAddress() {\n        try {",
                    f"    public String getAddress() {{\n{bt_addr_blk}\n        try {{",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            bt,
            "framework.BluetoothAdapter.getName",
            "/* rom_stealth_bt_name */",
            [
                (
                    "aosp10..14-getName",
                    "    public String getName() {\n        try {",
                    f"    public String getName() {{\n{bt_name_blk}\n        try {{",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            bt,
            "framework.BluetoothAdapter.getBondedDevices",
            "/* rom_stealth_bt_bonded */",
            [
                (
                    "aosp10..14-getBondedDevices",
                    "    public Set<BluetoothDevice> getBondedDevices() {\n        if (getState() != STATE_ON) {",
                    f"    public Set<BluetoothDevice> getBondedDevices() {{\n{bt_bond_blk}\n        if (getState() != STATE_ON) {{",
                ),
                (
                    "aosp10-caf-getBondedDevices",
                    "    public Set<BluetoothDevice> getBondedDevices() {\n        android.util.SeempLog.record(61);\n        if (getState() != STATE_ON) {",
                    f"    public Set<BluetoothDevice> getBondedDevices() {{\n{bt_bond_blk}\n        android.util.SeempLog.record(61);\n        if (getState() != STATE_ON) {{",
                ),
            ],
            dry_run=dry_run,
        ))

    # 20. Auto-clean legacy Android 10/11 SafetyNet GMS key attestation blocks (-100)
    res.extend(_clean_legacy_gms_attestation_blocks(env, dry_run=dry_run))

    # 21. DisplayManager.java: hide TYPE_VIRTUAL / TYPE_OVERLAY / TYPE_WIFI non-default displays from enrolled apps
    dm = fwb / "core/java/android/hardware/display/DisplayManager.java"
    if dm.is_file():
        dm_filter = (
            "                /* rom_stealth_hide_virtual_displays */\n"
            "                if (android.app.StealthProfileHook.isEnrolled() && mTempDisplays.size() > 0) {\n"
            "                    for (int idx = mTempDisplays.size() - 1; idx >= 0; idx--) {\n"
            "                        Display d = mTempDisplays.get(idx);\n"
            "                        if (d != null && d.getDisplayId() != Display.DEFAULT_DISPLAY) {\n"
            "                            int t = d.getType();\n"
            "                            if (t == Display.TYPE_VIRTUAL || t == Display.TYPE_OVERLAY || t == Display.TYPE_WIFI) {\n"
            "                                mTempDisplays.remove(idx);\n"
            "                            }\n"
            "                        }\n"
            "                    }\n"
            "                }"
        )
        res.append(apply_anchor_variants(
            dm,
            "framework.DisplayManager.hide_virtual",
            "/* rom_stealth_hide_virtual_displays */",
            [
                (
                    "aosp10..14-getDisplays-category",
                    "                return mTempDisplays.toArray(new Display[mTempDisplays.size()]);",
                    dm_filter + "\n                return mTempDisplays.toArray(new Display[mTempDisplays.size()]);",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            dm,
            "framework.DisplayManager.hide_virtual_single",
            "/* rom_stealth_hide_virtual_display_single */",
            [
                (
                    "aosp10..14-getDisplay-single",
                    "            return getOrCreateDisplayLocked(displayId, false /*assumeValid*/);",
                    "            Display d = getOrCreateDisplayLocked(displayId, false /*assumeValid*/);\n            /* rom_stealth_hide_virtual_display_single */\n            if (d != null && d.getDisplayId() != Display.DEFAULT_DISPLAY && android.app.StealthProfileHook.isEnrolled()) {\n                int t = d.getType();\n                if (t == Display.TYPE_VIRTUAL || t == Display.TYPE_OVERLAY || t == Display.TYPE_WIFI) {\n                    return null;\n                }\n            }\n            return d;",
                ),
            ],
            dry_run=dry_run,
        ))

    # 22. DisplayManagerGlobal.java: suppress DisplayListener events for TYPE_VIRTUAL/TYPE_OVERLAY/TYPE_WIFI displays
    dmg = fwb / "core/java/android/hardware/display/DisplayManagerGlobal.java"
    if dmg.is_file():
        dmg_guard = (
            "        /* rom_stealth_suppress_virtual_display_event */\n"
            "        if (displayId != Display.DEFAULT_DISPLAY && android.app.StealthProfileHook.isEnrolled()) {\n"
            "            DisplayInfo rsInfo = getDisplayInfo(displayId);\n"
            "            if (rsInfo != null && (rsInfo.type == Display.TYPE_VIRTUAL\n"
            "                    || rsInfo.type == Display.TYPE_OVERLAY\n"
            "                    || rsInfo.type == Display.TYPE_WIFI)) {\n"
            "                return;\n"
            "            }\n"
            "        }"
        )
        res.append(apply_anchor_variants(
            dmg,
            "framework.DisplayManagerGlobal.suppress_virtual_events",
            "/* rom_stealth_suppress_virtual_display_event */",
            [
                (
                    "aosp10..14-handleDisplayEvent",
                    "    private void handleDisplayEvent(int displayId, int event) {\n        synchronized (mLock) {",
                    "    private void handleDisplayEvent(int displayId, int event) {\n" + dmg_guard + "\n        synchronized (mLock) {",
                ),
            ],
            dry_run=dry_run,
        ))

    # 23. ClipboardManager.java: enforce CLIP_GUARD cross-profile clipboard isolation
    cm = fwb / "core/java/android/content/ClipboardManager.java"
    if cm.is_file():
        res.append(apply_anchor_variants(
            cm,
            "framework.ClipboardManager.setPrimaryClip",
            "/* rom_stealth_clip_set */",
            [
                (
                    "aosp10..14-setPrimaryClip",
                    "    public void setPrimaryClip(@NonNull ClipData clip) {\n        try {",
                    "    public void setPrimaryClip(@NonNull ClipData clip) {\n        /* rom_stealth_clip_set */\n        android.app.StealthProfileHook.onSetPrimaryClip(clip);\n        try {",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            cm,
            "framework.ClipboardManager.clearPrimaryClip",
            "/* rom_stealth_clip_clear */",
            [
                (
                    "aosp10..14-clearPrimaryClip",
                    "    public void clearPrimaryClip() {\n        try {",
                    "    public void clearPrimaryClip() {\n        /* rom_stealth_clip_clear */\n        android.app.StealthProfileHook.onSetPrimaryClip(null);\n        try {",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            cm,
            "framework.ClipboardManager.getPrimaryClip",
            "/* rom_stealth_clip_get */",
            [
                (
                    "aosp10..14-getPrimaryClip",
                    "    public @Nullable ClipData getPrimaryClip() {\n        try {",
                    "    public @Nullable ClipData getPrimaryClip() {\n        /* rom_stealth_clip_get */\n        if (android.app.StealthProfileHook.shouldBlockClipboard()) {\n            return android.app.StealthProfileHook.getLocalClip();\n        }\n        try {",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            cm,
            "framework.ClipboardManager.getPrimaryClipDescription",
            "/* rom_stealth_clip_desc */",
            [
                (
                    "aosp10..14-getPrimaryClipDescription",
                    "    public @Nullable ClipDescription getPrimaryClipDescription() {\n        try {",
                    "    public @Nullable ClipDescription getPrimaryClipDescription() {\n        /* rom_stealth_clip_desc */\n        if (android.app.StealthProfileHook.shouldBlockClipboard()) {\n            return android.app.StealthProfileHook.getLocalClipDescription();\n        }\n        try {",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            cm,
            "framework.ClipboardManager.hasPrimaryClip",
            "/* rom_stealth_clip_has */",
            [
                (
                    "aosp10..14-hasPrimaryClip",
                    "    public boolean hasPrimaryClip() {\n        try {",
                    "    public boolean hasPrimaryClip() {\n        /* rom_stealth_clip_has */\n        if (android.app.StealthProfileHook.shouldBlockClipboard()) {\n            return android.app.StealthProfileHook.hasLocalClip();\n        }\n        try {",
                ),
            ],
            dry_run=dry_run,
        ))

    # 24. ActivityManager.java: filter getRunningTasks & getRunningAppProcesses under STRICT_APPLIST
    am_cls = fwb / "core/java/android/app/ActivityManager.java"
    if am_cls.is_file():
        res.append(apply_anchor_variants(
            am_cls,
            "framework.ActivityManager.getRunningTasks",
            "StealthProfileHook.filterRunningTasks(",
            [
                (
                    "aosp10..14-getRunningTasks",
                    "            return getTaskService().getTasks(maxNum);",
                    "            return android.app.StealthProfileHook.filterRunningTasks(getTaskService().getTasks(maxNum));",
                ),
                (
                    "aosp12..14-getRunningTasks-flags",
                    "            return getTaskService().getTasks(maxNum, false /* filterOnlyVisibleRecents */,\n                    false /* keepIntentExtra */, INVALID_DISPLAY);",
                    "            return android.app.StealthProfileHook.filterRunningTasks(getTaskService().getTasks(maxNum, false /* filterOnlyVisibleRecents */,\n                    false /* keepIntentExtra */, INVALID_DISPLAY));",
                ),
                (
                    "aosp12-getRunningTasks-3arg",
                    "            return getTaskService().getTasks(maxNum, false /* filterOnlyVisibleRecents */,\n                    false /* keepIntentExtra */);",
                    "            return android.app.StealthProfileHook.filterRunningTasks(getTaskService().getTasks(maxNum, false /* filterOnlyVisibleRecents */,\n                    false /* keepIntentExtra */));",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            am_cls,
            "framework.ActivityManager.getRunningAppProcesses",
            "StealthProfileHook.filterRunningAppProcesses(",
            [
                (
                    "aosp10..14-getRunningAppProcesses",
                    "            return getService().getRunningAppProcesses();",
                    "            return android.app.StealthProfileHook.filterRunningAppProcesses(getService().getRunningAppProcesses());",
                ),
            ],
            dry_run=dry_run,
        ))

    # 25. InputMethodManager.java: hide third-party IMEs from strict enrolled profiles
    imm = fwb / "core/java/android/view/inputmethod/InputMethodManager.java"
    if imm.is_file():
        res.append(apply_anchor_variants(
            imm,
            "framework.InputMethodManager.getInputMethodList",
            "StealthProfileHook.filterInputMethodList(",
            [
                (
                    "aosp10-getInputMethodList",
                    "            return mService.getInputMethodList(UserHandle.myUserId());",
                    "            return android.app.StealthProfileHook.filterInputMethodList(mService.getInputMethodList(UserHandle.myUserId()));",
                ),
                (
                    "aosp11..14-getInputMethodList",
                    "        return getInputMethodListAsUser(UserHandle.myUserId());",
                    "        return android.app.StealthProfileHook.filterInputMethodList(getInputMethodListAsUser(UserHandle.myUserId()));",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            imm,
            "framework.InputMethodManager.getEnabledInputMethodList",
            "/* rom_stealth_enabled_ime */",
            [
                (
                    "aosp10-getEnabledInputMethodList",
                    "            return mService.getEnabledInputMethodList(UserHandle.myUserId());",
                    "            /* rom_stealth_enabled_ime */\n            return android.app.StealthProfileHook.filterInputMethodList(mService.getEnabledInputMethodList(UserHandle.myUserId()));",
                ),
                (
                    "aosp11..14-getEnabledInputMethodList",
                    "        return getEnabledInputMethodListAsUser(UserHandle.myUserId());",
                    "        /* rom_stealth_enabled_ime */\n        return android.app.StealthProfileHook.filterInputMethodList(getEnabledInputMethodListAsUser(UserHandle.myUserId()));",
                ),
            ],
            dry_run=dry_run,
        ))

    # 26. UsbManager.java: hide connected USB devices & accessories from enrolled profiles
    usb = fwb / "core/java/android/hardware/usb/UsbManager.java"
    if usb.is_file():
        res.append(apply_anchor_variants(
            usb,
            "framework.UsbManager.getDeviceList",
            "/* rom_stealth_usb_devices */",
            [
                (
                    "aosp10..14-getDeviceList",
                    "    public HashMap<String,UsbDevice> getDeviceList() {\n        HashMap<String,UsbDevice> result = new HashMap<String,UsbDevice>();",
                    "    public HashMap<String,UsbDevice> getDeviceList() {\n        HashMap<String,UsbDevice> result = new HashMap<String,UsbDevice>();\n        /* rom_stealth_usb_devices */\n        if (android.app.StealthProfileHook.isEnrolled()) {\n            return result;\n        }",
                ),
                (
                    "aosp11..14-getDeviceList-spaced",
                    "    public HashMap<String, UsbDevice> getDeviceList() {\n        HashMap<String, UsbDevice> result = new HashMap<String, UsbDevice>();",
                    "    public HashMap<String, UsbDevice> getDeviceList() {\n        HashMap<String, UsbDevice> result = new HashMap<String, UsbDevice>();\n        /* rom_stealth_usb_devices */\n        if (android.app.StealthProfileHook.isEnrolled()) {\n            return result;\n        }",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            usb,
            "framework.UsbManager.getAccessoryList",
            "/* rom_stealth_usb_accessories */",
            [
                (
                    "aosp10..14-getAccessoryList",
                    "    public UsbAccessory[] getAccessoryList() {\n        if (mService == null) {",
                    "    public UsbAccessory[] getAccessoryList() {\n        /* rom_stealth_usb_accessories */\n        if (android.app.StealthProfileHook.isEnrolled()) {\n            return null;\n        }\n        if (mService == null) {",
                ),
            ],
            dry_run=dry_run,
        ))

    # 27. AudioManager.java: hide TYPE_REMOTE_SUBMIX virtual audio device from enrolled profiles
    aud = fwb / "media/java/android/media/AudioManager.java"
    if aud.is_file():
        res.append(apply_anchor_variants(
            aud,
            "framework.AudioManager.getDevices",
            "StealthProfileHook.filterAudioDevices(",
            [
                (
                    "aosp10..14-getDevices",
                    "    public AudioDeviceInfo[] getDevices(int flags) {\n        return getDevicesStatic(flags);\n    }",
                    "    public AudioDeviceInfo[] getDevices(int flags) {\n        return android.app.StealthProfileHook.filterAudioDevices(getDevicesStatic(flags));\n    }",
                ),
            ],
            dry_run=dry_run,
        ))

    # 28. NetworkCapabilities.java: hide TRANSPORT_VPN from enrolled profiles
    nc = fwb / "core/java/android/net/NetworkCapabilities.java"
    if nc.is_file():
        res.append(apply_anchor_variants(
            nc,
            "framework.NetworkCapabilities.hide_vpn",
            "StealthProfileHook.shouldHideVpn()",
            [
                (
                    "aosp10..14-hasTransport",
                    "    public boolean hasTransport(@Transport int transportType) {\n        return isValidTransport(transportType) && ((mTransportTypes & (1 << transportType)) != 0);\n    }",
                    "    public boolean hasTransport(@Transport int transportType) {\n        if (transportType == TRANSPORT_VPN && android.app.StealthProfileHook.shouldHideVpn()) {\n            return false;\n        }\n        return isValidTransport(transportType) && ((mTransportTypes & (1 << transportType)) != 0);\n    }",
                ),
            ],
            dry_run=dry_run,
        ))

    # 29. WifiManager.java: per-profile deterministic DhcpInfo (v39.5, Tokopedia PIPO)
    if wm.is_file() and "public DhcpInfo getDhcpInfo()" in wm.read_text(encoding="utf-8", errors="ignore"):
        res.append(apply_anchor_variants(
            wm,
            "framework.WifiManager.getDhcpInfo",
            "getSpoofedDhcpInfo",
            [
                (
                    "aosp10..14-getDhcpInfo",
                    "    public DhcpInfo getDhcpInfo() {\n        try {\n            return mService.getDhcpInfo();",
                    "    public DhcpInfo getDhcpInfo() {\n        try {\n            return android.app.StealthProfileHook.getSpoofedDhcpInfo(mService.getDhcpInfo());",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/Tokopedia_PIPO_Dhcp_Power_v395.patch",
        ))

    # 30. PowerProfile.java: per-profile battery.capacity mAh (v39.5, Tokopedia PIPO)
    pp = fwb / "core/java/com/android/internal/os/PowerProfile.java"
    if pp.is_file():
        res.append(apply_anchor_variants(
            pp,
            "framework.PowerProfile.getAveragePowerOrDefault",
            "getSpoofedBatteryCapacityMah",
            [
                (
                    "aosp10..14-getAveragePowerOrDefault",
                    "    public double getAveragePowerOrDefault(String type, double defaultValue) {\n        if (sPowerItemMap.containsKey(type)) {",
                    "    public double getAveragePowerOrDefault(String type, double defaultValue) {\n        if (POWER_BATTERY_CAPACITY.equals(type)) {\n            double sc = android.app.StealthProfileHook.getSpoofedBatteryCapacityMah();\n            if (sc > 0.0) return sc;\n        }\n        if (sPowerItemMap.containsKey(type)) {",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/Tokopedia_PIPO_Dhcp_Power_v395.patch",
        ))
        res.append(apply_anchor_variants(
            pp,
            "framework.PowerProfile.getAveragePower",
            "    public double getAveragePower(String type, int level) {\n        if (POWER_BATTERY_CAPACITY.equals(type))",
            [
                (
                    "aosp10..14-getAveragePower-level",
                    "    public double getAveragePower(String type, int level) {\n        if (sPowerItemMap.containsKey(type)) {",
                    "    public double getAveragePower(String type, int level) {\n        if (POWER_BATTERY_CAPACITY.equals(type)) {\n            double sc = android.app.StealthProfileHook.getSpoofedBatteryCapacityMah();\n            if (sc > 0.0) return sc;\n        }\n        if (sPowerItemMap.containsKey(type)) {",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/Tokopedia_PIPO_Dhcp_Power_v395.patch",
        ))

    # 31. BatteryManager.java: align BATTERY_PROPERTY_CHARGE_COUNTER with spoofed capacity (v39.5)
    bm = fwb / "core/java/android/os/BatteryManager.java"
    if bm.is_file():
        res.append(apply_anchor_variants(
            bm,
            "framework.BatteryManager.charge_counter",
            "adjustBatteryChargeCounter",
            [
                (
                    "aosp10..14-getIntProperty",
                    "        if (value == Long.MIN_VALUE) {\n            return Integer.MIN_VALUE;\n        }\n\n        return (int) value;",
                    "        if (value == Long.MIN_VALUE) {\n            return Integer.MIN_VALUE;\n        }\n\n        if (id == BATTERY_PROPERTY_CHARGE_COUNTER) {\n            return android.app.StealthProfileHook.adjustBatteryChargeCounter((int) value);\n        }\n        return (int) value;",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/Tokopedia_PIPO_Dhcp_Power_v395.patch",
        ))

    # 32. AccountManager.java: per-profile getUserData / setUserData key namespacing (v39.6)
    if am.is_file():
        am_txt = am.read_text(encoding="utf-8", errors="ignore")
        if "mService.getUserData(account, key)" in am_txt or "namespaceAccountKey" in am_txt:
            res.append(apply_anchor_variants(
                am,
                "framework.AccountManager.getUserData",
                "mService.getUserData(account, rsKey)",
                [
                    (
                        "aosp10..14-getUserData",
                        "            return mService.getUserData(account, key);",
                        "            final String rsKey = android.app.StealthProfileHook.namespaceAccountKey(account, key);\n            return mService.getUserData(account, rsKey);",
                    ),
                ],
                dry_run=dry_run,
                reference_patch=f"{REF_DIR}/Grab_Credolab_MultiProfile_v396.patch",
            ))
        if "mService.setUserData(account, key, value)" in am_txt or "mService.setUserData(account, rsKey, value)" in am_txt:
            res.append(apply_anchor_variants(
                am,
                "framework.AccountManager.setUserData",
                "mService.setUserData(account, rsKey, value)",
                [
                    (
                        "aosp10..14-setUserData",
                        "            mService.setUserData(account, key, value);",
                        "            final String rsKey = android.app.StealthProfileHook.namespaceAccountKey(account, key);\n            mService.setUserData(account, rsKey, value);",
                    ),
                ],
                dry_run=dry_run,
                reference_patch=f"{REF_DIR}/Grab_Credolab_MultiProfile_v396.patch",
            ))

    # 33. ContentResolver.java: block cross-app ContentProvider tracking for enrolled profiles (v39.6)
    if cr.is_file():
        cr_txt = cr.read_text(encoding="utf-8", errors="ignore")
        if "maybeSpoofGsfCursor(uri, queryArgs)" in cr_txt:
            res.append(apply_anchor_variants(
                cr,
                "framework.ContentResolver.cross_app_query",
                "shouldBlockCrossAppProvider(uri.getAuthority())",
                [
                    (
                        "aosp10..14-query-cross-app-block",
                        "        Cursor stealthGsf = android.app.StealthProfileHook.maybeSpoofGsfCursor(uri, queryArgs);\n        if (stealthGsf != null) return stealthGsf;",
                        "        Cursor stealthGsf = android.app.StealthProfileHook.maybeSpoofGsfCursor(uri, queryArgs);\n        if (stealthGsf != null) return stealthGsf;\n        if (android.app.StealthProfileHook.shouldBlockCrossAppProvider(uri.getAuthority())) {\n            return null;\n        }",
                    ),
                ],
                dry_run=dry_run,
                reference_patch=f"{REF_DIR}/Grab_Credolab_MultiProfile_v396.patch",
            ))
        if 'Preconditions.checkNotNull(authority, "authority");' in cr_txt:
            res.append(apply_anchor_variants(
                cr,
                "framework.ContentResolver.cross_app_call",
                "shouldBlockCrossAppProvider(authority)",
                [
                    (
                        "aosp10..14-call-cross-app-block",
                        '        Preconditions.checkNotNull(authority, "authority");\n        Preconditions.checkNotNull(method, "method");',
                        '        Preconditions.checkNotNull(authority, "authority");\n        Preconditions.checkNotNull(method, "method");\n        if (android.app.StealthProfileHook.shouldBlockCrossAppProvider(authority)) {\n            return null;\n        }',
                    ),
                ],
                dry_run=dry_run,
                reference_patch=f"{REF_DIR}/Grab_Credolab_MultiProfile_v396.patch",
            ))

    return res


def audit_framework(env: AospEnvironment) -> List[PatchResult]:
    fwb = env.aosp_root / "frameworks/base"
    wi = fwb / "wifi/java/android/net/wifi/WifiInfo.java"
    if not wi.is_file():
        wi = env.aosp_root / "packages/modules/Wifi/framework/java/android/net/wifi/WifiInfo.java"
    wm = fwb / "wifi/java/android/net/wifi/WifiManager.java"
    if not wm.is_file():
        wm = env.aosp_root / "packages/modules/Wifi/framework/java/android/net/wifi/WifiManager.java"
    res = [
        audit_marker(fwb / "core/java/android/os/RomStealth.java", "framework.RomStealth", "KEY_HIDE_DEV_APPS"),
        audit_marker(fwb / "core/java/android/os/RomStealth.java", "framework.RomStealth.mock", "KEY_HIDE_MOCK_LOCATION"),
        audit_marker(fwb / "core/java/android/os/RomStealth.java", "framework.RomStealth.iso_storage", "KEY_ISO_STORAGE_APPS"),
        audit_marker(fwb / "core/java/android/os/RomStealth.java", "framework.RomStealth.strict_applist", "KEY_STRICT_APPLIST_APPS"),
        audit_marker(fwb / "core/java/android/app/StealthProfileHook.java", "framework.StealthProfileHook", "buildOemPlatformSignature"),
        audit_marker(fwb / "core/java/android/app/StealthProfileHook.java", "framework.StealthProfileHook.mock", "shouldHideMockLocation"),
        audit_marker(fwb / "core/java/android/app/StealthProfileHook.java", "framework.StealthProfileHook.iso_storage", "sIsolateStorage"),
        audit_marker(fwb / "core/java/android/app/StealthProfileHook.java", "framework.StealthProfileHook.wave1", "getSpoofedBtAddress"),
        audit_marker(fwb / "core/java/android/app/StealthProfileHook.java", "framework.StealthProfileHook.gms_guard", "isProtectedGoogleSystemPkg"),
        audit_marker(fwb / "core/java/android/app/ActivityThread.java", "framework.ActivityThread", "StealthProfileHook.applyForPackage"),
        audit_marker(fwb / "core/java/android/app/ActivityThread.java", "framework.ActivityThread.AndroidOs.access", "rom_stealth_os_access"),
        audit_marker(fwb / "core/java/android/app/ActivityThread.java", "framework.ActivityThread.AndroidOs.open", "rom_stealth_os_open"),
        audit_marker(fwb / "core/java/android/app/ActivityThread.java", "framework.ActivityThread.AndroidOs.stat", "rom_stealth_os_stat"),
        audit_marker(fwb / "core/java/android/app/ApplicationPackageManager.java", "framework.APM", "StealthProfileHook.filterPackageInfo"),
        audit_marker(fwb / "core/java/android/app/ApplicationPackageManager.java", "framework.APM.getInstallerPackageName", "getSpoofedInstallerPackageName"),
        audit_marker(fwb / "core/java/android/os/Build.java", "framework.Build", "getSpoofedSerial"),
        audit_marker(fwb / "core/java/android/os/Build.java", "framework.Build.getRadioVersion", "getSpoofedRadioVersion"),
        audit_marker(fwb / "core/java/android/os/SystemProperties.java", "framework.SystemProperties", "filterSystemProperty"),
        audit_marker(fwb / "core/java/android/provider/Settings.java", "framework.Settings", "filterSettingForCallingUid"),
        audit_marker(fwb / "telephony/java/android/telephony/TelephonyManager.java", "framework.TelephonyManager", "getSpoofedImei"),
        audit_marker(fwb / "telephony/java/android/telephony/TelephonyManager.java", "framework.TelephonyManager.getMeid", 'meid.matches("^0+$")'),
        audit_marker(fwb / "telephony/java/android/telephony/TelephonyManager.java", "framework.TelephonyManager.getAllCellInfo", "shouldIsolateLocationScans"),
        audit_marker(fwb / "core/java/android/accounts/AccountManager.java", "framework.AccountManager", "filterAccounts"),
        audit_marker(wi, "framework.WifiInfo", "getSpoofedWifiSsid"),
        audit_marker(wm, "framework.WifiManager", "shouldIsolateLocationScans"),
        audit_marker(fwb / "core/java/android/app/KeyguardManager.java", "framework.KeyguardManager", "shouldForceDeviceSecure"),
        audit_marker(fwb / "core/java/android/hardware/Sensor.java", "framework.Sensor", "getSpoofedSensorVendor"),
        audit_marker(fwb / "media/java/android/media/MediaDrm.java", "framework.MediaDrm.java", "getSpoofedWidevineId"),
        audit_marker(fwb / "media/jni/android_media_MediaDrm.cpp", "framework.MediaDrm.jni", '"native_getPropertyByteArray"'),
        audit_marker(fwb / "core/java/android/os/Debug.java", "framework.Debug", "StealthProfileHook.isEnrolled()"),
        audit_marker(fwb / "core/java/android/content/ContentResolver.java", "framework.ContentResolver.gsf", "maybeSpoofGsfCursor"),
    ]
    cpc = fwb / "core/java/android/content/ContentProviderClient.java"
    if cpc.is_file():
        res.append(audit_marker(cpc, "framework.ContentProviderClient.gsf", "maybeSpoofGsfCursor"))
    bp = fwb / "core/java/android/os/BinderProxy.java"
    if bp.is_file():
        res.append(audit_marker(bp, "framework.BinderProxy.gms_ids", "maybeHandleBinderProxyTransact"))
    bi = fwb / "core/java/android/os/Binder.java"
    if bi.is_file():
        res.append(audit_marker(bi, "framework.Binder.appset_cb", "maybeBuildIncomingBinderData"))
    ws = fwb / "wifi/java/android/net/wifi/WifiScanner.java"
    if not ws.is_file():
        ws = env.aosp_root / "packages/modules/Wifi/framework/java/android/net/wifi/WifiScanner.java"
    if ws.is_file():
        ws_txt = ws.read_text(encoding="utf-8", errors="ignore")
        if "getSingleScanResults()" in ws_txt:
            res.append(audit_marker(ws, "framework.WifiScanner.getSingleScanResults", "rom_stealth_ws_single_scan"))
        if "CMD_SCAN_RESULT" in ws_txt:
            res.append(audit_marker(ws, "framework.WifiScanner.ServiceHandler", "rom_stealth_ws_handler"))
    loc = fwb / "core/java/android/location/Location.java"
    if not loc.is_file():
        loc = fwb / "location/java/android/location/Location.java"
    if loc.is_file():
        res.append(audit_marker(loc, "framework.Location.isMock", "StealthProfileHook.shouldExposeMockFlagToCaller()"))
        res.append(audit_marker(loc, "framework.Location.getExtras", "sanitizeLocationExtras"))
    sc_cpp = fwb / "core/jni/android_os_SystemClock.cpp"
    if sc_cpp.is_file():
        res.append(audit_marker(sc_cpp, "framework.SystemClock.jni", "(void*) android_os_SystemClock_elapsedRealtimeNanos"))
    sp_jni = fwb / "core/jni/android_os_SystemProperties.cpp"
    if sp_jni.is_file():
        res.append(audit_marker(sp_jni, "framework.SystemProperties.jni.stealth_kernel_conf", "SystemProperties_read_stealth_kernel_conf"))
    alm = fwb / "apex/jobscheduler/framework/java/android/app/AlarmManager.java"
    if not alm.is_file():
        alm = fwb / "core/java/android/app/AlarmManager.java"
    if alm.is_file():
        res.append(audit_marker(alm, "framework.AlarmManager.setImpl", "rom_stealth_alarm_boottime"))
    bt = env.aosp_root / "packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothAdapter.java"
    if not bt.is_file():
        bt = fwb / "core/java/android/bluetooth/BluetoothAdapter.java"
    if bt.is_file():
        res.append(audit_marker(bt, "framework.BluetoothAdapter.getAddress", "rom_stealth_bt_addr"))
        res.append(audit_marker(bt, "framework.BluetoothAdapter.getName", "rom_stealth_bt_name"))
        res.append(audit_marker(bt, "framework.BluetoothAdapter.getBondedDevices", "rom_stealth_bt_bonded"))
    dm = fwb / "core/java/android/hardware/display/DisplayManager.java"
    if dm.is_file():
        res.append(audit_marker(dm, "framework.DisplayManager.hide_virtual", "rom_stealth_hide_virtual_displays"))
        res.append(audit_marker(dm, "framework.DisplayManager.hide_virtual_single", "rom_stealth_hide_virtual_display_single"))
    dmg = fwb / "core/java/android/hardware/display/DisplayManagerGlobal.java"
    if dmg.is_file():
        res.append(audit_marker(dmg, "framework.DisplayManagerGlobal.suppress_virtual_events", "rom_stealth_suppress_virtual_display_event"))
    cm = fwb / "core/java/android/content/ClipboardManager.java"
    if cm.is_file():
        res.append(audit_marker(cm, "framework.ClipboardManager.getPrimaryClip", "rom_stealth_clip_get"))
    am_cls = fwb / "core/java/android/app/ActivityManager.java"
    if am_cls.is_file():
        res.append(audit_marker(am_cls, "framework.ActivityManager.getRunningTasks", "filterRunningTasks"))
        res.append(audit_marker(am_cls, "framework.ActivityManager.getRunningAppProcesses", "filterRunningAppProcesses"))
    imm = fwb / "core/java/android/view/inputmethod/InputMethodManager.java"
    if imm.is_file():
        res.append(audit_marker(imm, "framework.InputMethodManager.getInputMethodList", "filterInputMethodList"))
    usb = fwb / "core/java/android/hardware/usb/UsbManager.java"
    if usb.is_file():
        res.append(audit_marker(usb, "framework.UsbManager.getDeviceList", "rom_stealth_usb_devices"))
    aud = fwb / "media/java/android/media/AudioManager.java"
    if aud.is_file():
        res.append(audit_marker(aud, "framework.AudioManager.getDevices", "filterAudioDevices"))
    nc = fwb / "core/java/android/net/NetworkCapabilities.java"
    if nc.is_file():
        res.append(audit_marker(nc, "framework.NetworkCapabilities.hide_vpn", "StealthProfileHook.shouldHideVpn()"))

    ks_java = fwb / "keystore/java/android/security/KeyStore.java"
    if ks_java.is_file():
        txt = ks_java.read_text(encoding="utf-8", errors="ignore")
        if _RX_JAVA_GMS_ATTEST_BLOCK.search(txt):
            res.append(PatchResult("framework.KeyStore.no_gms_attest_block", str(ks_java), "FAIL", "Hardcoded GMS attestKey() -100 block still present"))
        else:
            res.append(PatchResult("framework.KeyStore.no_gms_attest_block", str(ks_java), "OK", "No hardcoded GMS attestKey() block"))

    ks_aaid = env.aosp_root / "system/security/keystore/keystore_attestation_id.cpp"
    if ks_aaid.is_file():
        txt = ks_aaid.read_text(encoding="utf-8", errors="ignore")
        if _RX_CPP_AAID_GMS_BLOCK.search(txt):
            res.append(PatchResult("keystore.aaid.no_gms_attest_block", str(ks_aaid), "FAIL", "Hardcoded GMS KM_ERROR_UNIMPLEMENTED block still present"))
        else:
            res.append(PatchResult("keystore.aaid.no_gms_attest_block", str(ks_aaid), "OK", "No hardcoded GMS keystore block"))

    ks_svc = env.aosp_root / "system/security/keystore/key_store_service.cpp"
    if ks_svc.is_file():
        txt = ks_svc.read_text(encoding="utf-8", errors="ignore")
        if _RX_CPP_KSS_UNIMPL_WRAPPER.search(txt):
            res.append(PatchResult("keystore.service.no_gms_attest_block", str(ks_svc), "FAIL", "Legacy KM_ERROR_UNIMPLEMENTED wrapper still present"))
        else:
            res.append(PatchResult("keystore.service.no_gms_attest_block", str(ks_svc), "OK", "Clean stock attestation_id error handling"))

    if wm.is_file() and "public DhcpInfo getDhcpInfo()" in wm.read_text(encoding="utf-8", errors="ignore"):
        res.append(audit_marker(wm, "framework.WifiManager.getDhcpInfo", "getSpoofedDhcpInfo"))
    pp = fwb / "core/java/com/android/internal/os/PowerProfile.java"
    if pp.is_file():
        res.append(audit_marker(pp, "framework.PowerProfile.battery_capacity", "getSpoofedBatteryCapacityMah"))
    bm = fwb / "core/java/android/os/BatteryManager.java"
    if bm.is_file():
        res.append(audit_marker(bm, "framework.BatteryManager.charge_counter", "adjustBatteryChargeCounter"))
    am = fwb / "core/java/android/accounts/AccountManager.java"
    if am.is_file():
        am_txt = am.read_text(encoding="utf-8", errors="ignore")
        if "getUserData(" in am_txt:
            res.append(audit_marker(am, "framework.AccountManager.user_data_ns", "namespaceAccountKey"))
    cr = fwb / "core/java/android/content/ContentResolver.java"
    if cr.is_file() and 'Preconditions.checkNotNull(authority, "authority");' in cr.read_text(encoding="utf-8", errors="ignore"):
        res.append(audit_marker(cr, "framework.ContentResolver.cross_app", "shouldBlockCrossAppProvider"))
    return res
