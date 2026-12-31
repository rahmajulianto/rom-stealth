package android.app;

import android.accounts.Account;
import android.content.pm.PackageInfo;
import android.content.pm.Signature;
import android.content.pm.SigningInfo;
import android.os.Build;
import android.os.Process;
import android.text.TextUtils;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.lang.reflect.Field;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** @hide */
public final class StealthProfileHook {
    public static final String BLOCK_PATH = "__STEALTH_BLOCK__";

    private static volatile boolean sLoaded = false;
    private static volatile boolean sEnrolled = false;
    private static volatile boolean sStock = true;
    private static volatile boolean sHideApplist = false;
    private static volatile boolean sStrictApplist = true;
    private static volatile boolean sHideMock = true;
    private static volatile boolean sIsolateGoogleAccounts = true;
    private static volatile boolean sIsolateCustomTabs = false;
    private static volatile boolean sIsolateStorage = true;
    private static volatile boolean sClipGuard = true;
    private static volatile android.content.ClipData sLocalClip = null;
    private static volatile long sUptimeOffSec = 0L;
    private static volatile long sInstallTimeMs = 0L;
    private static volatile long sUpdateTimeMs = 0L;
    private static volatile String sSsaid = null;
    private static volatile String sProfileSeed = null;
    private static volatile String sGaid = null;
    private static volatile String sAppSetId = null;
    private static volatile String sGsfId = null;
    private static volatile String sSerial = null;
    private static volatile String sActivePkg = null;
    private static volatile String sTargetBrandLow = "";
    private static volatile String sSpoofBuildPropPath = null;
    private static volatile String sOemOtaCertsPath = null;
    private static volatile String sImei0 = null;
    private static volatile String sImei1 = null;
    private static volatile String sSimSerial = null;
    private static volatile String sSubscriberId = null;
    private static volatile String sWifiMac = null;
    private static volatile String sWifiBssid = null;
    private static volatile String sWifiSsid = null;
    private static volatile String sBtMac = null;
    private static volatile String sBtName = null;
    private static volatile String sSpoofedModel = null;
    private static volatile String sSpoofedMfg = null;
    private static volatile String sRadioVersion = null;
    private static volatile String sInstallerPkg = null;
    private static volatile byte[] sWidevineId = null;
    private static final Map<String, String> sProps = new HashMap<>();
    private static final java.util.WeakHashMap<android.os.IBinder, Integer> sBinderTypeCache =
            new java.util.WeakHashMap<>();

    private static final int BINDER_TYPE_IGNORE = 0;
    private static final int BINDER_TYPE_ADID = 1;
    private static final int BINDER_TYPE_REFERRER = 2;
    private static final int SAFE_PARCEL_OBJECT_MAGIC = 0x4F45;

    private static void pushNativePropsFromMap() {
        String[] kArr;
        String[] vArr;
        synchronized (sProps) {
            int n = sProps.size();
            if (n == 0) return;
            kArr = new String[n];
            vArr = new String[n];
            int idx = 0;
            for (Map.Entry<String, String> e : sProps.entrySet()) {
                kArr[idx] = e.getKey();
                vArr[idx] = e.getValue();
                idx++;
            }
        }
        try {
            android.os.SystemProperties.setProcessNativeProps(kArr, vArr);
        } catch (Throwable ignored) {}
    }

    private StealthProfileHook() {}

    private static boolean isUserAppProcess() {
        return (Process.myUid() % 100000) >= Process.FIRST_APPLICATION_UID;
    }

    private static boolean isProtectedGoogleSystemPkg(String pkg) {
        return "com.google.android.gms".equals(pkg)
                || "com.android.vending".equals(pkg)
                || "com.google.android.gsf".equals(pkg);
    }

    public static boolean isEnrolled() {
        return sEnrolled;
    }

    public static boolean isSpoofed() {
        return sEnrolled && !sStock;
    }

    public static String getActivePackageName() {
        return sActivePkg;
    }

    public static boolean shouldStrictFilterApps() {
        return sEnrolled && sStrictApplist && isUserAppProcess();
    }

    public static boolean shouldBlockClipboard() {
        return sEnrolled && sClipGuard && isUserAppProcess();
    }

    public static void onSetPrimaryClip(android.content.ClipData clip) {
        if (shouldBlockClipboard()) {
            sLocalClip = clip;
        }
    }

    public static android.content.ClipData getLocalClip() {
        return sLocalClip;
    }

    public static android.content.ClipDescription getLocalClipDescription() {
        android.content.ClipData c = sLocalClip;
        return (c != null) ? c.getDescription() : null;
    }

    public static boolean hasLocalClip() {
        return sLocalClip != null;
    }

    public static java.util.List<android.app.ActivityManager.RunningTaskInfo> filterRunningTasks(
            java.util.List<android.app.ActivityManager.RunningTaskInfo> orig) {
        if (!shouldStrictFilterApps() || orig == null || orig.isEmpty()) {
            return orig;
        }
        java.util.ArrayList<android.app.ActivityManager.RunningTaskInfo> out = new java.util.ArrayList<>();
        for (android.app.ActivityManager.RunningTaskInfo t : orig) {
            if (t == null) continue;
            String basePkg = (t.baseActivity != null) ? t.baseActivity.getPackageName() : null;
            String topPkg = (t.topActivity != null) ? t.topActivity.getPackageName() : null;
            if (sActivePkg != null && (sActivePkg.equals(basePkg) || sActivePkg.equals(topPkg))) {
                out.add(t);
            }
        }
        return out;
    }

    public static java.util.List<android.app.ActivityManager.RunningAppProcessInfo> filterRunningAppProcesses(
            java.util.List<android.app.ActivityManager.RunningAppProcessInfo> orig) {
        if (!shouldStrictFilterApps() || orig == null || orig.isEmpty()) {
            return orig;
        }
        int myUid = Process.myUid();
        java.util.ArrayList<android.app.ActivityManager.RunningAppProcessInfo> out = new java.util.ArrayList<>();
        for (android.app.ActivityManager.RunningAppProcessInfo p : orig) {
            if (p != null && p.uid == myUid) {
                out.add(p);
            }
        }
        return out;
    }

    public static java.util.List<android.view.inputmethod.InputMethodInfo> filterInputMethodList(
            java.util.List<android.view.inputmethod.InputMethodInfo> orig) {
        if (!shouldStrictFilterApps() || orig == null || orig.isEmpty()) {
            return orig;
        }
        java.util.ArrayList<android.view.inputmethod.InputMethodInfo> out = new java.util.ArrayList<>();
        for (android.view.inputmethod.InputMethodInfo imi : orig) {
            if (imi == null) continue;
            String pkg = imi.getPackageName();
            boolean isSys = false;
            try {
                android.content.pm.ServiceInfo si = imi.getServiceInfo();
                if (si != null && si.applicationInfo != null
                        && (si.applicationInfo.flags & android.content.pm.ApplicationInfo.FLAG_SYSTEM) != 0) {
                    isSys = true;
                }
            } catch (Throwable ignored) {}
            if (isSys
                    || "com.google.android.inputmethod.latin".equals(pkg)
                    || "com.android.inputmethod.latin".equals(pkg)
                    || (sActivePkg != null && sActivePkg.equals(pkg))) {
                out.add(imi);
            }
        }
        return out;
    }

    public static android.media.AudioDeviceInfo[] filterAudioDevices(android.media.AudioDeviceInfo[] orig) {
        if (!sEnrolled || !isUserAppProcess() || orig == null || orig.length == 0) {
            return orig;
        }
        boolean hasSubmix = false;
        for (android.media.AudioDeviceInfo d : orig) {
            if (d != null && d.getType() == 25 /* AudioDeviceInfo.TYPE_REMOTE_SUBMIX */) {
                hasSubmix = true;
                break;
            }
        }
        if (!hasSubmix) {
            return orig;
        }
        java.util.ArrayList<android.media.AudioDeviceInfo> out = new java.util.ArrayList<>(orig.length);
        for (android.media.AudioDeviceInfo d : orig) {
            if (d != null && d.getType() != 25 /* AudioDeviceInfo.TYPE_REMOTE_SUBMIX */) {
                out.add(d);
            }
        }
        return out.toArray(new android.media.AudioDeviceInfo[out.size()]);
    }

    public static String getActiveSsaid() {
        return sEnrolled ? sSsaid : null;
    }

    public static String getSpoofedSerial() {
        return (sEnrolled && !TextUtils.isEmpty(sSerial)) ? sSerial : null;
    }

    public static String getSpoofedImei(int slotIndex) {
        if (!sEnrolled) return null;
        return (slotIndex == 1 && sImei1 != null) ? sImei1 : sImei0;
    }

    public static String getSpoofedSimSerial() {
        return sEnrolled ? sSimSerial : null;
    }

    public static String getSpoofedSubscriberId() {
        return sEnrolled ? sSubscriberId : null;
    }

    public static String getSpoofedLine1Number() {
        return (sEnrolled && isUserAppProcess()) ? "" : null;
    }

    public static long getUptimeOffsetMs() {
        return (sEnrolled && sUptimeOffSec > 0L && isUserAppProcess()) ? (sUptimeOffSec * 1000L) : 0L;
    }

    public static long getUptimeOffsetNanos() {
        return (sEnrolled && sUptimeOffSec > 0L && isUserAppProcess()) ? (sUptimeOffSec * 1_000_000_000L) : 0L;
    }

    public static String getSpoofedBtAddress() {
        return (sEnrolled && !TextUtils.isEmpty(sBtMac) && isUserAppProcess()) ? sBtMac : null;
    }

    public static String getSpoofedBtName() {
        return (sEnrolled && !TextUtils.isEmpty(sBtName) && isUserAppProcess()) ? sBtName : null;
    }

    public static boolean shouldIsolateBluetooth() {
        return sEnrolled && isUserAppProcess();
    }

    public static String getSpoofedWifiMac() {
        return (sEnrolled && !TextUtils.isEmpty(sWifiMac)) ? sWifiMac : null;
    }

    public static String getSpoofedWifiBssid() {
        return (sEnrolled && !TextUtils.isEmpty(sWifiBssid)) ? sWifiBssid : null;
    }

    public static android.net.DhcpInfo getSpoofedDhcpInfo(android.net.DhcpInfo orig) {
        if (!sEnrolled || orig == null || orig.ipAddress == 0 || !isUserAppProcess()) {
            return orig;
        }
        String seed = !TextUtils.isEmpty(sSsaid) ? sSsaid : (getActivePackageName() != null ? getActivePackageName() : "stealth");
        int h = seed.hashCode();
        int third = 10 + (Math.abs(h) % 220);
        int host = 20 + (Math.abs(h >>> 8) % 200);
        android.net.DhcpInfo out = new android.net.DhcpInfo();
        // Little-endian IPv4 as expected by Android DhcpInfo
        out.ipAddress = (192) | (168 << 8) | (third << 16) | (host << 24);
        out.gateway = (192) | (168 << 8) | (third << 16) | (1 << 24);
        out.netmask = 0x00FFFFFF;
        out.dns1 = out.gateway;
        out.dns2 = (8) | (8 << 8) | (8 << 16) | (8 << 24);
        out.serverAddress = out.gateway;
        out.leaseDuration = 86400;
        return out;
    }

    public static double getSpoofedBatteryCapacityMah() {
        if (!sEnrolled || !isUserAppProcess()) {
            return -1.0;
        }
        String seed = !TextUtils.isEmpty(sSsaid) ? sSsaid : (getActivePackageName() != null ? getActivePackageName() : "stealth");
        double[] buckets = new double[] { 3800.0, 4000.0, 4200.0, 4500.0, 5000.0 };
        int idx = Math.abs(seed.hashCode()) % buckets.length;
        return buckets[idx];
    }

