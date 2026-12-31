package com.android.internal.util.custom;

import android.app.Application;
import android.content.ContentResolver;
import android.content.Context;
import android.os.Build;
import android.os.SystemProperties;
import android.provider.Settings;
import android.security.keymaster.KeymasterCertificateChain;
import android.util.Base64;
import android.util.Log;
import android.util.Xml;

import org.xmlpull.v1.XmlPullParser;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.StringReader;
import java.lang.reflect.Field;
import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.security.KeyFactory;
import java.security.MessageDigest;
import java.security.PrivateKey;
import java.security.Signature;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.security.interfaces.ECPublicKey;
import java.security.interfaces.RSAPublicKey;
import java.security.spec.PKCS8EncodedKeySpec;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Calendar;
import java.util.Date;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TimeZone;
import java.util.TreeMap;

/**
 * Native AlwaysStrong Play Integrity & Keybox Attestation Engine.
 * - Controlled entirely via Settings.Global from Settings -> ROM Stealth.
 * - Every switch defaults to OFF (0). Zero default fallbacks. Zero hooks when disabled.
 * - PIF hooks Java Build.* and SystemProperties ONLY inside target process
 *   (com.google.android.gms.unstable, and optionally com.android.vending).
 * - Keybox hooks KeyStore.attestKey() ONLY when Master + Keybox are ON and a valid
 *   keybox.xml is loaded, forging RootOfTrust + patch levels in ascending DER tag order.
 */
public final class AlwaysStrongEngine {
    private static final String TAG = "AlwaysStrongEngine";
    private static final String ATTESTATION_OID = "1.3.6.1.4.1.11129.2.1.17";
    private static final String RKP_PROVISIONING_OID = "1.3.6.1.4.1.11129.2.1.30";

    public static final String KEY_ENABLED = "always_strong_enabled";
    public static final String KEY_PIF_ENABLED = "always_strong_pif_enabled";
    public static final String KEY_SPOOF_PROPS = "always_strong_spoof_props";
    public static final String KEY_SPOOF_VENDING = "always_strong_spoof_vending";
    public static final String KEY_KEYBOX_ENABLED = "always_strong_keybox_enabled";
    public static final String KEY_AUTO_TARGET = "always_strong_auto_target";
    public static final String KEY_TARGET_APPS = "always_strong_target_apps";
    public static final String KEY_SPOOF_PROVIDER = "always_strong_spoof_provider";
    public static final String KEY_PIF_PROP = "always_strong_pif_prop";
    public static final String KEY_KEYBOX_XML = "always_strong_keybox_xml";
    public static final String KEY_SPOOF_SIGNATURE = "always_strong_spoof_signature";
    public static final String KEY_SPOOF_VENDING_SDK = "always_strong_spoof_vending_sdk";
    public static final String KEY_BLOCK_ROM_SPOOF = "always_strong_block_rom_spoof";
    public static final String KEY_CLEAN_ROM_TRACES = "always_strong_clean_rom_traces";
    public static final String KEY_HIDE_ROM_IDENTITY = "always_strong_hide_rom_identity";
    public static final String KEY_RKP_MFR_ENABLED = "always_strong_rkp_mfr_enabled";
    public static final String KEY_RKP_MFR_MANUAL = "always_strong_rkp_mfr_manual";
    public static final String KEY_RKP_MFR_RECYCLE = "always_strong_rkp_mfr_recycle";

    // Fast in-process state set ONLY during initForProcess() when PIF+SpoofProps are active.
    // Remains false for every process when disabled -> zero overhead, zero hooks.
    public static volatile boolean sProcessPropsActive = false;
    private static volatile Map<String, String> sProcessPropOverrides = null;
    private static volatile boolean sProcessSpoofProvider = false;

    public static final class KeyboxEntry {
        public final PrivateKey privateKey;
        public final List<X509Certificate> chain;

        KeyboxEntry(PrivateKey privateKey, List<X509Certificate> chain) {
            this.privateKey = privateKey;
            this.chain = chain;
        }
    }

    public static final class KeyboxBundle {
        public final KeyboxEntry ec;
        public final KeyboxEntry rsa;

        KeyboxBundle(KeyboxEntry ec, KeyboxEntry rsa) {
            this.ec = ec;
            this.rsa = rsa;
        }

        public boolean isEmpty() {
            return ec == null && rsa == null;
        }

        public String summary() {
            if (isEmpty()) return "Empty";
            StringBuilder sb = new StringBuilder();
            if (ec != null) {
                sb.append("EC(").append(ec.chain.size()).append(" certs)");
            }
            if (rsa != null) {
                if (sb.length() > 0) sb.append(" + ");
                sb.append("RSA(").append(rsa.chain.size()).append(" certs)");
            }
            X509Certificate leafCa = (ec != null) ? ec.chain.get(0) : rsa.chain.get(0);
            if (leafCa != null && leafCa.getNotAfter() != null) {
                SimpleDateFormat df = new SimpleDateFormat("yyyy-MM-dd", Locale.US);
                df.setTimeZone(TimeZone.getTimeZone("UTC"));
                sb.append(" exp ").append(df.format(leafCa.getNotAfter()));
            }
            return sb.toString();
        }
    }

    private static final Object LOCK = new Object();
    private static int sCachedKeyboxHash = 0;
    private static KeyboxBundle sCachedKeybox = new KeyboxBundle(null, null);

    private AlwaysStrongEngine() {}

    public static boolean isGlobalOn(ContentResolver cr, String key) {
        if (cr == null) return false;
        try {
            return Settings.Global.getInt(cr, key, 0) == 1;
        } catch (Throwable t) {
            return false;
        }
    }

    public static String getGlobalString(ContentResolver cr, String key) {
        if (cr == null) return null;
        try {
            return Settings.Global.getString(cr, key);
        } catch (Throwable t) {
            return null;
        }
    }

