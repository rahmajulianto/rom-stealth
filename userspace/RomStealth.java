package android.os;

import android.text.TextUtils;

import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.Set;

/**
 * Shared ROM Stealth configuration keys and package-list matching helpers.
 * @hide
 */
public final class RomStealth {
    public static final String KEY_PREFIX = "rom_stealth_";

    /** Apps that see Developer Options, ADB, USB debugging, and mock-location as disabled. */
    public static final String KEY_HIDE_DEV_APPS = "rom_stealth_hide_dev_apps";

    /** Global toggle (1=on, 0=off; default 1) stripping mock-location flags/properties system-wide (including GMS FusedLocation). */
    public static final String KEY_HIDE_MOCK_LOCATION = "rom_stealth_hide_mock_location";

    /** Per-app list that always receives sanitized non-mock locations and hidden mock apps/AppOps. */
    public static final String KEY_HIDE_MOCK_APPS = "rom_stealth_hide_mock_apps";

    public static final String MOCK_LOCATION_PERMISSION = "android.permission.ACCESS_MOCK_LOCATION";

    /** Apps whose PackageManager, Accessibility, and filesystem queries hide listed packages. */
    public static final String KEY_HIDE_APP_LIST_APPS = "rom_stealth_hide_applist_apps";

    /** Apps isolated from seeing any other third-party user-installed packages (keeps system & GMS). */
    public static final String KEY_STRICT_APPLIST_APPS = "rom_stealth_strict_applist_apps";

    /** Extra package names hidden from apps listed in KEY_HIDE_APP_LIST_APPS. */
    public static final String KEY_HIDDEN_PACKAGES = "rom_stealth_hidden_packages";

    /** Apps that see zero installed/enabled Accessibility services. */
    public static final String KEY_HIDE_A11Y_APPS = "rom_stealth_hide_a11y_apps";

    /** Apps restricted from reading/writing shared public /sdcard storage outside Android/{data,obb,media}. */
    public static final String KEY_ISO_STORAGE_APPS = "rom_stealth_iso_storage_apps";

    /** Auto-enable ADB on boot and auto-approve PC RSA keys while keeping ro.adb.secure=1. */
    public static final String KEY_AUTO_ADB = "rom_stealth_auto_adb";

    /** Global switch (1=on default, 0=off): automatically protect all non-system user apps across Hide Dev/ADB, Hide Mock, Hide App List, and Hide Accessibility. */
    public static final String KEY_AUTO_PROTECT_USER_APPS = "rom_stealth_auto_protect";

    /** Optional CSV list of third-party packages excluded from KEY_AUTO_PROTECT_USER_APPS. */
    public static final String KEY_AUTO_PROTECT_EXCLUDED = "rom_stealth_auto_protect_excluded";

    /** Optional daemon switch (1=on, 0=off default): automatically create isolated identity profiles for newly installed user apps. */
    public static final String KEY_AUTO_PROFILE = "rom_stealth_auto_profile";

    /** Auto-profile template: "stock" (clean IDs, keep model) or "random" (random device profile from DB). */
    public static final String KEY_AUTO_PROFILE_MODE = "rom_stealth_auto_profile_mode";

    /** Active performance profile in Settings.Global ("balance" or "garap"). */
    public static final String KEY_PERF_MODE = "rom_stealth_perf_mode";
    /** Persistent init trigger property (hidden from uid >= 10000 by kernel trie). */
    public static final String PROP_PERF_MODE = "persist.sys.rom_stealth.perf_mode";
    public static final String PERF_MODE_BALANCE = "balance";
    public static final String PERF_MODE_GARAP = "garap";

    /** Global uptime spoof mode in Settings.Global ("off", "random", or "custom"). */
    public static final String KEY_UPTIME_MODE = "rom_stealth_uptime_mode";
    /** Global uptime offset in seconds in Settings.Global (0 = real uptime). */
    public static final String KEY_UPTIME_OFFSET_SEC = "rom_stealth_uptime_offset_sec";
    /** Persistent property mirror synced to /proc/stealth_uid_map global_uptime:<sec>. */
    public static final String PROP_UPTIME_OFFSET = "persist.sys.rom_stealth.uptime_off";
    public static final String UPTIME_MODE_OFF = "off";
    public static final String UPTIME_MODE_RANDOM = "random";
    public static final String UPTIME_MODE_CUSTOM = "custom";