    public static int adjustBatteryChargeCounter(int origMicroAh) {
        if (!sEnrolled || origMicroAh <= 0 || !isUserAppProcess()) {
            return origMicroAh;
        }
        double cap = getSpoofedBatteryCapacityMah();
        if (cap <= 0.0) {
            return origMicroAh;
        }
        long scaled = Math.round(((double) origMicroAh) * (cap / 4000.0));
        if (scaled <= 0L) return origMicroAh;
        return (int) Math.min(scaled, Integer.MAX_VALUE);
    }

    public static String getSpoofedWifiSsid() {
        return (sEnrolled && !TextUtils.isEmpty(sWifiSsid)) ? sWifiSsid : null;
    }

    public static byte[] getSpoofedWidevineId() {
        return (sEnrolled && sWidevineId != null) ? sWidevineId.clone() : null;
    }

    public static String getActiveGaid() {
        return sEnrolled ? sGaid : null;
    }

    public static String getActiveAppSetId() {
        return sEnrolled ? sAppSetId : null;
    }

    public static String getActiveGsfId() {
        return sEnrolled ? sGsfId : null;
    }

    public static boolean shouldIsolateCustomTabs() {
        return sEnrolled && sIsolateCustomTabs && isUserAppProcess();
    }

    public static String getSpoofedDrmPropertyString(String propertyName, String orig) {
        // Preserve native AMediaDrm parity (do not override securityLevel to L1 when NDK returns L3).
        return orig;
    }

    public static String getSpoofedSensorVendor(String orig) {
        if (!sEnrolled || sStock || orig == null || TextUtils.isEmpty(sSpoofedMfg)) return orig;
        String low = orig.toLowerCase(java.util.Locale.US);
        boolean tgtQcom = "xiaomi".equals(sTargetBrandLow) || "redmi".equals(sTargetBrandLow) || "poco".equals(sTargetBrandLow);
        if (!tgtQcom && (low.equals("qti") || low.contains("qualcomm"))) {
            if ("samsung".equals(sTargetBrandLow)) return "Samsung Electronics";
            return sSpoofedMfg;
        }
        return orig;
    }

    public static String getSpoofedRadioVersion() {
        return (sEnrolled && !sStock && !TextUtils.isEmpty(sRadioVersion)) ? sRadioVersion : null;
    }

    public static String getSpoofedInstallerPackageName(String targetPkg, String orig) {
        if (!sEnrolled || TextUtils.isEmpty(sInstallerPkg) || "system".equals(sInstallerPkg)) {
            return orig;
        }
        if (sActivePkg != null && sActivePkg.equals(targetPkg)) {
            return sInstallerPkg;
        }
        return orig;
    }

    public static Object spoofInstallSourceInfo(String targetPkg, Object orig) {
        String inst = getSpoofedInstallerPackageName(targetPkg, null);
        if (inst == null || orig == null) {
            return orig;
        }
        try {
            Class<?> cls = orig.getClass();
            for (java.lang.reflect.Constructor<?> ctor : cls.getDeclaredConstructors()) {
                Class<?>[] pt = ctor.getParameterTypes();
                if (pt.length == 4 && pt[0] == String.class && pt[2] == String.class && pt[3] == String.class) {
                    ctor.setAccessible(true);
                    return ctor.newInstance(inst, null, inst, inst);
                }
            }
            for (java.lang.reflect.Constructor<?> ctor : cls.getDeclaredConstructors()) {
                Class<?>[] pt = ctor.getParameterTypes();
                if (pt.length == 6 && pt[0] == String.class && pt[2] == String.class && pt[3] == String.class && pt[4] == String.class && pt[5] == int.class) {
                    ctor.setAccessible(true);
                    return ctor.newInstance(inst, null, inst, inst, null, Integer.valueOf(2));
                }
            }
        } catch (Throwable ignored) {}
        return orig;
    }

    private static volatile long sGlobalHideMockTs = 0L;
    private static volatile boolean sGlobalHideMockCache = true;
    private static volatile long sStealthMockActiveTs = 0L;
    private static volatile boolean sStealthMockActiveCache = false;