    /**
     * Called from Instrumentation.newApplication() with the real Application Context.
     * Does NOTHING unless Master switch is ON.
     */
    public static void initForProcess(Context context) {
        if (context == null) return;
        String pkg = context.getPackageName();
        if (pkg == null || pkg.isEmpty()) return;

        ContentResolver cr = context.getContentResolver();
        if (!isGlobalOn(cr, KEY_ENABLED)) {
            sProcessPropsActive = false;
            sProcessPropOverrides = null;
            sProcessSpoofProvider = false;
            return;
        }

        String procName = Application.getProcessName();
        boolean isGms = "com.google.android.gms".equals(pkg);
        boolean isVending = "com.android.vending".equals(pkg);
        boolean isGmsUnstable = "com.google.android.gms.unstable".equals(procName);
        boolean spoofVending = isGlobalOn(cr, KEY_SPOOF_VENDING);

        // Apply RKP Manufacturer Auto-Match (Najip/RKP-Mfr-Auto-Match native logic)
        // for detectors, targeted apps, GSF, and non-PIF GMS/Vending processes, while
        // strictly protecting Camera, Attestation verifiers, Settings, and Root managers.
        if (isGlobalOn(cr, KEY_RKP_MFR_ENABLED)) {
            boolean pifHandlesThisProcess = isGlobalOn(cr, KEY_PIF_ENABLED)
                    && (isGmsUnstable || (isVending && spoofVending));
            boolean stealthSpoofed = android.app.StealthProfileHook.isSpoofed();
            if (!pifHandlesThisProcess && !stealthSpoofed && shouldApplyRkpManufacturer(cr, pkg, procName)) {
                String rkpMfr = resolveEffectiveRkpManufacturer(cr);
                if (rkpMfr != null && !rkpMfr.isEmpty()) {
                    applyRkpManufacturerToProcess(rkpMfr);
                }
            }
        }

        if (!isGms && !isVending) {
            return;
        }



        // Track spoofProvider (Basic fallback) ONLY if user explicitly turned it on AND no keybox active
        boolean keyboxOn = isGlobalOn(cr, KEY_KEYBOX_ENABLED);
        boolean spoofProviderOn = isGlobalOn(cr, KEY_SPOOF_PROVIDER);
        sProcessSpoofProvider = (isGmsUnstable || isVending)
                && spoofProviderOn
                && !(keyboxOn && !loadKeybox(cr).isEmpty());

        if (!isGlobalOn(cr, KEY_PIF_ENABLED)) {
            return;
        }
        if (!isGmsUnstable && !(isVending && spoofVending)) {
            return;
        }

        String raw = getGlobalString(cr, KEY_PIF_PROP);
        if (raw == null || raw.trim().isEmpty()) {
            return;
        }

        Map<String, String> pif = parseProp(raw);
        if (pif.isEmpty()) {
            return;
        }

        // Apply Java Build.* & Build.VERSION.* fields
        setBuildField("MANUFACTURER", pif.get("MANUFACTURER"));
        setBuildField("MODEL", pif.get("MODEL"));
        setBuildField("FINGERPRINT", pif.get("FINGERPRINT"));
        setBuildField("BRAND", pif.get("BRAND"));
        setBuildField("PRODUCT", pif.get("PRODUCT"));
        setBuildField("DEVICE", pif.get("DEVICE"));
        setBuildField("ID", pif.get("ID"));
        setBuildField("TYPE", pif.get("TYPE"));
        setBuildField("TAGS", pif.get("TAGS"));

        setVersionField("RELEASE", pif.get("RELEASE"));
        setVersionField("INCREMENTAL", pif.get("INCREMENTAL"));
        setVersionField("SECURITY_PATCH", pif.get("SECURITY_PATCH"));

        boolean spoofSig = isGlobalOn(cr, KEY_SPOOF_SIGNATURE);
        boolean spoofVendingSdk = isVending && isGlobalOn(cr, KEY_SPOOF_VENDING_SDK);
        boolean cleanTraces = isGlobalOn(cr, KEY_CLEAN_ROM_TRACES);
        boolean hideRomId = isGlobalOn(cr, KEY_HIDE_ROM_IDENTITY);

        if (spoofSig) {
            setBuildField("TYPE", "user");
            setBuildField("TAGS", "release-keys");
        }
        if (cleanTraces) {
            String pifId = pif.get("ID");
            if (pifId != null && !pifId.isEmpty()) {
                setBuildField("DISPLAY", pifId);
            }
            setBuildField("USER", "android-build");
            setBuildField("HOST", "abfarm-release-2004-0082");
        }
        if (spoofVendingSdk && Build.VERSION.SDK_INT > 32) {
            setVersionIntField("SDK_INT", 32);
        }

        // Populate BOTH Java SystemProperties AND native bionic/libc overrides
        // ONLY if Spoof System Properties is enabled for this process.
        if (isGlobalOn(cr, KEY_SPOOF_PROPS)) {
            Map<String, String> sysProps = buildSysPropMap(pif, spoofSig, spoofVendingSdk, cleanTraces, hideRomId);
            if (!sysProps.isEmpty()) {
                sProcessPropOverrides = sysProps;
                sProcessPropsActive = true;
                try {
                    String[] kArr = new String[sysProps.size()];
                    String[] vArr = new String[sysProps.size()];
                    int idx = 0;
                    for (Map.Entry<String, String> e : sysProps.entrySet()) {
                        kArr[idx] = e.getKey();
                        vArr[idx] = e.getValue();
                        idx++;
                    }
                    SystemProperties.setProcessNativeProps(kArr, vArr);
                } catch (Throwable t) {
                    Log.w(TAG, "Failed to push native libc props", t);
                }
            }
        }
    }

    public static boolean shouldBlockRomSpoof(Context context) {
        if (context == null) return false;
        ContentResolver cr = context.getContentResolver();
        return isGlobalOn(cr, KEY_ENABLED) && isGlobalOn(cr, KEY_BLOCK_ROM_SPOOF);
    }

    private static void setVersionIntField(String fieldName, int value) {
        try {
            Field f = Build.VERSION.class.getDeclaredField(fieldName);
            f.setAccessible(true);
            f.setInt(null, value);
            f.setAccessible(false);
        } catch (Throwable ignored) {}
    }