    public static final String BAKASU_MANAGER_PKG = "com.resukisu.resukisu";

    private static final Set<String> DEFAULT_HIDDEN_PACKAGES = Collections.unmodifiableSet(
            new HashSet<>(Arrays.asList(
                    // Root managers & stealth controller
                    BAKASU_MANAGER_PKG,
                    "org.bakasu.bakasu",
                    "me.yuki.fina",
                    "me.yuki.fina.pr",
                    "com.android.stealthprofiles",
                    "me.weishu.kernelsu",
                    "com.rifsxd.ksunext",
                    "com.shirkneko.sukisu",
                    "com.sukisu.ultra",
                    "com.topjohnwu.magisk",
                    "io.github.vvb2060.magisk",
                    "me.bmax.apatch",
                    "io.github.a13e300.ksuwebui",
                    "eu.chainfire.supersu",
                    "com.linux.permissionmanager",
                    // Custom ROM signature packages (hidden only from Hide App List target apps)
                    "org.omnirom.omnistyle",
                    "org.lineageos.settings.doze",
                    "org.lineageos.snap",
                    "com.android.stealthprofiles",
                    "com.nusantara.stealthlocation",
                    "com.android.theme.nadclear.system",
                    "com.android.theme.nadclear.systemui",
                    // Hook frameworks & app hiders
                    "org.lsposed.manager",
                    "io.github.lsposed.manager",
                    "org.lsposed.lspatch",
                    "de.robv.android.xposed.installer",
                    "com.tsng.hidemyapplist",
                    "org.frknkrc44.hma_oss",
                    "com.tsng.pzyhrx.hma",
                    "com.google.android.hmal",
                    // Modding, terminal & privileged tools
                    "bin.mt.plus",
                    "bin.mt.termex",
                    "ru.maximoff.apktool",
                    "com.chelpus.lackypatch",
                    "com.android.vending.billing.InAppBillingService.LUCK",
                    "com.xayah.databackup.foss",
                    "moe.shizuku.privileged.api",
                    "com.omarea.vtools",
                    "com.termux",
                    "github.tornaco.android.thanos",
                    "me.gm.cleaner",
                    "com.rrr333nnn333.breksu",
                    "com.resukisu.resukisu.dev",
                    "com.sukisu.nova",
                    "com.applisto.appcloner",
                    "com.vmos.pro",
                    "io.va.exposed",
                    "me.weishu.exp",
                    "com.termux.api"
            ))
    );

    private static final Set<String> DEFAULT_HIDDEN_MOCK_PACKAGES = Collections.unmodifiableSet(
            new HashSet<>(Arrays.asList(
                    "com.lexa.fakegps",
                    "com.incorporateapps.fakegps.fre",
                    "com.incorporateapps.fakegps_route",
                    "com.fakegps.mock",
                    "com.blogspot.newapphorizons.fakegps",
                    "com.gsmartstudio.fakegps",
                    "org.hola.gpslocation",
                    "com.evezzon.fakegps",
                    "com.rosteam.gpsemulator",
                    "com.just4funtools.fakegpslocationprofessional",
                    "com.lkr.fakelocation",
                    "com.lerist.fakelocation",
                    "com.txy.anywhere",
                    "com.theappninjas.fakegpsjoystick",
                    "com.theappninjas.gpsjoystick"
            ))
    );

    private static volatile Set<Integer> sStrictAppListUids = Collections.emptySet();

    private RomStealth() {}

    public static void setStrictAppListUids(Set<Integer> uids) {
        sStrictAppListUids = (uids == null || uids.isEmpty())
                ? Collections.emptySet()
                : Collections.unmodifiableSet(new HashSet<>(uids));
    }

    public static boolean isStrictAppListUid(int uid) {
        return sStrictAppListUids.contains(Integer.valueOf(uid));
    }

    public static Set<String> getDefaultHiddenPackages() {
        return DEFAULT_HIDDEN_PACKAGES;
    }