    private static String getEffectivePackageName() {
        if (!TextUtils.isEmpty(sActivePkg)) {
            return sActivePkg;
        }
        try {
            return ActivityThread.currentPackageName();
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static boolean isGlobalHideMockEnabled() {
        long now = android.os.SystemClock.elapsedRealtime();
        if (sGlobalHideMockTs != 0L && (now - sGlobalHideMockTs) < 5000L) {
            return sGlobalHideMockCache;
        }
        boolean val = true;
        try {
            Application app = ActivityThread.currentApplication();
            if (app != null && app.getContentResolver() != null) {
                val = android.provider.Settings.Secure.getInt(
                        app.getContentResolver(), "rom_stealth_hide_mock_location", 1) != 0;
                sGlobalHideMockCache = val;
                sGlobalHideMockTs = now;
            }
        } catch (Throwable ignored) {}
        return val;
    }

    public static boolean isStealthMockLocationActive() {
        long now = android.os.SystemClock.elapsedRealtime();
        if (sStealthMockActiveTs != 0L && (now - sStealthMockActiveTs) < 1000L) {
            return sStealthMockActiveCache;
        }
        boolean active = false;
        try {
            Application app = ActivityThread.currentApplication();
            if (app != null && app.getContentResolver() != null) {
                active = android.provider.Settings.Global.getInt(
                        app.getContentResolver(), "rom_stealth_loc_active", 0) == 1;
                sStealthMockActiveCache = active;
                sStealthMockActiveTs = now;
            }
        } catch (Throwable ignored) {}
        return active;
    }

    /**
     * Expose real HAS_MOCK_PROVIDER_MASK ONLY to system_server and GMS FLP (non-unstable),
     * so GMS FusedLocationProvider enters mock-override mode while all user apps see false.
     */
    public static boolean shouldExposeMockFlagToCaller() {
        if (!isUserAppProcess()) {
            String pkg = getEffectivePackageName();
            return pkg == null || "android".equals(pkg);
        }
        String pkg = getEffectivePackageName();
        if ("com.google.android.gms".equals(pkg)) {
            String proc = null;
            try {
                proc = ActivityThread.currentProcessName();
            } catch (Throwable ignored) {}
            return !"com.google.android.gms.unstable".equals(proc);
        }
        return false;
    }

    public static boolean shouldStripMockFlagsInApp() {
        if (shouldExposeMockFlagToCaller() || !isUserAppProcess()) {
            return false;
        }
        if (sEnrolled) {
            return sHideMock;
        }
        return isGlobalHideMockEnabled();
    }

    public static boolean shouldIsolateScans() {
        return sEnrolled && isUserAppProcess();
    }

    /**
     * Block real Wi-Fi / Cell tower geolocation scans for enrolled apps ALWAYS, and for ALL apps,
     * GMS NLP, and Qualcomm IZat whenever StealthLocation mock is active (keeps Settings/SystemUI/Phone/SystemServer working).
     */
    public static boolean shouldIsolateLocationScans() {
        return shouldIsolateLocationScans(null);
    }

    public static boolean shouldIsolateLocationScans(String opPkg) {
        if (shouldIsolateScans()) {
            return true;
        }
        if (!isStealthMockLocationActive()) {
            return false;
        }
        String pkg = !TextUtils.isEmpty(opPkg) ? opPkg : getEffectivePackageName();
        String proc = null;
        try {
            proc = ActivityThread.currentProcessName();
        } catch (Throwable ignored) {}
        if (!isUserAppProcess()) {
            // Core system UIDs (< 10000): keep system_server (ScanRequestProxy), Settings Wi-Fi UI,
            // and telephony working normally; ONLY isolate Qualcomm IZat (com.qualcomm.location).
            return "com.qualcomm.location".equals(pkg)
                    || "com.qualcomm.location".equals(proc);
        }
        if ("com.android.systemui".equals(pkg)
                || "com.android.settings".equals(pkg)
                || "com.nusantara.stealthlocation".equals(pkg)) {
            return false;
        }
        return true;
    }

    public static boolean shouldForceDeviceSecure() {
        return sEnrolled;
    }

    public static boolean shouldHideMockLocation() {
        return sEnrolled && sHideMock && isUserAppProcess();
    }

    public static boolean shouldHideVpn() {
        return sEnrolled && isUserAppProcess();
    }

    public static android.os.Bundle sanitizeLocationExtras(android.os.Bundle extras) {
        if (!shouldStripMockFlagsInApp() || extras == null || extras.isEmpty()) {
            return extras;
        }
        if (!extras.containsKey("mockLocation") && !extras.containsKey("isMock")
                && !extras.containsKey("isFromMockProvider") && !extras.containsKey("mock")) {
            return extras;
        }
        android.os.Bundle clean = new android.os.Bundle(extras);
        clean.remove("mockLocation");
        clean.remove("isMock");
        clean.remove("isFromMockProvider");
        clean.remove("mock");
        return clean;
    }

    public static android.database.Cursor maybeSpoofGsfCursor(android.net.Uri uri, android.os.Bundle queryArgs) {
        if (!sEnrolled || uri == null || queryArgs == null) {
            return null;
        }
        String[] selArgs = queryArgs.getStringArray(android.content.ContentResolver.QUERY_ARG_SQL_SELECTION_ARGS);
        return maybeSpoofGsfCursor(uri, selArgs);
    }

    public static android.database.Cursor maybeSpoofGsfCursor(android.net.Uri uri, String[] selectionArgs) {
        if (!sEnrolled || uri == null || selectionArgs == null || selectionArgs.length == 0
                || !isUserAppProcess()) {
            return null;
        }
        if (!"com.google.android.gsf.gservices".equals(uri.getAuthority())) {
            return null;
        }
        for (String arg : selectionArgs) {
            if ("android_id".equals(arg)) {
                String gsfStr = !TextUtils.isEmpty(sGsfId) ? sGsfId : buildDeterministicGsfId(sSsaid);
                android.database.MatrixCursor mc = new android.database.MatrixCursor(new String[] { "key", "value" });
                mc.addRow(new Object[] { "android_id", gsfStr });
                return mc;
            }
        }
        return null;
    }

    private static int spBeginObject(android.os.Parcel p) {
        p.writeInt(0xFFFF0000 | SAFE_PARCEL_OBJECT_MAGIC);
        p.writeInt(0xFFFF);
        return p.dataPosition();
    }

    private static void spEndObject(android.os.Parcel p, int start) {
        int end = p.dataPosition();
        p.setDataPosition(start - 4);
        p.writeInt(end - start);
        p.setDataPosition(end);
    }

    private static void spWriteInt(android.os.Parcel p, int fieldId, int val) {
        p.writeInt((4 << 16) | (fieldId & 0xFFFF));
        p.writeInt(val);
    }

    private static void spWriteString(android.os.Parcel p, int fieldId, String val) {
        if (val == null) return;
        p.writeInt(0xFFFF0000 | (fieldId & 0xFFFF));
        p.writeInt(0xFFFF);
        int start = p.dataPosition();
        p.writeString(val);
        spEndObject(p, start);
    }

    /**
     * Intercepts outgoing GMS/Play BinderProxy transactions for enrolled profiles:
     * - IAdvertisingIdService (getAdvertisingId / isAdTrackingLimited / getAdvertisingIdForApp)
     * - IGetInstallReferrerService (neutral organic Play Store referrer without cross-profile click IDs)
     */
    public static boolean maybeHandleBinderProxyTransact(
            android.os.IBinder proxy, int code, android.os.Parcel data,
            android.os.Parcel reply, int flags) {
        if (!sEnrolled || proxy == null || reply == null
                || (flags & android.os.IBinder.FLAG_ONEWAY) != 0
                || !isUserAppProcess()) {
            return false;
        }
        if (code != 1 && code != 2 && code != 11) {
            return false;
        }
        Integer cached;
        synchronized (sBinderTypeCache) {
            cached = sBinderTypeCache.get(proxy);
        }
        int kind;
        if (cached != null) {
            kind = cached.intValue();
        } else {
            kind = BINDER_TYPE_IGNORE;
            try {
                String desc = proxy.getInterfaceDescriptor();
                if ("com.google.android.gms.ads.identifier.internal.IAdvertisingIdService".equals(desc)) {
                    kind = BINDER_TYPE_ADID;
                } else if ("com.google.android.finsky.externalreferrer.IGetInstallReferrerService".equals(desc)) {
                    kind = BINDER_TYPE_REFERRER;
                }
            } catch (Throwable ignored) {}
            synchronized (sBinderTypeCache) {
                sBinderTypeCache.put(proxy, Integer.valueOf(kind));
            }
        }
        if (kind == BINDER_TYPE_ADID) {
            if ((code == 1 || code == 11) && !TextUtils.isEmpty(sGaid)) {
                reply.setDataSize(0);
                reply.setDataPosition(0);
                reply.writeNoException();
                reply.writeString(sGaid);
                reply.setDataPosition(0);
                return true;
            }
            if (code == 2) {
                reply.setDataSize(0);
                reply.setDataPosition(0);
                reply.writeNoException();
                reply.writeInt(0);
                reply.setDataPosition(0);
                return true;
            }
        } else if (kind == BINDER_TYPE_REFERRER && code == 1) {
            android.os.Bundle cleanRef = new android.os.Bundle();
            cleanRef.putString("install_referrer", "utm_source=google-play&utm_medium=organic");
            cleanRef.putLong("referrer_click_timestamp_seconds", 0L);
            cleanRef.putLong("install_begin_timestamp_seconds", 0L);
            cleanRef.putBoolean("google_play_instant", false);
            reply.setDataSize(0);
            reply.setDataPosition(0);
            reply.writeNoException();
            reply.writeInt(1);
            cleanRef.writeToParcel(reply, android.os.Parcelable.PARCELABLE_WRITE_RETURN_VALUE);
            reply.setDataPosition(0);
            return true;
        }
        return false;
    }

    /**
     * Intercepts incoming GMS callback Binder transactions for enrolled profiles:
     * - IAppSetIdCallback.onAppSetInfo(Status, AppSetInfoParcel) -> per-profile isolated App Set ID.
     */
    public static android.os.Parcel maybeBuildIncomingBinderData(
            android.os.Binder localBinder, int code, android.os.Parcel origData) {
        if (!sEnrolled || localBinder == null || code != 1 || TextUtils.isEmpty(sAppSetId)
                || !isUserAppProcess()) {
            return null;
        }
        String desc = localBinder.getInterfaceDescriptor();
        if (!"com.google.android.gms.appset.internal.IAppSetIdCallback".equals(desc)) {
            return null;
        }
        int scope = 1; // AppSetIdInfo.SCOPE_APP
        android.os.Parcel p = android.os.Parcel.obtain();
        try {
            p.writeInterfaceToken("com.google.android.gms.appset.internal.IAppSetIdCallback");
            // Arg 1: Status.RESULT_SUCCESS (SafeParcelable: versionCode=1 @1000, statusCode=0 @1)
            p.writeInt(1);
            int stStart = spBeginObject(p);
            spWriteInt(p, 1, 0);
            spWriteInt(p, 1000, 1);
            spEndObject(p, stStart);
            // Arg 2: AppSetInfoParcel (SafeParcelable: id @1, scope @2)
            p.writeInt(1);
            int infoStart = spBeginObject(p);
            spWriteString(p, 1, sAppSetId);
            spWriteInt(p, 2, scope);
            spEndObject(p, infoStart);
            p.setDataPosition(0);
            return p;
        } catch (Throwable ignored) {
            p.recycle();
            return null;
        }
    }

    private static String stripSdcardPrefix(String path) {
        final String[] prefixes = new String[] {
            "/sdcard",
            "/mnt/sdcard",
            "/storage/emulated/0",
            "/storage/self/primary",
            "/mnt/user/0/primary",
            "/data/media/0",
        };
        for (String pfx : prefixes) {
            if (path.equals(pfx)) {
                return "";
            }
            if (path.startsWith(pfx + "/")) {
                int i = pfx.length();
                while (i < path.length() && path.charAt(i) == '/') i++;
                return path.substring(i);
            }
        }
        return null;
    }

    private static boolean hasDotDotComponent(String rel) {
        int i = 0;
        int n = rel.length();
        while (i < n) {
            int sl = rel.indexOf('/', i);
            int end = (sl < 0) ? n : sl;
            if (end - i == 2 && rel.charAt(i) == '.' && rel.charAt(i + 1) == '.') {
                return true;
            }
            if (sl < 0) break;
            i = sl + 1;
            while (i < n && rel.charAt(i) == '/') i++;
        }
        return false;
    }

    private static boolean isAllowedIsolatedSdcardRel(String rel) {
        if (rel == null || hasDotDotComponent(rel)) {
            return false;
        }
        if ("Android".equals(rel)) return true;
        if (rel.equals("Android/data") || rel.startsWith("Android/data/")) return true;
        if (rel.equals("Android/obb") || rel.startsWith("Android/obb/")) return true;
        if (rel.equals("Android/media") || rel.startsWith("Android/media/")) return true;
        return false;
    }

    public static String resolveStealthPath(String path) {
        if (!sEnrolled || path == null || path.isEmpty() || !isUserAppProcess()) {
            return null;
        }
        if (path.equals("/system/addon.d") || path.startsWith("/system/addon.d/") ||
                path.startsWith("/data/adb") ||
                path.startsWith("/data/misc/stealth_profiles") ||
                path.equals("/proc/stealth_uid_map") ||
                path.equals("/sbin/su") || path.equals("/system/bin/su") ||
                path.equals("/system/xbin/su") || path.equals("/vendor/bin/su") ||
                path.equals("/odm/bin/su") || path.equals("/su/bin/su")) {
            return BLOCK_PATH;
        }
        String sdRel = stripSdcardPrefix(path);
        if (sdRel != null && !sdRel.isEmpty()) {
            if (sdRel.equals("StealthBackups") || sdRel.startsWith("StealthBackups/") ||
                    sdRel.equals("KuySpoof") || sdRel.startsWith("KuySpoof/")) {
                return BLOCK_PATH;
            }
            if (sIsolateStorage && !isAllowedIsolatedSdcardRel(sdRel)) {
                return BLOCK_PATH;
            }
        }
        if (!sStock && sSpoofBuildPropPath != null) {
            if (path.equals("/system/build.prop") ||
                    path.equals("/vendor/build.prop") ||
                    path.equals("/product/build.prop") ||
                    path.equals("/system_ext/build.prop") ||
                    path.equals("/odm/build.prop") ||
                    path.equals("/default.prop")) {
                return sSpoofBuildPropPath;
            }
        }
        if (sOemOtaCertsPath != null && path.equals("/system/etc/security/otacerts.zip")) {
            return sOemOtaCertsPath;
        }
        if (!sStock && !TextUtils.isEmpty(sTargetBrandLow)) {
            String oemGroup = oemGroupForMarkerPath(path);
            if (oemGroup != null) {
                if (brandMatchesOemGroup(sTargetBrandLow, oemGroup)) {
                    return path.endsWith(".jar") ? "/system/framework/framework.jar" : "/system/lib/libc.so";
                }
                return BLOCK_PATH;
            }
        }
        return null;
    }

    private static String oemGroupForMarkerPath(String path) {
        if ("/system/framework/com.samsung.device.jar".equals(path) ||
                "/system/lib/libsamsungvad.so".equals(path)) {
            return "samsung";
        }
        if ("/system/framework/oppo-framework.jar".equals(path) ||
                "/system/framework/oplus-framework.jar".equals(path) ||
                "/system/lib/liboppographic.so".equals(path) ||
                "/system/lib/lib_oplus_security.so".equals(path)) {
            return "oplus";
        }
        if ("/system/framework/miuisystem.jar".equals(path) ||
                "/system/framework/miui-framework.jar".equals(path) ||
                "/system/lib/miui_security.so".equals(path) ||
                "/system/lib/libmiui_security.so".equals(path)) {
            return "xiaomi";
        }
        if ("/system/framework/vivo-framework.jar".equals(path) ||
                "/system/lib/libvivo_runtime.so".equals(path)) {
            return "vivo";
        }
        if ("/system/framework/com.motorola.frameworks.core.addon.jar".equals(path) ||
                "/system/lib/motorola.hardware.vibrator@1.0.so".equals(path)) {
            return "motorola";
        }
        if ("/system/framework/hwframework.jar".equals(path) ||
                "/system/lib/libmedia_jni.huawei.so".equals(path)) {
            return "huawei";
        }
        return null;
    }

    private static boolean brandMatchesOemGroup(String brandLow, String group) {
        if ("samsung".equals(group)) return "samsung".equals(brandLow);
        if ("oplus".equals(group)) {
            return "oppo".equals(brandLow) || "realme".equals(brandLow) || "oneplus".equals(brandLow);
        }
        if ("xiaomi".equals(group)) {
            return "xiaomi".equals(brandLow) || "redmi".equals(brandLow) || "poco".equals(brandLow);
        }
        if ("vivo".equals(group)) return "vivo".equals(brandLow) || "iqoo".equals(brandLow);
        if ("motorola".equals(group)) return "motorola".equals(brandLow) || "moto".equals(brandLow);
        if ("huawei".equals(group)) return "huawei".equals(brandLow) || "honor".equals(brandLow);
        return false;
    }

    public static String filterSettingForCallingUid(String name, String value) {
        if (!sEnrolled || !isUserAppProcess() || name == null) {
            return value;
        }
        if ("android_id".equals(name) && sSsaid != null && !sSsaid.isEmpty()) {
            return sSsaid;
        }
        if ("boot_count".equals(name) || "Phenotype_boot_count".equals(name)) {
            String seed = !TextUtils.isEmpty(sProfileSeed) ? sProfileSeed : (sSsaid != null ? sSsaid : "0");
            int h = 0x811c9dc5;
            for (int i = 0; i < seed.length(); i++) {
                h ^= (seed.charAt(i) & 0xff);
                h *= 0x01000193;
            }
            int bc = 2 + ((h & 0x7fffffff) % 18);
            return Integer.toString(bc);
        }
        if (!TextUtils.isEmpty(sBtName) &&
                ("device_name".equals(name) || "bluetooth_name".equals(name))) {
            return sBtName;
        }
        if (!TextUtils.isEmpty(sBtMac) && "bluetooth_address".equals(name)) {
            return sBtMac;
        }
        if ("adb_enabled".equals(name) || "adb_wifi_enabled".equals(name) ||
            "development_settings_enabled".equals(name) || "mock_location".equals(name) ||
            "stay_on_while_plugged_in".equals(name) || "wait_for_debugger".equals(name) ||
            "usb_mass_storage_enabled".equals(name) || "install_non_market_apps".equals(name) ||
            "accessibility_enabled".equals(name)) {
            return "0";
        }
        if ("device_provisioned".equals(name)) {
            return "1";
        }
        if ("mock_location_app".equals(name) || "enabled_accessibility_services".equals(name)) {
            return "";
        }
        if ("default_input_method".equals(name) && sStrictApplist) {
            if (value != null && !value.startsWith("com.google.android.inputmethod.")
                    && !value.startsWith("com.android.inputmethod.")) {
                return "com.google.android.inputmethod.latin/com.android.inputmethod.latin.LatinIME";
            }
        }
        if ("volume_music_remote_submix".equals(name) ||
            name.startsWith("volume_music_remote_submix_")) {
            return null;
        }
        return value;
    }

    public static String filterSystemProperty(String key, String orig) {
        if (!sEnrolled || !isUserAppProcess() || key == null) {
            return orig;
        }
        String ov;
        synchronized (sProps) {
            ov = sProps.get(key);
        }
        if (ov != null) {
            return ov;
        }
        if (key.startsWith("ro.nad.") || key.startsWith("ro.lineage.") ||
                key.startsWith("persist.sys.du.") || "init.svc.sys_cfg_sync".equals(key)) {
            return "";
        }
        if (!sStock && isHiddenCrossOemProp(key, sTargetBrandLow)) {
            return "";
        }
        if ("sys.usb.ffs.ready".equals(key)) {
            return "0";
        }
        if ("ro.debuggable".equals(key) || "service.adb.root".equals(key) ||
            "ro.allow.mock.location".equals(key) || "ro.kernel.qemu".equals(key) ||
            "sys.oem_unlock_allowed".equals(key) || "ro.oem_unlock_supported".equals(key)) {
            return "0";
        }
        if ("ro.crypto.state".equals(key)) {
            return "encrypted";
        }
        if ("ro.secure".equals(key) || "ro.build.selinux".equals(key) ||
            "ro.boot.flash.locked".equals(key)) {
            return "1";
        }
        if ("ro.boot.selinux".equals(key)) {
            return "enforcing";
        }
        if ("ro.boot.verifiedbootstate".equals(key)) {
            return "green";
        }
        if ("ro.boot.vbmeta.device_state".equals(key)) {
            return "locked";
        }
        if ("init.svc.adbd".equals(key)) {
            return "stopped";
        }
        if ("persist.sys.usb.config".equals(key) || "sys.usb.config".equals(key) ||
            "sys.usb.state".equals(key)) {
            return "mtp";
        }
        if ("ro.build.tags".equals(key)) {
            return "release-keys";
        }
        if ("ro.build.type".equals(key)) {
            return "user";
        }
        return orig;
    }

    public static int filterSystemPropertyInt(String key, int def, int orig) {
        if (!sEnrolled || !isUserAppProcess() || key == null) {
            return orig;
        }
        String v = filterSystemProperty(key, null);
        if (v == null) return orig;
        if (v.isEmpty()) return def;
        try {
            return Integer.decode(v);
        } catch (Throwable ignored) {
            return def;
        }
    }

    public static long filterSystemPropertyLong(String key, long def, long orig) {
        if (!sEnrolled || !isUserAppProcess() || key == null) {
            return orig;
        }
        String v = filterSystemProperty(key, null);
        if (v == null) return orig;
        if (v.isEmpty()) return def;
        try {
            return Long.decode(v);
        } catch (Throwable ignored) {
            return def;
        }
    }

    public static boolean filterSystemPropertyBoolean(String key, boolean def, boolean orig) {
        if (!sEnrolled || !isUserAppProcess() || key == null) {
            return orig;
        }
        String v = filterSystemProperty(key, null);
        if (v == null) return orig;
        if (v.isEmpty()) return def;
        if ("1".equals(v) || "y".equalsIgnoreCase(v) || "yes".equalsIgnoreCase(v)
                || "true".equalsIgnoreCase(v) || "on".equalsIgnoreCase(v)) {
            return true;
        }
        if ("0".equals(v) || "n".equalsIgnoreCase(v) || "no".equalsIgnoreCase(v)
                || "false".equalsIgnoreCase(v) || "off".equalsIgnoreCase(v)) {
            return false;
        }
        return def;
    }

    private static boolean isGoogleAccountType(String type) {
        return "com.google".equals(type)
                || "com.google.work".equals(type)
                || type.startsWith("com.google.android.gms");
    }

    private static boolean isOwnAccountType(String activePkg, String accType) {
        if (TextUtils.isEmpty(activePkg) || TextUtils.isEmpty(accType)) {
            return false;
        }
        if (accType.equals(activePkg) || accType.startsWith(activePkg + ".")) {
            return true;
        }
        int dot1 = activePkg.indexOf('.');
        if (dot1 > 0) {
            int dot2 = activePkg.indexOf('.', dot1 + 1);
            String pfx2 = (dot2 > 0) ? activePkg.substring(0, dot2) : activePkg;
            if (!"com.android".equals(pfx2) && !"com.google".equals(pfx2)
                    && (accType.equals(pfx2) || accType.startsWith(pfx2 + "."))) {
                return true;
            }
        }
        return false;
    }

    public static String namespaceAccountKey(Account account, String key) {
        if (!sEnrolled || account == null || key == null || !isUserAppProcess()) {
            return key;
        }
        if (isGoogleAccountType(account.type)) {
            return key;
        }
        String tag = !TextUtils.isEmpty(sSsaid) ? sSsaid : (sActivePkg != null ? sActivePkg : "default");
        String prefix = "rs_" + tag + "_";
        return key.startsWith(prefix) ? key : (prefix + key);
    }

    public static boolean shouldBlockCrossAppProvider(String authority) {
        if (!sEnrolled || TextUtils.isEmpty(authority) || (!sHideApplist && !sStrictApplist) || !isUserAppProcess()) {
            return false;
        }
        String pkg = sActivePkg;
        if (!TextUtils.isEmpty(pkg) && (authority.equals(pkg) || authority.startsWith(pkg + "."))) {
            return false;
        }
        String low = authority.toLowerCase(java.util.Locale.US);
        // Cross-app sibling ID / token / activity-time sharing providers (Shopee, Tokopedia/ByteDance, Lemon8)
        if (low.contains("secsharedataprovider") ||
            low.contains("accountinfoprovider") ||
            low.contains("onetaplogintokenprovider") ||
            low.contains("ttreferrerforlemon8") ||
            low.contains("preinstallattribution") ||
            low.contains("com.bytedance.ies.common.push.account") ||
            low.contains("com.zhiliaoapp") ||
            low.contains("com.ss.android.ugc") ||
            low.contains("com.shopee.app.commonbiz.multiapps") ||
            (low.contains("shopee") && (pkg == null || !low.startsWith(pkg.toLowerCase(java.util.Locale.US))))) {
            return true;
        }
        return false;
    }

    public static Account[] filterAccounts(Account[] orig) {
        if (!sEnrolled || orig == null || orig.length == 0 || !isUserAppProcess()) {
            return orig;
        }
        List<Account> out = new ArrayList<>(orig.length);
        for (Account a : orig) {
            if (a == null || a.type == null) {
                continue;
            }
            if (isGoogleAccountType(a.type)) {
                if (sIsolateGoogleAccounts) {
                    continue;
                }
                out.add(a);
                continue;
            }
            if (sHideApplist && (a.type.contains("zhiliaoapp") || a.type.contains("bytedance")
                    || a.type.contains("ss.android.ugc") || a.type.contains("shopee")
                    || "type".equals(a.type))) {
                if (!isOwnAccountType(sActivePkg, a.type)) {
                    continue;
                }
            }
            if (false) {
                continue;
            }
            if (sStrictApplist && !isOwnAccountType(sActivePkg, a.type)) {
                continue;
            }
            out.add(a);
        }
        return out.toArray(new Account[0]);
    }

    private static volatile String sCachedSignerOem = null;
    private static volatile Signature sCachedPlatformSig = null;

    private static byte[] derLen(int len) {
        if (len < 128) return new byte[] { (byte) len };
        if (len < 256) return new byte[] { (byte) 0x81, (byte) len };
        return new byte[] { (byte) 0x82, (byte) ((len >> 8) & 0xFF), (byte) (len & 0xFF) };
    }

    private static byte[] derTlv(int tag, byte[] content) {
        byte[] lb = derLen(content.length);
        byte[] out = new byte[1 + lb.length + content.length];
        out[0] = (byte) tag;
        System.arraycopy(lb, 0, out, 1, lb.length);
        System.arraycopy(content, 0, out, 1 + lb.length, content.length);
        return out;
    }

    private static byte[] derConcat(byte[]... parts) {
        int total = 0;
        for (byte[] p : parts) total += p.length;
        byte[] out = new byte[total];
        int pos = 0;
        for (byte[] p : parts) {
            System.arraycopy(p, 0, out, pos, p.length);
            pos += p.length;
        }
        return out;
    }

    private static byte[] derRdn(byte[] oidBytes, String val) {
        byte[] vb = val.getBytes(StandardCharsets.UTF_8);
        byte[] attr = derTlv(0x30, derConcat(derTlv(0x06, oidBytes), derTlv(0x0C, vb)));
        return derTlv(0x31, attr);
    }

    private static byte[] derUtcTime(String yyMMddHHmmssZ) {
        return derTlv(0x17, yyMMddHHmmssZ.getBytes(StandardCharsets.US_ASCII));
    }

    private static boolean isHiddenCrossOemProp(String key, String targetBrandLow) {
        if (key == null) return false;
        boolean tgtXiaomi = "xiaomi".equals(targetBrandLow) || "redmi".equals(targetBrandLow) || "poco".equals(targetBrandLow);
        boolean tgtSamsung = "samsung".equals(targetBrandLow);
        boolean tgtOplus = "oppo".equals(targetBrandLow) || "realme".equals(targetBrandLow) || "oneplus".equals(targetBrandLow);
        boolean tgtVivo = "vivo".equals(targetBrandLow) || "iqoo".equals(targetBrandLow);
        boolean tgtHuawei = "huawei".equals(targetBrandLow) || "honor".equals(targetBrandLow);

        if (!tgtXiaomi && (key.startsWith("ro.ril.miui.") || key.startsWith("ro.miui.") ||
                key.startsWith("ro.mi.os.") || key.startsWith("persist.sys.miui.") ||
                key.startsWith("ro.vendor.miui."))) {
            return true;
        }
        if (!tgtSamsung && (key.startsWith("ro.csc.") || key.startsWith("ro.samsung.") ||
                key.startsWith("ro.build.version.oneui") ||
                key.startsWith("ro.boot.knox") || key.startsWith("ro.security.vaultkeeper"))) {
            return true;
        }
        if (!tgtOplus && (key.startsWith("ro.oplus.") || key.startsWith("ro.oppo.") ||
                key.startsWith("ro.vendor.oplus.") || key.startsWith("ro.build.version.oplusrom") ||
                key.startsWith("ro.build.version.opporom") || key.startsWith("ro.realme."))) {
            return true;
        }
        if (!tgtVivo && (key.startsWith("ro.vivo.") || key.startsWith("persist.vivo."))) {
            return true;
        }
        if (!tgtHuawei && (key.startsWith("ro.huawei.") || key.startsWith("ro.hw.") ||
                key.startsWith("ro.build.version.emui") || key.startsWith("ro.build.version.magic") ||
                key.startsWith("ro.config.hw_"))) {
            return true;
        }
        if (key.startsWith("ro.gn.") || key.startsWith("ro.smartisan.") ||
                key.startsWith("ro.lenovo.") || key.startsWith("ro.letv.") ||
                key.startsWith("ro.yunos.") || key.startsWith("ro.aliyun.") ||
                key.startsWith("ro.sys.aliyun.")) {
            return true;
        }
        return false;
    }

    private static Signature buildOemPlatformSignature(String manufacturer) {
        String m = (manufacturer == null) ? "" : manufacturer.trim();
        String ml = m.toLowerCase(java.util.Locale.US);
        String c = "US", st = "California", l = "Mountain View", o = "Google LLC", ou = "Android", cn = "Android";
        if (ml.isEmpty()) {
            // Keep neutral Android/Google release DN when manufacturer is unavailable
        } else if (ml.contains("xiaomi") || ml.contains("redmi") || ml.contains("poco")) {
            c = "CN"; st = "Beijing"; l = "Beijing"; o = "Xiaomi Inc."; ou = "MIUI"; cn = "MIUI";
        } else if (ml.contains("oppo")) {
            c = "CN"; st = "Guangdong"; l = "Shenzhen"; o = "OPPO"; ou = "ColorOS"; cn = "OPPO";
        } else if (ml.contains("realme")) {
            c = "CN"; st = "Guangdong"; l = "Shenzhen"; o = "realme"; ou = "realme"; cn = "realme";
        } else if (ml.contains("oneplus")) {
            c = "CN"; st = "Guangdong"; l = "Shenzhen"; o = "OnePlus"; ou = "OnePlus"; cn = "OnePlus";
        } else if (ml.contains("samsung")) {
            c = "KR"; st = "Gyeonggi-do"; l = "Suwon"; o = "Samsung Electronics Co., Ltd."; ou = "Samsung Mobile"; cn = "Samsung";
        } else if (ml.contains("vivo") || ml.contains("iqoo")) {
            c = "CN"; st = "Guangdong"; l = "Dongguan"; o = "vivo Mobile Communication Co., Ltd."; ou = "vivo"; cn = "vivo";
        } else if (ml.contains("huawei") || ml.contains("honor")) {
            c = "CN"; st = "Guangdong"; l = "Shenzhen"; o = "Huawei Technologies Co., Ltd."; ou = "Android"; cn = "Huawei";
        } else if (ml.contains("sony")) {
            c = "JP"; st = "Tokyo"; l = "Tokyo"; o = "Sony Mobile Communications Inc."; ou = "Android"; cn = "Sony";
        } else if (ml.contains("motorola")) {
            c = "US"; st = "Illinois"; l = "Chicago"; o = "Motorola Mobility LLC"; ou = "Android"; cn = "Motorola";
        } else if (ml.contains("asus")) {
            c = "TW"; st = "Taipei"; l = "Taipei"; o = "ASUSTeK Computer Inc."; ou = "Android"; cn = "ASUS";
        } else if (ml.contains("google")) {
            c = "US"; st = "California"; l = "Mountain View"; o = "Google LLC"; ou = "Android"; cn = "Android";
        } else {
            c = "US"; st = "California"; l = "San Jose"; o = m; ou = m; cn = m;
        }
        try {
            java.security.KeyPairGenerator kpg = java.security.KeyPairGenerator.getInstance("EC");
            kpg.initialize(new java.security.spec.ECGenParameterSpec("secp256r1"));
            java.security.KeyPair kp = kpg.generateKeyPair();
            byte[] spki = kp.getPublic().getEncoded();

            // SHA256withECDSA OID: 1.2.840.10045.4.3.2
            byte[] sigAlg = derTlv(0x30, derTlv(0x06, new byte[] {
                0x2A, (byte) 0x86, 0x48, (byte) 0xCE, 0x3D, 0x04, 0x03, 0x02
            }));
            byte[] version = derTlv(0xA0, derTlv(0x02, new byte[] { 0x02 })); // v3
            int h = (o + "|" + cn).hashCode() & 0x7FFFFFFF;
            byte[] serial = derTlv(0x02, new byte[] {
                0x01, (byte) ((h >> 24) & 0x7F), (byte) ((h >> 16) & 0xFF),
                (byte) ((h >> 8) & 0xFF), (byte) (h & 0xFF)
            });
            byte[] name = derTlv(0x30, derConcat(
                derRdn(new byte[] { 0x55, 0x04, 0x06 }, c),   // C
                derRdn(new byte[] { 0x55, 0x04, 0x08 }, st),  // ST
                derRdn(new byte[] { 0x55, 0x04, 0x07 }, l),   // L
                derRdn(new byte[] { 0x55, 0x04, 0x0A }, o),   // O
                derRdn(new byte[] { 0x55, 0x04, 0x0B }, ou),  // OU
                derRdn(new byte[] { 0x55, 0x04, 0x03 }, cn)   // CN
            ));
            byte[] validity = derTlv(0x30, derConcat(
                derUtcTime("180101000000Z"),
                derUtcTime("451231235959Z")
            ));
            byte[] tbs = derTlv(0x30, derConcat(version, serial, sigAlg, name, validity, name, spki));

            java.security.Signature signer = java.security.Signature.getInstance("SHA256withECDSA");
            signer.initSign(kp.getPrivate());
            signer.update(tbs);
            byte[] rawSig = signer.sign();
            byte[] sigBits = new byte[1 + rawSig.length];
            sigBits[0] = 0x00;
            System.arraycopy(rawSig, 0, sigBits, 1, rawSig.length);

            byte[] certDer = derTlv(0x30, derConcat(tbs, sigAlg, derTlv(0x03, sigBits)));
            return new Signature(certDer);
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static Signature getCoherentPlatformSignature() {
        String oem = !TextUtils.isEmpty(Build.MANUFACTURER) ? Build.MANUFACTURER : Build.BRAND;
        if (TextUtils.isEmpty(oem)) oem = "Google";
        Signature cached = sCachedPlatformSig;
        if (cached != null && oem.equals(sCachedSignerOem)) {
            return cached;
        }
        Signature built = buildOemPlatformSignature(oem);
        if (built != null) {
            sCachedSignerOem = oem;
            sCachedPlatformSig = built;
        }
        return built;
    }

    private static void writeOemOtaCertsZip(String confPath) {
        try {
            int sl = confPath.lastIndexOf('/');
            if (sl <= 0) return;
            Signature sig = getCoherentPlatformSignature();
            if (sig == null) return;
            byte[] der = sig.toByteArray();
            if (der == null || der.length == 0) return;
            String b64 = android.util.Base64.encodeToString(der, android.util.Base64.DEFAULT);
            String pem = "-----BEGIN CERTIFICATE-----\n" + b64 + "-----END CERTIFICATE-----\n";
            String outPath = confPath.substring(0, sl + 1) + ".stealth_otacerts.zip";
            try (java.util.zip.ZipOutputStream zos = new java.util.zip.ZipOutputStream(new FileOutputStream(outPath))) {
                java.util.zip.ZipEntry ze = new java.util.zip.ZipEntry("releasekey.x509.pem");
                zos.putNextEntry(ze);
                zos.write(pem.getBytes(StandardCharsets.US_ASCII));
                zos.closeEntry();
            }
            sOemOtaCertsPath = outPath;
        } catch (Throwable ignored) {}
    }

    private static boolean isAospTestKeysSignature(PackageInfo pi) {
        try {
            Signature first = null;
            if (pi.signatures != null && pi.signatures.length > 0) {
                first = pi.signatures[0];
            } else if (pi.signingInfo != null) {
                java.lang.reflect.Method m = pi.signingInfo.getClass().getMethod("getApkContentsSigners");
                Object arrObj = m.invoke(pi.signingInfo);
                if (arrObj instanceof Signature[]) {
                    Signature[] arr = (Signature[]) arrObj;
                    if (arr.length > 0) first = arr[0];
                }
            }
            if (first == null) return false;
            byte[] der = first.toByteArray();
            if (der == null || der.length == 0) return false;
            java.security.cert.CertificateFactory cf =
                    java.security.cert.CertificateFactory.getInstance("X.509");
            java.security.cert.X509Certificate cert =
                    (java.security.cert.X509Certificate) cf.generateCertificate(
                            new java.io.ByteArrayInputStream(der));
            String dn = cert.getSubjectX500Principal().getName().toLowerCase(java.util.Locale.US);
            return dn.contains("android@android.com")
                    || dn.contains("android debug")
                    || dn.contains("test-keys");
        } catch (Throwable ignored) {
            return false;
        }
    }

    public static void filterPackageInfo(String pkg, PackageInfo pi) {
        if (pi == null || pkg == null || !isUserAppProcess() || isProtectedGoogleSystemPkg(sActivePkg)) {
            return;
        }
        // Only override the "android" platform package signer when spoofing a non-stock OEM profile
        // OR when the host ROM is signed with AOSP test-keys. Release-key host ROMs and GMS/Play Store
        // keep the authentic platform certificate untouched (safe for AlwaysStrong / TrickyStore / PIF).
        if ("android".equals(pkg) && (pi.signatures != null || pi.signingInfo != null)
                && ((sEnrolled && !sStock) || isAospTestKeysSignature(pi))) {
            Signature oemSig = getCoherentPlatformSignature();
            if (oemSig != null) {
                if (pi.signatures != null && pi.signatures.length > 0) {
                    pi.signatures = new Signature[] { oemSig };
                }
                if (pi.signingInfo != null) {
                    try {
                        Signature[] sigArr = new Signature[] { oemSig };
                        Class<?> sdCls;
                        try {
                            // Android 13+ (API 33+)
                            sdCls = Class.forName("android.content.pm.SigningDetails");
                        } catch (ClassNotFoundException e) {
                            // Android 10-12 (API 29-32)
                            sdCls = Class.forName("android.content.pm.PackageParser$SigningDetails");
                        }
                        java.lang.reflect.Constructor<?> sdCtor = sdCls.getConstructor(Signature[].class, int.class);
                        Object sdObj = sdCtor.newInstance((Object) sigArr, Integer.valueOf(2));
                        java.lang.reflect.Constructor<SigningInfo> siCtor =
                                SigningInfo.class.getConstructor(sdCls);
                        pi.signingInfo = siCtor.newInstance(sdObj);
                    } catch (Throwable ignored) {}
                }
            }
        }
        if (!sEnrolled) {
            return;
        }
        if (pkg.equals(sActivePkg)) {
            if (sInstallTimeMs > 0L) {
                pi.firstInstallTime = sInstallTimeMs;
                pi.lastUpdateTime = (sUpdateTimeMs >= sInstallTimeMs) ? sUpdateTimeMs : sInstallTimeMs;
            } else if (pi.firstInstallTime > 0L) {
                long deltaMs = computeDeterministicInstallDeltaMs(sProfileSeed, pkg);
                pi.firstInstallTime = Math.max(1577836800000L, pi.firstInstallTime - deltaMs);
                if (pi.lastUpdateTime < pi.firstInstallTime) {
                    pi.lastUpdateTime = pi.firstInstallTime;
                }
            }
        } else if (pi.firstInstallTime > 0L && (pi.applicationInfo == null
                || (pi.applicationInfo.flags & android.content.pm.ApplicationInfo.FLAG_SYSTEM) == 0)) {
            long deltaMs = computeDeterministicInstallDeltaMs(sProfileSeed, pkg);
            pi.firstInstallTime = Math.max(1577836800000L, pi.firstInstallTime - deltaMs);
            if (pi.lastUpdateTime > 0L) {
                pi.lastUpdateTime = Math.max(pi.firstInstallTime, pi.lastUpdateTime - (deltaMs / 2L));
            }
        }
        if (shouldHideMockLocation() && !pkg.equals(sActivePkg) && pi.requestedPermissions != null) {
            int mockIdx = -1;
            for (int i = 0; i < pi.requestedPermissions.length; i++) {
                if ("android.permission.ACCESS_MOCK_LOCATION".equals(pi.requestedPermissions[i])) {
                    mockIdx = i;
                    break;
                }
            }
            if (mockIdx >= 0) {
                int oldLen = pi.requestedPermissions.length;
                String[] newPerms = new String[oldLen - 1];
                int[] newFlags = (pi.requestedPermissionsFlags != null
                        && pi.requestedPermissionsFlags.length == oldLen)
                        ? new int[oldLen - 1] : null;
                int dst = 0;
                for (int i = 0; i < oldLen; i++) {
                    if (i == mockIdx) continue;
                    newPerms[dst] = pi.requestedPermissions[i];
                    if (newFlags != null) newFlags[dst] = pi.requestedPermissionsFlags[i];
                    dst++;
                }
                pi.requestedPermissions = newPerms;
                if (newFlags != null) pi.requestedPermissionsFlags = newFlags;
            }
        }
        if (sHideApplist && !pkg.equals(sActivePkg) &&
            (pkg.contains("stealthprofiles") || pkg.contains("magisk") ||
             pkg.contains("resukisu") || pkg.contains("bakasu") || pkg.contains("finasu") || "me.yuki.fina".equals(pkg) || "me.yuki.fina.pr".equals(pkg) ||
             pkg.contains("lsposed") || pkg.contains("xposed") ||
             android.os.RomStealth.isDefaultHiddenMockPackage(pkg))) {
            pi.packageName = "com.android.hidden";
        }
    }

    private static void setBuildField(Class<?> cls, String name, Object val) {
        if (val == null) return;
        try {
            Field f = cls.getDeclaredField(name);
            f.setAccessible(true);
            f.set(null, val);
        } catch (Throwable ignored) {}
    }

    private static void putProp(String k, String v) {
        if (!TextUtils.isEmpty(k) && !TextUtils.isEmpty(v)) {
            sProps.put(k, v);
        }
    }

    private static long parsePositiveLong(String s) {
        if (TextUtils.isEmpty(s)) return 0L;
        try {
            long v = Long.parseLong(s.trim());
            return v > 0L ? v : 0L;
        } catch (Throwable ignored) {
            return 0L;
        }
    }

    private static long computeDeterministicInstallDeltaMs(String seed, String pkg) {
        int h = 0x811c9dc5;
        String src = (seed != null ? seed : "0") + "|" + (pkg != null ? pkg : "");
        for (int i = 0; i < src.length(); i++) {
            h ^= (src.charAt(i) & 0xff);
            h *= 0x01000193;
        }
        long uh = h & 0xffffffffL;
        // Shift 1..90 days in ms so profiles never share identical install timestamps
        return (1L + (uh % 90L)) * 86400000L + ((uh >>> 8) % 86400000L);
    }

    private static long computeDeterministicBuildUtc(String fp, String rel) {
        int h = 0x811c9dc5;
        if (fp != null) {
            for (int i = 0; i < fp.length(); i++) {
                h ^= (fp.charAt(i) & 0xff);
                h *= 0x01000193;
            }
        }
        long uh = h & 0xffffffffL;
        int major = 10;
        if (!TextUtils.isEmpty(rel)) {
            int dot = rel.indexOf('.');
            String majStr = (dot > 0) ? rel.substring(0, dot) : rel;
            try {
                major = Integer.parseInt(majStr);
            } catch (Throwable ignored) {}
        }
        long base;
        if (major >= 14) base = 1704067200L;
        else if (major == 13) base = 1672531200L;
        else if (major == 12) base = 1640995200L;
        else if (major == 11) base = 1609459200L;
        else if (major == 10) base = 1577836800L;
        else if (major == 9) base = 1546300800L;
        else if (major == 8) base = 1514764800L;
        else base = 1483228800L;
        return base + (uh % 15552000L);
    }

    private static String computeBrandHost(String brandLow) {
        if ("samsung".equals(brandLow)) return "SWDG4612";
        if ("google".equals(brandLow)) return "abfarm-us-west1-c-0042";
        if ("xiaomi".equals(brandLow) || "redmi".equals(brandLow) || "poco".equals(brandLow)) {
            return "c3-miui-ota-bd12.bj";
        }
        if ("oppo".equals(brandLow) || "realme".equals(brandLow) || "oneplus".equals(brandLow)) {
            return "dg02-pool03-kvm48";
        }
        if ("vivo".equals(brandLow) || "iqoo".equals(brandLow)) return "compiler-bj-04";
        if ("huawei".equals(brandLow) || "honor".equals(brandLow)) return "cn-central-hcd-2a-18";
        return "android-build-01";
    }

    private static String computeTacForBrand(String brandLow) {
        if ("samsung".equals(brandLow)) return "35412811";
        if ("google".equals(brandLow)) return "35847631";
        if ("oppo".equals(brandLow) || "realme".equals(brandLow) || "oneplus".equals(brandLow)) {
            return "86521905";
        }
        if ("vivo".equals(brandLow) || "iqoo".equals(brandLow)) return "86481205";
        if ("huawei".equals(brandLow) || "honor".equals(brandLow)) return "86319404";
        return "86741204";
    }

    private static String buildLuhnImei(String tac8, String seed, int salt) {
        int h = 0x811c9dc5 ^ (salt * 0x9e3779b9);
        if (seed != null) {
            for (int i = 0; i < seed.length(); i++) {
                h ^= (seed.charAt(i) & 0xff);
                h *= 0x01000193;
            }
        }
        long uh = h & 0xffffffffL;
        int snr = (int) (uh % 1000000L);
        String body14 = tac8 + String.format(java.util.Locale.US, "%06d", snr);
        int sum = 0;
        for (int i = 0; i < 14; i++) {
            int d = body14.charAt(i) - '0';
            if ((i & 1) == 1) {
                d *= 2;
                if (d > 9) d -= 9;
            }
            sum += d;
        }
        int check = (10 - (sum % 10)) % 10;
        return body14 + check;
    }

    private static String buildNumericId(String prefix, int totalLen, String seed, int salt) {
        StringBuilder sb = new StringBuilder(totalLen);
        sb.append(prefix);
        int h = 0x811c9dc5 ^ (salt * 0x85ebca6b);
        if (seed != null) {
            for (int i = 0; i < seed.length(); i++) {
                h ^= (seed.charAt(i) & 0xff);
                h *= 0x01000193;
            }
        }
        while (sb.length() < totalLen) {
            h ^= (h >>> 13);
            h *= 0x5bd1e995;
            sb.append(Math.abs(h % 10));
        }
        return sb.substring(0, totalLen);
    }

    private static String buildLocalMac(String seed, int salt) {
        int h1 = 0x811c9dc5 ^ (salt * 0x9e3779b9);
        int h2 = 0x27d4eb2d ^ (salt * 0x85ebca6b);
        if (seed != null) {
            for (int i = 0; i < seed.length(); i++) {
                int ch = seed.charAt(i) & 0xff;
                h1 = (h1 ^ ch) * 0x01000193;
                h2 = (h2 ^ (ch + i)) * 0x5bd1e995;
            }
        }
        int b0 = ((h1 & 0xFC) | 0x02) & 0xFE; // locally-administered unicast MAC
        int b1 = (h1 >>> 8) & 0xFF;
        int b2 = (h1 >>> 16) & 0xFF;
        int b3 = (h2) & 0xFF;
        int b4 = (h2 >>> 8) & 0xFF;
        int b5 = (h2 >>> 16) & 0xFF;
        return String.format(java.util.Locale.US, "%02x:%02x:%02x:%02x:%02x:%02x", b0, b1, b2, b3, b4, b5);
    }

    private static String buildWifiSsid(String seed) {
        String[] prefixes = new String[] { "IndiHome_", "Biznet_", "MyRepublic_", "HomeWiFi_", "TP-Link_" };
        int h = 0x811c9dc5;
        if (seed != null) {
            for (int i = 0; i < seed.length(); i++) {
                h = (h ^ (seed.charAt(i) & 0xff)) * 0x01000193;
            }
        }
        int idx = Math.abs(h) % prefixes.length;
        int num = 1000 + (Math.abs(h >>> 8) % 9000);
        return "\"" + prefixes[idx] + num + "\"";
    }

    private static byte[] parseHexBytes(String hex, int expectedLen) {
        if (hex == null || hex.length() != expectedLen * 2) return null;
        byte[] out = new byte[expectedLen];
        for (int i = 0; i < expectedLen; i++) {
            int hi = Character.digit(hex.charAt(i * 2), 16);
            int lo = Character.digit(hex.charAt(i * 2 + 1), 16);
            if (hi < 0 || lo < 0) return null;
            out[i] = (byte) ((hi << 4) | lo);
        }
        return out;
    }

    private static String buildMacFromBootId(String bootHex) {
        if (bootHex == null || bootHex.length() < 12) return null;
        byte[] b = parseHexBytes(bootHex.substring(0, 12), 6);
        if (b == null) return null;
        int b0 = ((b[0] & 0xFC) | 0x02) & 0xFE;
        return String.format(java.util.Locale.US, "%02x:%02x:%02x:%02x:%02x:%02x",
                b0, b[1] & 0xFF, b[2] & 0xFF, b[3] & 0xFF, b[4] & 0xFF, b[5] & 0xFF);
    }

    private static String buildDeterministicUuidV4(String seed, String domain) {
        try {
            java.security.MessageDigest md = java.security.MessageDigest.getInstance("SHA-256");
            byte[] h = md.digest((domain + "|" + (seed != null ? seed : "0")).getBytes(StandardCharsets.UTF_8));
            h[6] = (byte) ((h[6] & 0x0F) | 0x40); // UUID v4
            h[8] = (byte) ((h[8] & 0x3F) | 0x80); // RFC 4122 variant
            return String.format(java.util.Locale.US,
                    "%02x%02x%02x%02x-%02x%02x-%02x%02x-%02x%02x-%02x%02x%02x%02x%02x%02x",
                    h[0] & 0xFF, h[1] & 0xFF, h[2] & 0xFF, h[3] & 0xFF,
                    h[4] & 0xFF, h[5] & 0xFF, h[6] & 0xFF, h[7] & 0xFF,
                    h[8] & 0xFF, h[9] & 0xFF, h[10] & 0xFF, h[11] & 0xFF,
                    h[12] & 0xFF, h[13] & 0xFF, h[14] & 0xFF, h[15] & 0xFF);
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static String buildDeterministicGsfId(String seed) {
        String s = !TextUtils.isEmpty(seed) ? seed : "0";
        long h1 = 0xcbf29ce484222325L;
        for (int i = 0; i < s.length(); i++) {
            h1 ^= (s.charAt(i) & 0xffL);
            h1 *= 0x100000001b3L;
        }
        long gsfVal = (h1 & 0x3fffffffffffffffL) | 0x3000000000000000L;
        return Long.toString(gsfVal);
    }

    private static byte[] buildWidevineId(String seed) {
        try {
            java.security.MessageDigest md = java.security.MessageDigest.getInstance("SHA-256");
            return md.digest(("rom_stealth_wv|" + (seed != null ? seed : "0")).getBytes(StandardCharsets.UTF_8));
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static String computeBaseband(String bLow, String platform) {
        if ("gs101".equals(platform) || "google".equals(bLow)) {
            return "g5123b-102855-230614-B-10339972";
        }
        if ("mt6877".equals(platform)) {
            return "MOLY.NR15.R3.MP.V118.P12,MOLY.NR15.R3.MP.V118.P12";
        }
        if ("kirin990".equals(platform) || "huawei".equals(bLow) || "honor".equals(bLow)) {
            return "21C20B369S000C000,21C20B369S000C000";
        }
        if ("sm6150".equals(platform)) {
            return "MPSS.AT.4.3.c2-00084-SM6150_GEN_PACK-1,MPSS.AT.4.3.c2-00084-SM6150_GEN_PACK-1";
        }
        if ("taro".equals(platform) || "samsung".equals(bLow)) {
            return "S901EXXU4CWG5,S901EXXU4CWG5";
        }
        return "MPSS.HI.4.3.1-01245-LAHAINA_GEN_PACK-1,MPSS.HI.4.3.1-01245-LAHAINA_GEN_PACK-1";
    }

    private static String computeSecurityPatchForRelease(String rel) {
        int major = 10;
        if (!TextUtils.isEmpty(rel)) {
            int dot = rel.indexOf('.');
            String majStr = (dot > 0) ? rel.substring(0, dot) : rel;
            try {
                major = Integer.parseInt(majStr);
            } catch (Throwable ignored) {}
        }
        if (major >= 14) return "2024-03-05";
        if (major == 13) return "2023-04-05";
        if (major == 12) return "2022-04-05";
        if (major == 11) return "2021-04-05";
        if (major == 10) return "2020-05-05";
        if (major == 9) return "2019-05-05";
        return "2020-05-05";
    }

    private static void writeFallbackSpoofBuildProp(String confPath) {
        try {
            int sl = confPath.lastIndexOf('/');
            if (sl <= 0) return;
            String outPath = confPath.substring(0, sl + 1) + ".stealth_sprop";
            File existing = new File(outPath);
            if (existing.exists() && existing.length() > 0) {
                sSpoofBuildPropPath = outPath;
                return;
            }
            StringBuilder sb = new StringBuilder(4096);
            synchronized (sProps) {
                for (Map.Entry<String, String> e : sProps.entrySet()) {
                    sb.append(e.getKey()).append('=').append(e.getValue()).append('\n');
                }
            }
            try (FileOutputStream fos = new FileOutputStream(outPath)) {
                fos.write(sb.toString().getBytes(StandardCharsets.UTF_8));
            }
            sSpoofBuildPropPath = outPath;
        } catch (Throwable ignored) {}
    }

    public static void applyForPackage(String packageName) {
        if (sLoaded || TextUtils.isEmpty(packageName) || !isUserAppProcess()) {
            return;
        }
        sLoaded = true;
        sActivePkg = packageName;
        if (isProtectedGoogleSystemPkg(packageName)) {
            return;
        }
        String confPath = "/data/data/" + packageName + "/.stealth_profile.conf";
        File cf = new File(confPath);
        Map<String, String> map = new HashMap<>();
        boolean fromKernelPrctl = false;
        if (!cf.exists() || !cf.canRead()) {
            // Isolated AppZygote / isolatedProcess services (UID 90000-99999) cannot read /data/data/<pkg>/
            // directly. Pull the owner profile config via kernel prctl(0x53544C54U) so isolated SDKs
            // receive the exact same spoofed identity as the main process without relaxing SELinux.
            if (Process.isIsolated()) {
                String kconf = null;
                try {
                    kconf = android.os.SystemProperties.readStealthKernelConf();
                } catch (Throwable ignored) {}
                if (!TextUtils.isEmpty(kconf)) {
                    for (String line : kconf.split("\n")) {
                        int eq = line.indexOf('=');
                        if (eq > 0) {
                            map.put(line.substring(0, eq).trim(), line.substring(eq + 1).trim());
                        }
                    }
                    fromKernelPrctl = !map.isEmpty();
                }
                if (!fromKernelPrctl) {
                    sEnrolled = true;
                    sStock = true;
                    sHideApplist = true;
                    sStrictApplist = true;
                    sHideMock = true;
                    sClipGuard = true;
                    sIsolateStorage = true;
                    return;
                }
            } else {
                return;
            }
        }
        if (!fromKernelPrctl) {
            try (BufferedReader br = new BufferedReader(new FileReader(cf))) {
                String line;
                while ((line = br.readLine()) != null) {
                    int eq = line.indexOf('=');
                    if (eq > 0) {
                        map.put(line.substring(0, eq).trim(), line.substring(eq + 1).trim());
                    }
                }
            } catch (Throwable ignored) {
                return;
            }
        }

        sEnrolled = true;
        String preset = map.get("PRESET");
        sStock = "stock".equals(preset);
        sHideApplist = "1".equals(map.get("HIDE_APPS")) || "1".equals(map.get("HIDE_APPLIST"));
        sStrictApplist = !"0".equals(map.get("STRICT_APPLIST"));
        sHideMock = !"0".equals(map.get("HIDE_MOCK"));
        sClipGuard = !"0".equals(map.get("CLIP_GUARD"));
        sIsolateGoogleAccounts = !"0".equals(map.get("ISOLATE_GOOGLE"));
        sIsolateCustomTabs = "1".equals(map.get("ISOLATE_CUSTOM_TABS"));
        sIsolateStorage = !"0".equals(map.get("STORAGE_ISOLATION"));
        sUptimeOffSec = parsePositiveLong(map.get("UPTIME_OFF"));
        sInstallTimeMs = parsePositiveLong(map.get("INSTALL_TIME"));
        sUpdateTimeMs = parsePositiveLong(map.get("UPDATE_TIME"));
        if (!TextUtils.isEmpty(map.get("SSAID"))) {
            sSsaid = map.get("SSAID");
        }
        String instPkg = map.get("INSTALLER_PKG");
        if (!TextUtils.isEmpty(instPkg) && !"system".equals(instPkg)) {
            sInstallerPkg = instPkg;
        }

        // Always isolate per-profile software, hardware & Google identifiers in BOTH stock and spoofed modes
        String serialCfg = map.get("SERIAL");
        String bootHexCfg = map.get("BOOT_ID");
        String idSeed = !TextUtils.isEmpty(sSsaid) ? sSsaid : (serialCfg != null ? serialCfg : packageName);
        sProfileSeed = idSeed;
        if (!TextUtils.isEmpty(serialCfg)) {
            sSerial = serialCfg;
        }
        String stockBrandLow = !TextUtils.isEmpty(Build.BRAND)
                ? Build.BRAND.toLowerCase(java.util.Locale.US) : "";
        String stockTac = computeTacForBrand(stockBrandLow);
        sImei0 = buildLuhnImei(stockTac, idSeed, 1);
        sImei1 = buildLuhnImei(stockTac, idSeed, 2);
        sSimSerial = buildNumericId("896210", 19, idSeed, 3);
        sSubscriberId = buildNumericId("51010", 15, idSeed, 4);
        String gaidCfg = map.get("GAID");
        sGaid = !TextUtils.isEmpty(gaidCfg) ? gaidCfg : buildDeterministicUuidV4(idSeed, "rom_stealth_gaid");
        String appSetCfg = map.get("APP_SET_ID");
        sAppSetId = !TextUtils.isEmpty(appSetCfg) ? appSetCfg : buildDeterministicUuidV4(idSeed, "rom_stealth_appset");
        String gsfCfg = map.get("GSF_ID");
        sGsfId = !TextUtils.isEmpty(gsfCfg) ? gsfCfg : buildDeterministicGsfId(idSeed);
        byte[] drmFromCfg = parseHexBytes(map.get("MEDIA_DRM_ID"), 32);
        sWidevineId = (drmFromCfg != null) ? drmFromCfg : buildWidevineId(idSeed);
        String macFromBoot = buildMacFromBootId(bootHexCfg);
        sWifiMac = (macFromBoot != null) ? macFromBoot : buildLocalMac(idSeed, 5);
        sWifiBssid = buildLocalMac(idSeed, 6);
        sWifiSsid = buildWifiSsid(idSeed);
        String btSeed = !TextUtils.isEmpty(bootHexCfg) ? bootHexCfg : idSeed;
        sBtMac = buildLocalMac(btSeed, 7).toUpperCase(java.util.Locale.US);
        String cfgModel = map.get("MODEL");
        sBtName = (!sStock && !TextUtils.isEmpty(cfgModel))
                ? cfgModel
                : (!TextUtils.isEmpty(Build.MODEL) ? Build.MODEL : "Android");

        final boolean deepNative = !"0".equals(map.get("DEEP_NATIVE"));
        String socSerialCfg = map.get("SOC_SERIAL");
        String cpuidHex = null;
        if (!TextUtils.isEmpty(socSerialCfg)) {
            cpuidHex = socSerialCfg.startsWith("0x") || socSerialCfg.startsWith("0X")
                    ? socSerialCfg.toLowerCase(java.util.Locale.US)
                    : ("0x" + socSerialCfg.toLowerCase(java.util.Locale.US));
        }

        if (sStock) {
            synchronized (sProps) {
                if (!TextUtils.isEmpty(serialCfg)) {
                    putProp("ro.serialno", serialCfg);
                    putProp("ro.boot.serialno", serialCfg);
                }
                if (!TextUtils.isEmpty(cpuidHex)) {
                    putProp("ro.boot.cpuid", cpuidHex);
                }
                if (!TextUtils.isEmpty(sImei0)) {
                    putProp("ro.ril.miui.imei0", sImei0);
                }
                if (!TextUtils.isEmpty(sImei1)) {
                    putProp("ro.ril.miui.imei1", sImei1);
                }
                putProp("ro.boot.bootreason", "cold");
                if (!TextUtils.isEmpty(Build.VERSION.INCREMENTAL)) {
                    putProp("ro.system.build.version.incremental", Build.VERSION.INCREMENTAL);
                    putProp("ro.vendor.build.version.incremental", Build.VERSION.INCREMENTAL);
                    putProp("ro.odm.build.version.incremental", Build.VERSION.INCREMENTAL);
                    putProp("ro.bootimage.build.version.incremental", Build.VERSION.INCREMENTAL);
                }
                if (!TextUtils.isEmpty(Build.ID)) {
                    putProp("ro.system.build.id", Build.ID);
                    putProp("ro.odm.build.id", Build.ID);
                    putProp("ro.bootimage.build.id", Build.ID);
                }
            }
            if (deepNative) {
                pushNativePropsFromMap();
            }
            if (!fromKernelPrctl) {
                writeOemOtaCertsZip(confPath);
            }
            return;
        }

        String brand = map.get("BRAND");
        String mfg = map.get("MANUFACTURER");
        String model = map.get("MODEL");
        String device = map.get("DEVICE");
        String prod = map.get("PRODUCT");
        String board = map.get("BOARD");
        String platform = map.get("PLATFORM");
        String hardware = map.get("HARDWARE");
        String fp = map.get("FINGERPRINT");
        String serial = serialCfg;

        String bLow = (brand != null) ? brand.toLowerCase(java.util.Locale.US) : "";
        sTargetBrandLow = bLow;
        String tac = computeTacForBrand(bLow);
        sImei0 = buildLuhnImei(tac, idSeed, 1);
        sImei1 = buildLuhnImei(tac, idSeed, 2);
        sSimSerial = buildNumericId("896210", 19, idSeed, 3);
        sSubscriberId = buildNumericId("51010", 15, idSeed, 4);
        sSpoofedModel = !TextUtils.isEmpty(model) ? model : null;
        sSpoofedMfg = !TextUtils.isEmpty(mfg) ? mfg : brand;
        String coherentBaseband = computeBaseband(bLow, platform);
        sRadioVersion = coherentBaseband;

        synchronized (sProps) {
            if (!TextUtils.isEmpty(brand)) {
                setBuildField(Build.class, "BRAND", brand);
                putProp("ro.product.brand", brand);
                putProp("ro.product.system.brand", brand);
                putProp("ro.product.vendor.brand", brand);
                putProp("ro.product.odm.brand", brand);
                putProp("ro.product.product.brand", brand);
                putProp("ro.product.system_ext.brand", brand);
                String bUser = "android-build";
                if ("samsung".equals(bLow)) {
                    bUser = "dpi";
                    putProp("ro.boot.warranty_bit", "0");
                    putProp("ro.warranty_bit", "0");
                    putProp("ro.vendor.boot.warranty_bit", "0");
                    putProp("ro.vendor.warranty_bit", "0");
                } else if ("xiaomi".equals(bLow) || "redmi".equals(bLow) || "poco".equals(bLow)) {
                    bUser = "builder";
                } else if ("realme".equals(bLow)) {
                    bUser = "root";
                    putProp("ro.boot.realme.lockstate", "1");
                    putProp("ro.boot.realmebootstate", "green");
                } else if ("oppo".equals(bLow) || "oneplus".equals(bLow)) {
                    bUser = "root";
                    putProp("ro.is_ever_orange", "0");
                }
                setBuildField(Build.class, "USER", bUser);
                putProp("ro.build.user", bUser);
                String bHost = computeBrandHost(bLow);
                setBuildField(Build.class, "HOST", bHost);
                putProp("ro.build.host", bHost);
                putProp("ro.system.build.host", bHost);
                putProp("ro.vendor.build.host", bHost);
                putProp("ro.product.build.host", bHost);
                putProp("ro.odm.build.host", bHost);
                putProp("ro.system_ext.build.host", bHost);
                putProp("ro.bootimage.build.host", bHost);
                putProp("ro.com.google.clientidbase", "android-" + bLow);
            }
            if (!TextUtils.isEmpty(mfg)) {
                setBuildField(Build.class, "MANUFACTURER", mfg);
                putProp("ro.product.manufacturer", mfg);
                putProp("ro.product.system.manufacturer", mfg);
                putProp("ro.product.vendor.manufacturer", mfg);
                putProp("ro.product.odm.manufacturer", mfg);
                putProp("ro.product.product.manufacturer", mfg);
                putProp("ro.product.system_ext.manufacturer", mfg);
            }
            if (!TextUtils.isEmpty(model)) {
                setBuildField(Build.class, "MODEL", model);
                putProp("ro.product.model", model);
                putProp("ro.product.system.model", model);
                putProp("ro.product.vendor.model", model);
                putProp("ro.product.odm.model", model);
                putProp("ro.product.product.model", model);
                putProp("ro.product.system_ext.model", model);
                putProp("ro.product.marketname", model);
            }
            if (!TextUtils.isEmpty(device)) {
                setBuildField(Build.class, "DEVICE", device);
                putProp("ro.product.device", device);
                putProp("ro.product.system.device", device);
                putProp("ro.product.vendor.device", device);
                putProp("ro.product.odm.device", device);
                putProp("ro.product.product.device", device);
                putProp("ro.product.system_ext.device", device);
                putProp("ro.build.product", device);
                String bl = device + "-BL-202401";
                setBuildField(Build.class, "BOOTLOADER", bl);
                putProp("ro.bootloader", bl);
                putProp("ro.boot.bootloader", bl);
            }
            if (!TextUtils.isEmpty(prod)) {
                setBuildField(Build.class, "PRODUCT", prod);
                putProp("ro.product.name", prod);
                putProp("ro.product.system.name", prod);
                putProp("ro.product.vendor.name", prod);
                putProp("ro.product.odm.name", prod);
                putProp("ro.product.product.name", prod);
                putProp("ro.product.system_ext.name", prod);
            }
            if (!TextUtils.isEmpty(board)) {
                setBuildField(Build.class, "BOARD", board);
                putProp("ro.product.board", board);
            }
            if (!TextUtils.isEmpty(platform)) {
                putProp("ro.board.platform", platform);
            }
            if (!TextUtils.isEmpty(coherentBaseband)) {
                putProp("gsm.version.baseband", coherentBaseband);
            }
            if (!TextUtils.isEmpty(hardware)) {
                setBuildField(Build.class, "HARDWARE", hardware);
                putProp("ro.hardware", hardware);
                putProp("ro.boot.hardware", hardware);
            }
            if (!TextUtils.isEmpty(serial)) {
                sSerial = serial;
                setBuildField(Build.class, "SERIAL", serial);
                putProp("ro.serialno", serial);
                putProp("ro.boot.serialno", serial);
            }
            if (!TextUtils.isEmpty(fp)) {
                setBuildField(Build.class, "FINGERPRINT", fp);
                putProp("ro.build.fingerprint", fp);
                putProp("ro.system.build.fingerprint", fp);
                putProp("ro.vendor.build.fingerprint", fp);
                putProp("ro.odm.build.fingerprint", fp);
                putProp("ro.product.build.fingerprint", fp);
                putProp("ro.system_ext.build.fingerprint", fp);
                putProp("ro.bootimage.build.fingerprint", fp);
                int c1 = fp.indexOf(':');
                int c2 = fp.lastIndexOf(':');
                String fpProd = prod;
                int s0 = fp.indexOf('/');
                if (s0 > 0 && c1 > s0) {
                    int s0b = fp.indexOf('/', s0 + 1);
                    if (s0b > s0 && s0b < c1) {
                        fpProd = fp.substring(s0 + 1, s0b);
                    }
                }
                String rel = null, bid = null, inc = null;
                if (c1 > 0 && c2 > c1) {
                    String mid = fp.substring(c1 + 1, c2);
                    String[] parts = mid.split("/");
                    if (parts.length >= 3) {
                        rel = parts[0];
                        bid = parts[1];
                        inc = parts[2];
                        setBuildField(Build.VERSION.class, "RELEASE", rel);
                        setBuildField(Build.class, "ID", bid);
                        setBuildField(Build.class, "DISPLAY", bid);
                        setBuildField(Build.VERSION.class, "INCREMENTAL", inc);
                        putProp("ro.build.version.release", rel);
                        putProp("ro.system.build.version.release", rel);
                        putProp("ro.vendor.build.version.release", rel);
                        putProp("ro.odm.build.version.release", rel);
                        putProp("ro.product.build.version.release", rel);
                        putProp("ro.build.id", bid);
                        putProp("ro.build.display.id", bid);
                        putProp("ro.system.build.id", bid);
                        putProp("ro.vendor.build.id", bid);
                        putProp("ro.odm.build.id", bid);
                        putProp("ro.product.build.id", bid);
                        putProp("ro.bootimage.build.id", bid);
                        putProp("ro.build.version.incremental", inc);
                        putProp("ro.system.build.version.incremental", inc);
                        putProp("ro.vendor.build.version.incremental", inc);
                        putProp("ro.odm.build.version.incremental", inc);
                        putProp("ro.product.build.version.incremental", inc);
                        putProp("ro.bootimage.build.version.incremental", inc);
                    }
                    String tail = fp.substring(c2 + 1);
                    String btype = "user";
                    String btags = "release-keys";
                    int sl = tail.indexOf('/');
                    if (sl > 0) {
                        btype = tail.substring(0, sl);
                        btags = tail.substring(sl + 1);
                    }
                    setBuildField(Build.class, "TYPE", btype);
                    setBuildField(Build.class, "TAGS", btags);
                    putProp("ro.build.type", btype);
                    putProp("ro.system.build.type", btype);
                    putProp("ro.vendor.build.type", btype);
                    putProp("ro.build.tags", btags);
                    putProp("ro.system.build.tags", btags);
                    putProp("ro.vendor.build.tags", btags);
                    if (!TextUtils.isEmpty(fpProd)) {
                        String flavor = fpProd + "-" + btype;
                        putProp("ro.build.flavor", flavor);
                        if (rel != null && bid != null && inc != null) {
                            putProp("ro.build.description", flavor + " " + rel + " " + bid + " " + inc + " " + btags);
                        }
                    }
                }
                long buildUtc = computeDeterministicBuildUtc(fp, rel);
                String utcStr = Long.toString(buildUtc);
                java.text.SimpleDateFormat sdf = new java.text.SimpleDateFormat(
                        "EEE MMM dd HH:mm:ss 'UTC' yyyy", java.util.Locale.US);
                sdf.setTimeZone(java.util.TimeZone.getTimeZone("UTC"));
                String dateStr = sdf.format(new java.util.Date(buildUtc * 1000L));
                setBuildField(Build.class, "TIME", Long.valueOf(buildUtc * 1000L));
                putProp("ro.build.date", dateStr);
                putProp("ro.system.build.date", dateStr);
                putProp("ro.vendor.build.date", dateStr);
                putProp("ro.product.build.date", dateStr);
                putProp("ro.odm.build.date", dateStr);
                putProp("ro.system_ext.build.date", dateStr);
                putProp("ro.bootimage.build.date", dateStr);
                putProp("ro.build.date.utc", utcStr);
                putProp("ro.system.build.date.utc", utcStr);
                putProp("ro.vendor.build.date.utc", utcStr);
                putProp("ro.product.build.date.utc", utcStr);
                putProp("ro.odm.build.date.utc", utcStr);
                putProp("ro.system_ext.build.date.utc", utcStr);
                putProp("ro.bootimage.build.date.utc", utcStr);
                String secPatch = map.get("SECURITY_PATCH");
                if (TextUtils.isEmpty(secPatch)) {
                    secPatch = computeSecurityPatchForRelease(rel);
                }
                if (!TextUtils.isEmpty(secPatch)) {
                    setBuildField(Build.VERSION.class, "SECURITY_PATCH", secPatch);
                    putProp("ro.build.version.security_patch", secPatch);
                    putProp("ro.vendor.build.security_patch", secPatch);
                }
            }
            if (!TextUtils.isEmpty(cpuidHex)) {
                putProp("ro.boot.cpuid", cpuidHex);
            }
            if ("xiaomi".equals(bLow) || "redmi".equals(bLow) || "poco".equals(bLow)) {
                if (!TextUtils.isEmpty(sImei0)) putProp("ro.ril.miui.imei0", sImei0);
                if (!TextUtils.isEmpty(sImei1)) putProp("ro.ril.miui.imei1", sImei1);
            }
            putProp("ro.boot.bootreason", "cold");
            putProp("ro.crypto.state", "encrypted");
            putProp("ro.oem_unlock_supported", "0");
            putProp("sys.oem_unlock_allowed", "0");
            putProp("ro.boot.verifiedbootstate", "green");
            putProp("ro.boot.veritymode", "enforcing");
            putProp("ro.boot.flash.locked", "1");
            putProp("ro.boot.vbmeta.device_state", "locked");
            putProp("vendor.boot.vbmeta.device_state", "locked");
            setBuildField(Build.class, "TYPE", "user");
            setBuildField(Build.class, "TAGS", "release-keys");
        }
        if (deepNative) {
            pushNativePropsFromMap();
        }
        if (!fromKernelPrctl) {
            writeFallbackSpoofBuildProp(confPath);
            writeOemOtaCertsZip(confPath);
        }
    }
}