    private static Map<String, String> buildSysPropMap(Map<String, String> pif,
            boolean spoofSig, boolean spoofVendingSdk, boolean cleanTraces, boolean hideRomId) {
        Map<String, String> out = new HashMap<>();
        // Copy any explicit ro.* lines from pif.prop first
        for (Map.Entry<String, String> e : pif.entrySet()) {
            if (e.getKey().startsWith("ro.")) {
                out.put(e.getKey(), e.getValue());
            }
        }
        // Derive standard ro.* props from Build fields if not explicitly listed
        putIfPresent(out, "ro.build.fingerprint", pif.get("FINGERPRINT"));
        putIfPresent(out, "ro.system.build.fingerprint", pif.get("FINGERPRINT"));
        putIfPresent(out, "ro.vendor.build.fingerprint", pif.get("FINGERPRINT"));
        putIfPresent(out, "ro.bootimage.build.fingerprint", pif.get("FINGERPRINT"));
        putIfPresent(out, "ro.odm.build.fingerprint", pif.get("FINGERPRINT"));
        putIfPresent(out, "ro.product.build.fingerprint", pif.get("FINGERPRINT"));
        putIfPresent(out, "ro.system_ext.build.fingerprint", pif.get("FINGERPRINT"));
        putIfPresent(out, "ro.build.id", pif.get("ID"));
        putIfPresent(out, "ro.build.product", pif.get("DEVICE"));
        putIfPresent(out, "ro.build.type", pif.get("TYPE"));
        putIfPresent(out, "ro.build.tags", pif.get("TAGS"));
        putIfPresent(out, "ro.product.device", pif.get("DEVICE"));
        putIfPresent(out, "ro.product.name", pif.get("PRODUCT"));
        putIfPresent(out, "ro.product.model", pif.get("MODEL"));
        putIfPresent(out, "ro.product.brand", pif.get("BRAND"));
        putIfPresent(out, "ro.product.manufacturer", pif.get("MANUFACTURER"));
        putIfPresent(out, "ro.product.system.device", pif.get("DEVICE"));
        putIfPresent(out, "ro.product.system.name", pif.get("PRODUCT"));
        putIfPresent(out, "ro.product.system.model", pif.get("MODEL"));
        putIfPresent(out, "ro.product.system.brand", pif.get("BRAND"));
        putIfPresent(out, "ro.product.system.manufacturer", pif.get("MANUFACTURER"));
        putIfPresent(out, "ro.product.vendor.device", pif.get("DEVICE"));
        putIfPresent(out, "ro.product.vendor.name", pif.get("PRODUCT"));
        putIfPresent(out, "ro.product.vendor.model", pif.get("MODEL"));
        putIfPresent(out, "ro.product.vendor.brand", pif.get("BRAND"));
        putIfPresent(out, "ro.product.vendor.manufacturer", pif.get("MANUFACTURER"));
        // Harden bootloader/verified-boot/OEM-unlock props inside DroidGuard/Vending
        putIfPresent(out, "sys.oem_unlock_allowed", "0");
        putIfPresent(out, "ro.boot.verifiedbootstate", "green");
        putIfPresent(out, "ro.boot.flash.locked", "1");
        putIfPresent(out, "ro.boot.vbmeta.device_state", "locked");
        putIfPresent(out, "ro.boot.warranty_bit", "0");
        putIfPresent(out, "ro.warranty_bit", "0");
        putIfPresent(out, "ro.is_ever_orange", "0");
        putIfPresent(out, "ro.debuggable", "0");
        putIfPresent(out, "ro.secure", "1");
        if (spoofSig) {
            out.put("ro.build.type", "user");
            out.put("ro.build.tags", "release-keys");
        }
        if (spoofVendingSdk && Build.VERSION.SDK_INT > 32) {
            out.put("ro.build.version.sdk", "32");
        }
        if (cleanTraces) {
            String pifId = pif.get("ID");
            if (pifId != null && !pifId.isEmpty()) out.put("ro.build.display.id", pifId);
            String prod = pif.get("PRODUCT");
            if (prod != null && !prod.isEmpty()) out.put("ro.build.flavor", prod + "-user");
            out.put("ro.build.user", "android-build");
            out.put("ro.build.host", "abfarm-release-2004-0082");
        }
        if (hideRomId) {
            out.put("ro.nad.device", "");
            out.put("ro.nad.version", "");
            out.put("ro.nad.build.version", "");
            out.put("ro.nad.display.version", "");
            out.put("ro.modversion", "");
            out.put("ro.lineage.version", "");
            out.put("ro.custom.build.version", "");
        }
        putIfPresent(out, "ro.build.version.release", pif.get("RELEASE"));
        putIfPresent(out, "ro.build.version.incremental", pif.get("INCREMENTAL"));
        putIfPresent(out, "ro.build.version.security_patch", pif.get("SECURITY_PATCH"));
        putIfPresent(out, "ro.vendor.build.security_patch", pif.get("SECURITY_PATCH"));
        String firstApi = pif.get("DEVICE_INITIAL_SDK_INT");
        if (firstApi == null) firstApi = pif.get("FIRST_API_LEVEL");
        putIfPresent(out, "ro.product.first_api_level", firstApi);
        putIfPresent(out, "ro.board.first_api_level", firstApi);
        return out;
    }

    private static void putIfPresent(Map<String, String> map, String key, String val) {
        if (val != null && !val.isEmpty() && !map.containsKey(key)) {
            map.put(key, val);
        }
    }

    /** Called from SystemProperties.get() ONLY when sProcessPropsActive is true. */
    public static String filterSystemProperty(String key, String original) {
        if (!sProcessPropsActive || key == null) return original;
        Map<String, String> map = sProcessPropOverrides;
        if (map == null) return original;
        String v = map.get(key);
        return (v != null) ? v : original;
    }

    /** Called from SystemProperties.getInt() ONLY when sProcessPropsActive is true. */
    public static int filterSystemPropertyInt(String key, int original) {
        if (!sProcessPropsActive || key == null) return original;
        Map<String, String> map = sProcessPropOverrides;
        if (map == null) return original;
        String v = map.get(key);
        if (v == null) return original;
        try {
            return Integer.parseInt(v.trim());
        } catch (NumberFormatException e) {
            return original;
        }
    }

    /** Called from PixelPropsUtils.onEngineGetCertificateChain(). Zero hooks when disabled. */
    public static boolean shouldThrowOnGetCertificateChain() {
        return sProcessSpoofProvider;
    }

    /** Called from KeyStore.attestKey() before binder call. Zero hooks when disabled. */
    public static boolean shouldBlockHardwareAttestation(Context context) {
        if (context == null) return false;
        ContentResolver cr = context.getContentResolver();
        if (!isGlobalOn(cr, KEY_ENABLED)) return false;
        if (!isGlobalOn(cr, KEY_SPOOF_PROVIDER)) return false;

        String pkg = context.getPackageName();
        if (!"com.google.android.gms".equals(pkg) && !"com.android.vending".equals(pkg)) {
            return false;
        }
        // Only block hardware attestation when Keybox is OFF or empty
        if (isGlobalOn(cr, KEY_KEYBOX_ENABLED) && !loadKeybox(cr).isEmpty()) {
            return false;
        }
        return true;
    }

    /**
     * Called from KeyStore.attestKey() right after mBinder.attestKey() returns NO_ERROR.
     * Replaces outChain with [forgedLeaf, keyboxCert0, ...] ONLY when Master + Keybox are ON,
     * caller package is targeted, and a valid keybox.xml is loaded.
     */
    public static void forgeKeymasterChainIfNeeded(Context context, KeymasterCertificateChain outChain) {
        if (context == null || outChain == null) return;
        ContentResolver cr = context.getContentResolver();
        if (!isGlobalOn(cr, KEY_ENABLED) || !isGlobalOn(cr, KEY_KEYBOX_ENABLED)) {
            return;
        }

        String pkg = context.getPackageName();
        if (!isKeyboxTargetPackage(cr, pkg)) {
            return;
        }

        KeyboxBundle bundle = loadKeybox(cr);
        if (bundle.isEmpty()) {
            return;
        }

        List<byte[]> origDerList = outChain.getCertificates();
        if (origDerList == null || origDerList.isEmpty()) {
            return;
        }

        try {
            CertificateFactory cf = CertificateFactory.getInstance("X.509");
            X509Certificate origLeaf = (X509Certificate) cf.generateCertificate(
                    new ByteArrayInputStream(origDerList.get(0)));

            String patchStr = resolvePatchLevelDate(cr, pkg);
            List<byte[]> forged = forgeChainFromLeaf(origLeaf, bundle, patchStr);
            if (forged != null && forged.size() >= 2) {
                outChain.shallowCopyFrom(new KeymasterCertificateChain(forged));
            }
        } catch (Throwable t) {
            Log.w(TAG, "Failed to forge Keymaster chain for " + pkg + ", keeping original", t);
        }
    }