    public static Set<String> getDefaultHiddenMockPackages() {
        return DEFAULT_HIDDEN_MOCK_PACKAGES;
    }

    public static boolean isDefaultHiddenMockPackage(String pkg) {
        return pkg != null && DEFAULT_HIDDEN_MOCK_PACKAGES.contains(pkg);
    }

    public static boolean isStandardLocationProvider(String provider) {
        return "gps".equals(provider) || "network".equals(provider)
                || "passive".equals(provider) || "fused".equals(provider);
    }

    public static Set<String> parseSet(String csv) {
        Set<String> out = new HashSet<>();
        if (csv == null || csv.isEmpty()) {
            return out;
        }
        String[] parts = csv.split(",");
        for (String part : parts) {
            String trimmed = part.trim();
            if (!trimmed.isEmpty()) {
                out.add(trimmed);
            }
        }
        return out;
    }

    public static String serializeSet(Set<String> pkgs) {
        if (pkgs == null || pkgs.isEmpty()) {
            return "";
        }
        StringBuilder sb = new StringBuilder();
        for (String p : pkgs) {
            if (p == null) continue;
            String t = p.trim();
            if (t.isEmpty()) continue;
            if (sb.length() > 0) sb.append(',');
            sb.append(t);
        }
        return sb.toString();
    }

    public static boolean containsPackage(String csv, String pkg) {
        if (TextUtils.isEmpty(csv) || TextUtils.isEmpty(pkg)) {
            return false;
        }
        int start = 0;
        int len = csv.length();
        while (start < len) {
            int comma = csv.indexOf(',', start);
            int end = (comma < 0) ? len : comma;
            while (start < end && csv.charAt(start) <= ' ') start++;
            while (end > start && csv.charAt(end - 1) <= ' ') end--;
            if (end - start == pkg.length() && csv.regionMatches(start, pkg, 0, pkg.length())) {
                return true;
            }
            if (comma < 0) break;
            start = comma + 1;
        }
        return false;
    }

    public static boolean containsAnyPackage(String csv, String pkg, String[] uidPkgs) {
        if (TextUtils.isEmpty(csv)) {
            return false;
        }
        if (!TextUtils.isEmpty(pkg) && containsPackage(csv, pkg)) {
            return true;
        }
        if (uidPkgs != null) {
            for (String p : uidPkgs) {
                if (containsPackage(csv, p)) {
                    return true;
                }
            }
        }
        return false;
    }

    private static final Set<String> ALWAYS_HIDDEN_ROM_PACKAGES = Collections.unmodifiableSet(
            new HashSet<>(Arrays.asList(
                    BAKASU_MANAGER_PKG,
                    "org.bakasu.bakasu",
                    "me.yuki.fina",
                    "me.yuki.fina.pr",
                    "org.omnirom.omnistyle",
                    "org.lineageos.settings.doze",
                    "com.android.theme.nadclear.system",
                    "com.android.theme.nadclear.systemui"
            ))
    );

    public static boolean isAlwaysHiddenRomPackage(String pkg) {
        return pkg != null && ALWAYS_HIDDEN_ROM_PACKAGES.contains(pkg);
    }

    public static boolean isAutoProtectExemptPackage(String pkg) {
        if (TextUtils.isEmpty(pkg)) {
            return true;
        }
        if ("com.android.settings".equals(pkg)
                || "com.android.systemui".equals(pkg)
                || "com.android.providers.settings".equals(pkg)
                || "com.android.stealthprofiles".equals(pkg)
                || "com.nusantara.stealthlocation".equals(pkg)
                || "com.google.android.gms".equals(pkg)
                || "com.google.android.gsf".equals(pkg)
                || "com.android.vending".equals(pkg)) {
            return true;
        }
        return DEFAULT_HIDDEN_PACKAGES.contains(pkg)
                || DEFAULT_HIDDEN_MOCK_PACKAGES.contains(pkg)
                || ALWAYS_HIDDEN_ROM_PACKAGES.contains(pkg);
    }

    public static boolean isDefaultHiddenPackage(String pkg) {
        return pkg != null && DEFAULT_HIDDEN_PACKAGES.contains(pkg);
    }
}
