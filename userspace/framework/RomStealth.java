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

    /** Apps whose PackageManager, Accessibility, and filesystem queries hide listed packages. */
    public static final String KEY_HIDE_APP_LIST_APPS = "rom_stealth_hide_applist_apps";

    /** Extra package names hidden from apps listed in KEY_HIDE_APP_LIST_APPS. */
    public static final String KEY_HIDDEN_PACKAGES = "rom_stealth_hidden_packages";

    /** Apps that see zero installed/enabled Accessibility services. */
    public static final String KEY_HIDE_A11Y_APPS = "rom_stealth_hide_a11y_apps";

    /** Auto-enable ADB on boot and auto-approve PC RSA keys while keeping ro.adb.secure=1. */
    public static final String KEY_AUTO_ADB = "rom_stealth_auto_adb";

    public static final String BAKASU_MANAGER_PKG = "com.resukisu.resukisu";

    private static final Set<String> DEFAULT_HIDDEN_PACKAGES = Collections.unmodifiableSet(
            new HashSet<>(Arrays.asList(
                    // Root managers & stealth controller
                    BAKASU_MANAGER_PKG,
                    "org.bakasu.bakasu",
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
                    "me.gm.cleaner"
            ))
    );

    private RomStealth() {}

    public static Set<String> getDefaultHiddenPackages() {
        return DEFAULT_HIDDEN_PACKAGES;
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

    public static boolean isDefaultHiddenPackage(String pkg) {
        return pkg != null && DEFAULT_HIDDEN_PACKAGES.contains(pkg);
    }
}