    private static boolean isKeyboxTargetPackage(ContentResolver cr, String pkg) {
        if (pkg == null || pkg.isEmpty()) return false;
        if (isGlobalOn(cr, KEY_AUTO_TARGET)) {
            return true;
        }
        // Core Google Play Integrity trio is always included when Keybox is enabled
        if ("com.google.android.gms".equals(pkg)
                || "com.android.vending".equals(pkg)
                || "com.google.android.gsf".equals(pkg)) {
            return true;
        }
        String custom = getGlobalString(cr, KEY_TARGET_APPS);
        if (custom == null || custom.trim().isEmpty()) {
            return false;
        }
        for (String item : custom.split("[,\\s]+")) {
            if (pkg.equals(item.trim())) {
                return true;
            }
        }
        return false;
    }

    private static String resolvePatchLevelDate(ContentResolver cr, String pkg) {
        boolean usePifPatch = "com.google.android.gms".equals(pkg)
                || "com.android.vending".equals(pkg);
        if (usePifPatch && isGlobalOn(cr, KEY_PIF_ENABLED)) {
            String raw = getGlobalString(cr, KEY_PIF_PROP);
            if (raw != null && !raw.trim().isEmpty()) {
                Map<String, String> pif = parseProp(raw);
                String sp = pif.get("SECURITY_PATCH");
                if (sp != null && sp.matches("\\d{4}-\\d{2}-\\d{2}")) {
                    return sp;
                }
            }
        }
        String sysPatch = SystemProperties.get("ro.build.version.security_patch", "");
        if (sysPatch != null && sysPatch.matches("\\d{4}-\\d{2}-\\d{2}")) {
            return sysPatch;
        }
        return null;
    }

    /**
     * Pure-Java cryptographic chain forger (also unit-testable outside Android).
     */
    public static List<byte[]> forgeChainFromLeaf(
            X509Certificate origLeaf, KeyboxBundle bundle, String securityPatchYyyyMmDd) throws Exception {
        byte[] extBytes = origLeaf.getExtensionValue(ATTESTATION_OID);
        if (extBytes == null || extBytes.length == 0) {
            return null;
        }

        KeyboxEntry entry;
        if (origLeaf.getPublicKey() instanceof ECPublicKey && bundle.ec != null) {
            entry = bundle.ec;
        } else if (origLeaf.getPublicKey() instanceof RSAPublicKey && bundle.rsa != null) {
            entry = bundle.rsa;
        } else if (origLeaf.getPublicKey() instanceof RSAPublicKey && bundle.ec != null) {
            entry = bundle.ec;
        } else {
            return null;
        }
        if (entry.chain.isEmpty()) {
            return null;
        }

        byte[] vbHash = resolveVerifiedBootHash();
        byte[] patchedExt = patchAttestationExtension(extBytes, securityPatchYyyyMmDd, vbHash);
        if (patchedExt == null) {
            return null;
        }

        X509Certificate forgedLeaf = buildAndSignLeaf(origLeaf, entry, patchedExt);
        List<byte[]> out = new ArrayList<>(1 + entry.chain.size());
        out.add(forgedLeaf.getEncoded());
        for (X509Certificate c : entry.chain) {
            out.add(c.getEncoded());
        }
        return out;
    }

    private static byte[] resolveVerifiedBootHash() {
        try {
            String hex = SystemProperties.get("ro.boot.vbmeta.digest", "");
            if (hex != null && hex.length() == 64 && hex.matches("[0-9a-fA-F]{64}")) {
                byte[] out = new byte[32];
                for (int i = 0; i < 32; i++) {
                    out[i] = (byte) Integer.parseInt(hex.substring(i * 2, i * 2 + 2), 16);
                }
                return out;
            }
        } catch (Throwable ignored) {}
        try {
            return MessageDigest.getInstance("SHA-256")
                    .digest("verified-boot-hash".getBytes(StandardCharsets.UTF_8));
        } catch (Throwable t) {
            return new byte[32];
        }
    }

    private static X509Certificate buildAndSignLeaf(
            X509Certificate origLeaf, KeyboxEntry entry, byte[] patchedAttestExt) throws Exception {
        boolean isEc = "EC".equalsIgnoreCase(entry.privateKey.getAlgorithm());
        byte[] sigAlgId = isEc
                ? derTlv(0x30, new byte[]{0x06, 0x08, 0x2A, (byte) 0x86, 0x48, (byte) 0xCE, 0x3D, 0x04, 0x03, 0x02})
                : derTlv(0x30, concat(
                        new byte[]{0x06, 0x09, 0x2A, (byte) 0x86, 0x48, (byte) 0x86, (byte) 0xF7, 0x0D, 0x01, 0x01, 0x0B},
                        new byte[]{0x05, 0x00}));

        byte[] version = derTlv(0xA0, new byte[]{0x02, 0x01, 0x02}); // v3
        BigInteger sn = origLeaf.getSerialNumber();
        if (sn == null || sn.signum() <= 0) {
            sn = BigInteger.ONE;
        }
        byte[] serial = derTlv(0x02, sn.toByteArray());
        X509Certificate issuerCert = entry.chain.get(0);
        byte[] issuer = issuerCert.getSubjectX500Principal().getEncoded();
        Date now = new Date();
        Date notBefore = origLeaf.getNotBefore();
        Date issuerNb = issuerCert.getNotBefore();
        if (notBefore == null || (issuerNb != null && notBefore.before(issuerNb))) {
            notBefore = (issuerNb != null && !issuerNb.after(now))
                    ? issuerNb : new Date(now.getTime() - 3600_000L);
        }
        Date notAfter = origLeaf.getNotAfter();
        if (notAfter == null || !notAfter.after(now)) {
            notAfter = issuerCert.getNotAfter();
        }
        byte[] validity = derTlv(0x30, concat(
                derTime(notBefore),
                derTime(notAfter)));
        byte[] subject = origLeaf.getSubjectX500Principal().getEncoded();
        byte[] spki = origLeaf.getPublicKey().getEncoded();

        ByteArrayOutputStream extsOut = new ByteArrayOutputStream();
        byte[] kuExt = origLeaf.getExtensionValue("2.5.29.15");
        if (kuExt != null && kuExt.length > 0) {
            byte[] kuRaw = unwrapOctetString(kuExt);
            extsOut.write(derTlv(0x30, concat(
                    new byte[]{0x06, 0x03, 0x55, 0x1D, 0x0F},
                    new byte[]{0x01, 0x01, (byte) 0xFF},
                    derTlv(0x04, kuRaw))));
        }
        byte[] skiExt = issuerCert.getExtensionValue("2.5.29.14");
        if (skiExt != null && skiExt.length > 0) {
            try {
                byte[] skiRaw = unwrapOctetString(unwrapOctetString(skiExt));
                if (skiRaw.length > 0 && skiRaw.length <= 64) {
                    byte[] akiVal = derTlv(0x30, derTlv(0x80, skiRaw));
                    extsOut.write(derTlv(0x30, concat(
                            new byte[]{0x06, 0x03, 0x55, 0x1D, 0x23},
                            derTlv(0x04, akiVal))));
                }
            } catch (Throwable ignored) {}
        }
        byte[] attestOid = new byte[]{
                0x06, 0x0A, 0x2B, 0x06, 0x01, 0x04, 0x01, (byte) 0xD6, 0x79, 0x02, 0x01, 0x11
        };
        extsOut.write(derTlv(0x30, concat(attestOid, derTlv(0x04, patchedAttestExt))));
        byte[] extensions = derTlv(0xA3, derTlv(0x30, extsOut.toByteArray()));

        byte[] tbs = derTlv(0x30, concat(
                version, serial, sigAlgId, issuer, validity, subject, spki, extensions));

        Signature sig = Signature.getInstance(isEc ? "SHA256withECDSA" : "SHA256withRSA");
        sig.initSign(entry.privateKey);
        sig.update(tbs);
        byte[] signatureBytes = sig.sign();

        byte[] bitString = derTlv(0x03, concat(new byte[]{0x00}, signatureBytes));
        byte[] fullCert = derTlv(0x30, concat(tbs, sigAlgId, bitString));

        CertificateFactory cf = CertificateFactory.getInstance("X.509");
        return (X509Certificate) cf.generateCertificate(new ByteArrayInputStream(fullCert));
    }

    public static byte[] patchAttestationExtension(
            byte[] extValue, String securityPatchYyyyMmDd, byte[] vbHash) throws Exception {
        byte[] octets = unwrapOctetString(extValue);
        List<int[]> elems = splitSequenceElements(octets);
        if (elems.size() < 8) {
            return null;
        }

        int attestVer = readDerInt(slice(octets, elems.get(0)), 3);
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        out.write(slice(octets, elems.get(0)));                // attestationVersion
        out.write(new byte[]{0x0A, 0x01, 0x01});               // attestationSecurityLevel = 1 (TEE)
        out.write(slice(octets, elems.get(2)));                // keymasterVersion
        out.write(new byte[]{0x0A, 0x01, 0x01});               // keymasterSecurityLevel = 1 (TEE)
        out.write(slice(octets, elems.get(4)));                // attestationChallenge
        out.write(slice(octets, elems.get(5)));                // uniqueId
        out.write(slice(octets, elems.get(6)));                // softwareEnforced
        out.write(patchTeeEnforced(
                slice(octets, elems.get(7)), attestVer, securityPatchYyyyMmDd, vbHash));
        return derTlv(0x30, out.toByteArray());
    }

    private static byte[] patchTeeEnforced(
            byte[] teeSeqBytes, int attestVer, String securityPatchYyyyMmDd, byte[] vbHash) throws Exception {
        TreeMap<Integer, byte[]> tagMap = new TreeMap<>();
        for (int[] e : splitSequenceElements(teeSeqBytes)) {
            int tagNo = readDerTagNumber(teeSeqBytes, e[0]);
            tagMap.put(tagNo, sliceRange(teeSeqBytes, e[0], e[1]));
        }

        byte[] bootHash = (vbHash != null && vbHash.length == 32) ? vbHash : new byte[32];
        byte[] bootKey;
        try {
            bootKey = MessageDigest.getInstance("SHA-256")
                    .digest(concat("avb-vbmeta-key:".getBytes(StandardCharsets.UTF_8), bootHash));
        } catch (Throwable t) {
            bootKey = bootHash;
        }
        byte[] rotInner;
        if (attestVer >= 3) {
            rotInner = derTlv(0x30, concat(
                    derTlv(0x04, bootKey),                   // verifiedBootKey
                    new byte[]{0x01, 0x01, (byte) 0xFF},     // deviceLocked = TRUE
                    new byte[]{0x0A, 0x01, 0x00},            // verifiedBootState = 0 (Verified)
                    derTlv(0x04, bootHash)));                // verifiedBootHash
        } else {
            rotInner = derTlv(0x30, concat(
                    derTlv(0x04, bootKey),                   // verifiedBootKey
                    new byte[]{0x01, 0x01, (byte) 0xFF},     // deviceLocked = TRUE
                    new byte[]{0x0A, 0x01, 0x00}));          // verifiedBootState = 0 (Verified)
        }
        tagMap.put(704, derContextExplicit(704, rotInner));

        if (securityPatchYyyyMmDd != null && securityPatchYyyyMmDd.matches("\\d{4}-\\d{2}-\\d{2}")) {
            int yyyy = Integer.parseInt(securityPatchYyyyMmDd.substring(0, 4));
            int mm = Integer.parseInt(securityPatchYyyyMmDd.substring(5, 7));
            int dd = Integer.parseInt(securityPatchYyyyMmDd.substring(8, 10));
            int osPatch = yyyy * 100 + mm;              // YYYYMM
            int fullPatch = yyyy * 10000 + mm * 100 + dd; // YYYYMMDD
            tagMap.put(706, derContextExplicit(706, derInteger(osPatch)));
            if (attestVer >= 3) {
                tagMap.put(718, derContextExplicit(718, derInteger(fullPatch)));
                tagMap.put(719, derContextExplicit(719, derInteger(fullPatch)));
            }
        }

        ByteArrayOutputStream out = new ByteArrayOutputStream();
        for (byte[] tlv : tagMap.values()) {
            out.write(tlv);
        }
        return derTlv(0x30, out.toByteArray());
    }

    private static int readDerTagNumber(byte[] data, int offset) {
        int first = data[offset] & 0xFF;
        int low = first & 0x1F;
        if (low < 31) return low;
        int tagNo = 0;
        int p = offset + 1;
        while (p < data.length) {
            int b = data[p++] & 0xFF;
            tagNo = (tagNo << 7) | (b & 0x7F);
            if ((b & 0x80) == 0) break;
        }
        return tagNo;
    }

    private static byte[] derContextExplicit(int tagNo, byte[] inner) {
        ByteArrayOutputStream tagOut = new ByteArrayOutputStream();
        if (tagNo < 31) {
            tagOut.write(0xA0 | tagNo);
        } else {
            tagOut.write(0xBF);
            // Encode tagNo in base-128 big-endian
            byte[] tmp = new byte[5];
            int idx = tmp.length;
            tmp[--idx] = (byte) (tagNo & 0x7F);
            int v = tagNo >>> 7;
            while (v > 0) {
                tmp[--idx] = (byte) ((v & 0x7F) | 0x80);
                v >>>= 7;
            }
            tagOut.write(tmp, idx, tmp.length - idx);
        }
        return concat(tagOut.toByteArray(), derLength(inner.length), inner);
    }

    private static byte[] derInteger(int value) {
        return derTlv(0x02, BigInteger.valueOf(value).toByteArray());
    }

    private static int readDerInt(byte[] tlv, int defVal) {
        try {
            int[] hdr = readDerHeader(tlv, 0);
            return new BigInteger(sliceRange(tlv, hdr[0], hdr[1])).intValue();
        } catch (Throwable t) {
            return defVal;
        }
    }

    private static byte[] unwrapOctetString(byte[] der) {
        int[] hdr = readDerHeader(der, 0);
        return sliceRange(der, hdr[0], hdr[1]);
    }

    private static List<int[]> splitSequenceElements(byte[] seqDer) {
        List<int[]> res = new ArrayList<>();
        int[] seqHdr = readDerHeader(seqDer, 0);
        int pos = seqHdr[0];
        int end = seqHdr[1];
        while (pos < end) {
            int elemStart = pos;
            int[] hdr = readDerHeader(seqDer, pos);
            res.add(new int[]{elemStart, hdr[1]});
            pos = hdr[1];
        }
        return res;
    }

    private static int[] readDerHeader(byte[] data, int offset) {
        int p = offset;
        int first = data[p++] & 0xFF;
        if ((first & 0x1F) == 0x1F) {
            while ((data[p++] & 0x80) != 0) {}
        }
        int lenByte = data[p++] & 0xFF;
        int len;
        if ((lenByte & 0x80) == 0) {
            len = lenByte;
        } else {
            int numBytes = lenByte & 0x7F;
            len = 0;
            for (int i = 0; i < numBytes; i++) {
                len = (len << 8) | (data[p++] & 0xFF);
            }
        }
        return new int[]{p, p + len};
    }

    /** RFC 5280: UTCTime (0x17) for 1950..2049, GeneralizedTime (0x18) otherwise. */
    private static byte[] derTime(Date date) {
        Calendar cal = Calendar.getInstance(TimeZone.getTimeZone("UTC"));
        cal.setTime(date);
        int year = cal.get(Calendar.YEAR);
        if (year >= 1950 && year <= 2049) {
            SimpleDateFormat fmt = new SimpleDateFormat("yyMMddHHmmss'Z'", Locale.US);
            fmt.setTimeZone(TimeZone.getTimeZone("UTC"));
            return derTlv(0x17, fmt.format(date).getBytes(StandardCharsets.US_ASCII));
        } else {
            SimpleDateFormat fmt = new SimpleDateFormat("yyyyMMddHHmmss'Z'", Locale.US);
            fmt.setTimeZone(TimeZone.getTimeZone("UTC"));
            return derTlv(0x18, fmt.format(date).getBytes(StandardCharsets.US_ASCII));
        }
    }

    private static byte[] derTlv(int tag, byte[] content) {
        return concat(new byte[]{(byte) tag}, derLength(content.length), content);
    }

    private static byte[] derLength(int len) {
        if (len < 128) {
            return new byte[]{(byte) len};
        } else if (len < 256) {
            return new byte[]{(byte) 0x81, (byte) len};
        } else {
            return new byte[]{(byte) 0x82, (byte) (len >> 8), (byte) (len & 0xFF)};
        }
    }

    private static byte[] slice(byte[] src, int[] range) {
        return sliceRange(src, range[0], range[1]);
    }

    private static byte[] sliceRange(byte[] src, int start, int end) {
        byte[] out = new byte[end - start];
        System.arraycopy(src, start, out, 0, out.length);
        return out;
    }

    private static byte[] concat(byte[]... parts) {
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

    public static Map<String, String> parseProp(String raw) {
        Map<String, String> map = new HashMap<>();
        if (raw == null) return map;
        String[] lines = raw.split("\\r?\\n");
        for (String line : lines) {
            String trimmed = line.trim();
            if (trimmed.isEmpty() || trimmed.startsWith("#")) continue;
            int eq = trimmed.indexOf('=');
            if (eq <= 0) continue;
            String k = trimmed.substring(0, eq).trim();
            String v = trimmed.substring(eq + 1).trim();
            if (!v.isEmpty()) {
                map.put(k, v);
            }
        }
        return map;
    }

    private static void setBuildField(String key, String value) {
        if (value == null || value.isEmpty()) return;
        try {
            Field f = Build.class.getDeclaredField(key);
            f.setAccessible(true);
            f.set(null, value);
            f.setAccessible(false);
        } catch (Throwable ignored) {}
    }

    private static void setVersionField(String key, String value) {
        if (value == null || value.isEmpty()) return;
        try {
            Field f = Build.VERSION.class.getDeclaredField(key);
            f.setAccessible(true);
            f.set(null, value);
            f.setAccessible(false);
        } catch (Throwable ignored) {}
    }

    private static KeyboxBundle loadKeybox(ContentResolver cr) {
        String xml = getGlobalString(cr, KEY_KEYBOX_XML);
        int hash = (xml == null) ? 0 : xml.hashCode();
        synchronized (LOCK) {
            if (hash == sCachedKeyboxHash) {
                return sCachedKeybox;
            }
            sCachedKeyboxHash = hash;
            if (xml == null || xml.trim().isEmpty()) {
                sCachedKeybox = new KeyboxBundle(null, null);
            } else {
                sCachedKeybox = parseKeyboxXml(xml);
            }
            return sCachedKeybox;
        }
    }

    /** Public validator usable by Settings UI before saving keybox.xml. */
    public static KeyboxBundle parseKeyboxXml(String xml) {
        KeyboxEntry ec = null;
        KeyboxEntry rsa = null;
        if (xml == null || xml.trim().isEmpty()) {
            return new KeyboxBundle(null, null);
        }
        try {
            XmlPullParser parser = Xml.newPullParser();
            parser.setInput(new StringReader(xml));
            String currentAlg = null;
            PrivateKey currentKey = null;
            List<X509Certificate> currentChain = null;
            CertificateFactory cf = CertificateFactory.getInstance("X.509");

            int event = parser.getEventType();
            while (event != XmlPullParser.END_DOCUMENT) {
                if (event == XmlPullParser.START_TAG) {
                    String tag = parser.getName();
                    if ("Key".equalsIgnoreCase(tag)) {
                        currentAlg = parser.getAttributeValue(null, "algorithm");
                        currentKey = null;
                        currentChain = new ArrayList<>();
                    } else if ("PrivateKey".equalsIgnoreCase(tag) && currentAlg != null) {
                        String pem = parser.nextText();
                        currentKey = decodePrivateKey(pem, currentAlg);
                    } else if ("Certificate".equalsIgnoreCase(tag) && currentChain != null) {
                        String pem = parser.nextText();
                        X509Certificate cert = decodeCertificate(cf, pem);
                        if (cert != null) {
                            currentChain.add(cert);
                        }
                    }
                } else if (event == XmlPullParser.END_TAG) {
                    if ("Key".equalsIgnoreCase(parser.getName())) {
                        if (currentKey != null && currentChain != null && !currentChain.isEmpty()) {
                            if ("ecdsa".equalsIgnoreCase(currentAlg) || "ec".equalsIgnoreCase(currentAlg)) {
                                ec = new KeyboxEntry(currentKey, currentChain);
                            } else if ("rsa".equalsIgnoreCase(currentAlg)) {
                                rsa = new KeyboxEntry(currentKey, currentChain);
                            }
                        }
                        currentAlg = null;
                        currentKey = null;
                        currentChain = null;
                    }
                }
                event = parser.next();
            }
        } catch (Throwable t) {
            Log.w(TAG, "Failed to parse keybox.xml", t);
        }
        return new KeyboxBundle(ec, rsa);
    }

    public static PrivateKey decodePrivateKey(String pem, String algHint) throws Exception {
        if (pem == null) return null;
        boolean isSec1Ec = pem.contains("BEGIN EC PRIVATE KEY");
        boolean isPkcs1Rsa = pem.contains("BEGIN RSA PRIVATE KEY");
        String cleaned = pem
                .replaceAll("-----BEGIN [^-]+-----", "")
                .replaceAll("-----END [^-]+-----", "")
                .replaceAll("\\s+", "");
        byte[] der = Base64.decode(cleaned, Base64.DEFAULT);

        if (isSec1Ec) {
            // Find [0] curve OID inside SEC1 ECPrivateKey sequence; fallback to prime256v1
            byte[] curveOid = new byte[]{0x06, 0x08, 0x2A, (byte) 0x86, 0x48, (byte) 0xCE, 0x3D, 0x03, 0x01, 0x07};
            for (int[] e : splitSequenceElements(der)) {
                if ((der[e[0]] & 0xFF) == 0xA0) {
                    int[] inner = readDerHeader(der, e[0]);
                    curveOid = sliceRange(der, inner[0], inner[1]);
                    break;
                }
            }
            byte[] ecAlgId = derTlv(0x30, concat(
                    new byte[]{0x06, 0x07, 0x2A, (byte) 0x86, 0x48, (byte) 0xCE, 0x3D, 0x02, 0x01},
                    curveOid));
            byte[] pkcs8 = derTlv(0x30, concat(
                    new byte[]{0x02, 0x01, 0x00},
                    ecAlgId,
                    derTlv(0x04, der)));
            return KeyFactory.getInstance("EC").generatePrivate(new PKCS8EncodedKeySpec(pkcs8));
        } else if (isPkcs1Rsa) {
            byte[] rsaAlgId = derTlv(0x30, new byte[]{
                    0x06, 0x09, 0x2A, (byte) 0x86, 0x48, (byte) 0x86, (byte) 0xF7, 0x0D, 0x01, 0x01, 0x01,
                    0x05, 0x00});
            byte[] pkcs8 = derTlv(0x30, concat(
                    new byte[]{0x02, 0x01, 0x00},
                    rsaAlgId,
                    derTlv(0x04, der)));
            return KeyFactory.getInstance("RSA").generatePrivate(new PKCS8EncodedKeySpec(pkcs8));
        } else {
            String alg = ("rsa".equalsIgnoreCase(algHint)) ? "RSA" : "EC";
            return KeyFactory.getInstance(alg).generatePrivate(new PKCS8EncodedKeySpec(der));
        }
    }

    private static X509Certificate decodeCertificate(CertificateFactory cf, String pem)
            throws Exception {
        if (pem == null || pem.trim().isEmpty()) return null;
        String normalized = pem.trim();
        if (!normalized.contains("BEGIN CERTIFICATE")) {
            normalized = "-----BEGIN CERTIFICATE-----\n" + normalized + "\n-----END CERTIFICATE-----";
        }
        return (X509Certificate) cf.generateCertificate(
                new ByteArrayInputStream(normalized.getBytes(StandardCharsets.UTF_8)));
    }

    // ---- Native RKP Manufacturer Auto-Match (OID 1.3.6.1.4.1.11129.2.1.30 CBOR map[3] & map[8]) ----

    public static final class RkpInfo {
        public final String manufacturer;
        public final String verifiedBootState;

        public RkpInfo(String manufacturer, String verifiedBootState) {
            this.manufacturer = manufacturer != null ? manufacturer : "";
            this.verifiedBootState = verifiedBootState != null ? verifiedBootState : "";
        }

        public boolean hasManufacturer() {
            return !manufacturer.isEmpty();
        }
    }

    public static String sanitizeManufacturer(String raw) {
        if (raw == null) return "";
        String cleaned = raw.replaceAll("[^A-Za-z0-9._ -]", "").trim();
        if (cleaned.length() > 48) cleaned = cleaned.substring(0, 48).trim();
        return cleaned;
    }

    public static RkpInfo extractRkpInfoFromXml(String xml) {
        KeyboxBundle bundle = parseKeyboxXml(xml);
        return extractRkpInfo(bundle);
    }

    public static RkpInfo extractRkpInfo(KeyboxBundle bundle) {
        if (bundle == null || bundle.isEmpty()) return new RkpInfo("", "");
        List<X509Certificate> certs = new ArrayList<>();
        if (bundle.ec != null && bundle.ec.chain != null) certs.addAll(bundle.ec.chain);
        if (bundle.rsa != null && bundle.rsa.chain != null) certs.addAll(bundle.rsa.chain);
        for (X509Certificate cert : certs) {
            if (cert == null) continue;
            byte[] ext = cert.getExtensionValue(RKP_PROVISIONING_OID);
            if (ext == null || ext.length == 0) continue;
            RkpInfo parsed = parseRkpProvisioningExtension(ext);
            if (parsed != null && parsed.hasManufacturer()) {
                return parsed;
            }
        }
        return new RkpInfo("", "");
    }

    public static RkpInfo parseRkpProvisioningExtension(byte[] extValue) {
        if (extValue == null || extValue.length < 4) return null;
        try {
            byte[] data = unwrapOctetString(extValue);
            if (data.length > 2 && data[0] == 0x04) {
                // Some RKP certificates double-wrap the CBOR payload in an inner OCTET STRING
                byte[] inner = unwrapOctetString(data);
                if (inner.length > 0 && ((inner[0] & 0xE0) == 0xA0)) {
                    data = inner;
                }
            }
            int[] pos = new int[]{0};
            if (pos[0] >= data.length) return null;
            int ib = data[pos[0]++] & 0xFF;
            if ((ib >> 5) != 5) return null; // CBOR major type 5 = map
            long pairs = readCborUint(data, pos, ib & 0x1F);
            if (pairs < 0 || pairs > 1024) return null;
            String mfr = "";
            String vb = "";
            for (long i = 0; i < pairs && pos[0] < data.length; i++) {
                int kib = data[pos[0]++] & 0xFF;
                int kmt = kib >> 5;
                int kai = kib & 0x1F;
                if (kmt == 0) {
                    long key = readCborUint(data, pos, kai);
                    if (key == 3 || key == 8) {
                        if (pos[0] >= data.length) break;
                        int vib = data[pos[0]++] & 0xFF;
                        if ((vib >> 5) == 3) {
                            long vlen = readCborUint(data, pos, vib & 0x1F);
                            if (vlen < 0 || pos[0] + vlen > data.length) break;
                            String s = new String(data, pos[0], (int) vlen, StandardCharsets.UTF_8);
                            pos[0] += (int) vlen;
                            if (key == 3) mfr = sanitizeManufacturer(s);
                            else vb = sanitizeManufacturer(s);
                        } else {
                            pos[0]--;
                            if (!skipCborItem(data, pos, 0)) break;
                        }
                    } else {
                        if (!skipCborItem(data, pos, 0)) break;
                    }
                } else {
                    pos[0]--;
                    if (!skipCborItem(data, pos, 0)) break;
                    if (!skipCborItem(data, pos, 0)) break;
                }
            }
            return new RkpInfo(mfr, vb);
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static long readCborUint(byte[] data, int[] pos, int ai) {
        if (ai < 24) return ai;
        int n;
        if (ai == 24) n = 1;
        else if (ai == 25) n = 2;
        else if (ai == 26) n = 4;
        else if (ai == 27) n = 8;
        else return -1;
        if (pos[0] + n > data.length) return -1;
        long val = 0;
        for (int i = 0; i < n; i++) {
            val = (val << 8) | (data[pos[0]++] & 0xFFL);
        }
        return val;
    }

    private static boolean skipCborItem(byte[] data, int[] pos, int depth) {
        if (depth > 16 || pos[0] >= data.length) return false;
        int ib = data[pos[0]++] & 0xFF;
        int mt = ib >> 5;
        int ai = ib & 0x1F;
        if (mt == 0 || mt == 1) return readCborUint(data, pos, ai) >= 0;
        if (mt == 2 || mt == 3) {
            long len = readCborUint(data, pos, ai);
            if (len < 0 || pos[0] + len > data.length) return false;
            pos[0] += (int) len;
            return true;
        }
        if (mt == 4) {
            long len = readCborUint(data, pos, ai);
            if (len < 0 || len > 4096) return false;
            for (long i = 0; i < len; i++) {
                if (!skipCborItem(data, pos, depth + 1)) return false;
            }
            return true;
        }
        if (mt == 5) {
            long len = readCborUint(data, pos, ai);
            if (len < 0 || len > 4096) return false;
            for (long i = 0; i < len; i++) {
                if (!skipCborItem(data, pos, depth + 1)) return false;
                if (!skipCborItem(data, pos, depth + 1)) return false;
            }
            return true;
        }
        if (mt == 6) {
            if (readCborUint(data, pos, ai) < 0) return false;
            return skipCborItem(data, pos, depth + 1);
        }
        if (mt == 7) {
            if (ai < 24) return true;
            int n = (ai == 24) ? 1 : (ai == 25) ? 2 : (ai == 26) ? 4 : (ai == 27) ? 8 : -1;
            if (n < 0 || pos[0] + n > data.length) return false;
            pos[0] += n;
            return true;
        }
        return false;
    }

    public static String resolveEffectiveRkpManufacturer(ContentResolver cr) {
        if (cr == null) return "";
        String manual = sanitizeManufacturer(getGlobalString(cr, KEY_RKP_MFR_MANUAL));
        if (!manual.isEmpty()) return manual;
        RkpInfo info = extractRkpInfo(loadKeybox(cr));
        return info.manufacturer;
    }

    private static boolean shouldApplyRkpManufacturer(ContentResolver cr, String pkg, String procName) {
        if (pkg == null || pkg.isEmpty()) return false;
        // Never touch Settings, SystemUI, Cameras, Attestation Verifiers, or Root Managers
        if ("com.android.settings".equals(pkg)
                || "com.android.systemui".equals(pkg)
                || "android".equals(pkg)
                || "io.github.vvb2060.keyattestation".equals(pkg)
                || "com.lingqing.trustattestor".equals(pkg)
                || "com.android.camera".equals(pkg)
                || "com.android.camera2".equals(pkg)
                || "com.sec.android.app.camera".equals(pkg)
                || "com.oneplus.camera".equals(pkg)
                || "com.oplus.camera".equals(pkg)
                || "com.huawei.camera".equals(pkg)
                || "com.google.android.GoogleCamera".equals(pkg)
                || "me.weishu.kernelsu".equals(pkg)
                || "com.rifsxd.ksunext".equals(pkg)
                || "com.sukisu.nova".equals(pkg)
                || "com.sukisu.ultra".equals(pkg)
                || "com.resukisu.resukisu".equals(pkg)
                || "org.bakasu.bakasu".equals(pkg)
                || "me.bmax.apatch".equals(pkg)
                || "com.topjohnwu.magisk".equals(pkg)
                || "io.github.huskydg.magisk".equals(pkg)
                || "com.dergoogler.mmrl".equals(pkg)
                || "com.dergoogler.mmrl.wx".equals(pkg)
                || "io.github.a13e300.ksuwebui".equals(pkg)) {
            return false;
        }
        // Always cover Duck Detector + Google Play core packages when RKP Matcher is enabled
        if ("com.eltavine.duckdetector".equals(pkg)
                || "com.google.android.gms".equals(pkg)
                || "com.google.android.gsf".equals(pkg)
                || "com.android.vending".equals(pkg)) {
            return true;
        }
        // Also cover any package targeted by AlwaysStrong (autoTarget or user Target Apps list)
        return isKeyboxTargetPackage(cr, pkg);
    }

    private static void applyRkpManufacturerToProcess(String mfr) {
        setBuildField("MANUFACTURER", mfr);
        // Set Build.MANUFACTURER_FOR_ATTESTATION if present on this Android build
        setBuildField("MANUFACTURER_FOR_ATTESTATION", mfr);

        Map<String, String> props = new HashMap<>();
        props.put("ro.product.manufacturer", mfr);
        props.put("ro.product.manufacturer_for_attestation", mfr);
        props.put("ro.product.system.manufacturer", mfr);
        props.put("ro.product.vendor.manufacturer", mfr);

        sProcessPropOverrides = props;
        sProcessPropsActive = true;
        try {
            String[] kArr = new String[props.size()];
            String[] vArr = new String[props.size()];
            int idx = 0;
            for (Map.Entry<String, String> e : props.entrySet()) {
                kArr[idx] = e.getKey();
                vArr[idx] = e.getValue();
                idx++;
            }
            SystemProperties.setProcessNativeProps(kArr, vArr);
        } catch (Throwable t) {
            Log.w(TAG, "Failed to push native RKP manufacturer props", t);
        }
    }
}
