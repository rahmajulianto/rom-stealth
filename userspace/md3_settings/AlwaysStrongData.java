package com.android.settings.stealth;

import android.app.ActivityManager;
import android.content.ContentResolver;
import android.content.Context;
import android.content.pm.IPackageDataObserver;
import android.os.Build;
import android.os.RomStealth;
import android.provider.Settings;
import android.util.Base64;

import com.android.internal.util.custom.AlwaysStrongEngine;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Date;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TimeZone;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Data, network, import/normalization, and cryptographic verification layer
 * mirroring AlwaysStrong (evoker.qzz.io + get_the_canary_miner + pif.json/pif.prop/keybox.xml).
 * Zero default fallbacks: every switch defaults to OFF (0) unless enabled by user action.
 */
final class AlwaysStrongData {
    static final String KEY_CUSTOM_KEYBOX = "always_strong_custom_keybox";
    static final String KEY_KEYBOX_NAME = "always_strong_keybox_name";
    static final String KEY_CUSTOM_PIF = "always_strong_custom_pif";
    static final String KEY_PIF_NAME = "always_strong_pif_name";

    static final String EVOKER_BASE = "https://evoker.qzz.io/";
    static final String EVOKER_DEFAULT_KEY = EVOKER_BASE + "key";
    static final String EVOKER_KEYS_INDEX = EVOKER_BASE + "keys.json";

    private static final String CANARY_API =
            "https://api.github.com/repos/Vagelis1608/get_the_canary_miner/contents/devices";
    private static final String CANARY_RAW =
            "https://raw.githubusercontent.com/Vagelis1608/get_the_canary_miner/main/devices/";
    private static final String CANARY_CDN =
            "https://cdn.jsdelivr.net/gh/Vagelis1608/get_the_canary_miner@main/devices/";

    static final Map<String, String> BETA_MODELS = new LinkedHashMap<>();
    static final List<String> BETA_RECOMMENDED = Arrays.asList("bluejay", "cubs", "tangorpro");

    static {
        BETA_MODELS.put("bluejay", "Pixel 6a");
        BETA_MODELS.put("cubs", "Pixel 11");
        BETA_MODELS.put("tangorpro", "Pixel Tablet");
        BETA_MODELS.put("akita", "Pixel 8a");
        BETA_MODELS.put("blazer", "Pixel 10 Pro");
        BETA_MODELS.put("caiman", "Pixel 9 Pro");
        BETA_MODELS.put("cheetah", "Pixel 7 Pro");
        BETA_MODELS.put("comet", "Pixel 9 Pro Fold");
        BETA_MODELS.put("felix", "Pixel Fold");
        BETA_MODELS.put("frankel", "Pixel 10");
        BETA_MODELS.put("grizzly", "Pixel 11 Pro");
        BETA_MODELS.put("husky", "Pixel 8 Pro");
        BETA_MODELS.put("kodiak", "Pixel 11 Pro XL");
        BETA_MODELS.put("komodo", "Pixel 9 Pro XL");
        BETA_MODELS.put("lynx", "Pixel 7a");
        BETA_MODELS.put("mustang", "Pixel 10 Pro XL");
        BETA_MODELS.put("oriole", "Pixel 6");
        BETA_MODELS.put("panther", "Pixel 7");
        BETA_MODELS.put("rango", "Pixel 10 Pro Fold");
        BETA_MODELS.put("raven", "Pixel 6 Pro");
        BETA_MODELS.put("shiba", "Pixel 8");
        BETA_MODELS.put("stallion", "Pixel 10a");
        BETA_MODELS.put("tegu", "Pixel 9a");
        BETA_MODELS.put("tokay", "Pixel 9");
        BETA_MODELS.put("yogi", "Pixel 11 Pro Fold");
    }

    static final class EvokerKeyEntry {
        final String filename;
        final String file;
        final String manufacturer;
        final String status;
        final String expiresAt;
        final boolean crlRevoked;
        final String sha256Xml;
        final int xmlBytes;

        EvokerKeyEntry(String filename, String file, String manufacturer, String status,
                String expiresAt, boolean crlRevoked, String sha256Xml, int xmlBytes) {
            this.filename = filename;
            this.file = file;
            this.manufacturer = manufacturer;
            this.status = status;
            this.expiresAt = expiresAt;
            this.crlRevoked = crlRevoked;
            this.sha256Xml = sha256Xml;
            this.xmlBytes = xmlBytes;
        }

        boolean isUsable() {
            return ("strong".equalsIgnoreCase(status) || "valid".equalsIgnoreCase(status)) && !crlRevoked;
        }

        String displayName() {
            return filename.replaceAll("(?i)\\.xml$", "");
        }
    }

    private AlwaysStrongData() {}

    static boolean getBool(ContentResolver cr, String key) {
        return Settings.Global.getInt(cr, key, 0) == 1;
    }

    static void setBool(ContentResolver cr, String key, boolean on) {
        Settings.Global.putInt(cr, key, on ? 1 : 0);
    }

    static String getStr(ContentResolver cr, String key) {
        String s = Settings.Global.getString(cr, key);
        return s != null ? s : "";
    }

    static String shortPifLabel(ContentResolver cr) {
        String raw = getStr(cr, AlwaysStrongEngine.KEY_PIF_PROP);
        if (raw.trim().isEmpty()) return null;
        Map<String, String> m = AlwaysStrongEngine.parseProp(raw);
        if (m.isEmpty()) return null;
        String model = m.getOrDefault("MODEL", "Custom PIF");
        String patch = m.get("SECURITY_PATCH");
        return (patch != null && !patch.isEmpty()) ? (model + " (" + patch + ")") : model;
    }

    static String detailedPifLabel(ContentResolver cr) {
        String raw = getStr(cr, AlwaysStrongEngine.KEY_PIF_PROP);
        if (raw.trim().isEmpty()) return null;
        Map<String, String> m = AlwaysStrongEngine.parseProp(raw);
        if (m.isEmpty()) return null;
        String model = m.getOrDefault("MODEL", "Custom PIF");
        String id = m.getOrDefault("ID", "");
        String patch = m.getOrDefault("SECURITY_PATCH", "");
        StringBuilder sb = new StringBuilder(model);
        if (!id.isEmpty()) sb.append(" · ").append(id);
        if (!patch.isEmpty()) sb.append(" · ").append(patch);
        return sb.toString();
    }

    static String activePifModel(ContentResolver cr) {
        String raw = getStr(cr, AlwaysStrongEngine.KEY_PIF_PROP);
        if (raw.trim().isEmpty()) return null;
        Map<String, String> m = AlwaysStrongEngine.parseProp(raw);
        if (m.isEmpty()) return null;
        return m.get("MODEL");
    }

    static String activeBetaCodename(ContentResolver cr) {
        String fn = getStr(cr, KEY_PIF_NAME);
        if (fn.endsWith(".pif.prop")) {
            return fn.substring(0, fn.length() - ".pif.prop".length());
        }
        String model = activePifModel(cr);
        if (model == null) return "";
        String norm = model.toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9]+", "").replaceFirst("^google", "");
        for (Map.Entry<String, String> e : BETA_MODELS.entrySet()) {
            String mn = e.getValue().toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9]+", "");
            if (mn.equals(norm)) return e.getKey();
        }
        return "";
    }

    private static String sCachedKeyboxXml = null;
    private static AlwaysStrongEngine.KeyboxBundle sCachedKeyboxBundle = null;
    private static String sCachedKeyboxShaXml = null;
    private static String sCachedKeyboxSha = null;

    private static synchronized AlwaysStrongEngine.KeyboxBundle getCachedKeybox(String xml) {
        if (xml == null) xml = "";
        if (xml.equals(sCachedKeyboxXml) && sCachedKeyboxBundle != null) {
            return sCachedKeyboxBundle;
        }
        AlwaysStrongEngine.KeyboxBundle kb = AlwaysStrongEngine.parseKeyboxXml(xml);
        sCachedKeyboxXml = xml;
        sCachedKeyboxBundle = kb;
        return kb;
    }

    static String shortKeyboxLabel(ContentResolver cr) {
        String xml = getStr(cr, AlwaysStrongEngine.KEY_KEYBOX_XML);
        AlwaysStrongEngine.KeyboxBundle kb = getCachedKeybox(xml);
        if (kb.isEmpty()) return null;
        if (kb.ec != null && kb.rsa != null) return "EC+RSA";
        return kb.ec != null ? ("EC " + kb.ec.chain.size() + " certs") : ("RSA " + kb.rsa.chain.size() + " certs");
    }

    static String detailedKeyboxLabel(ContentResolver cr) {
        String xml = getStr(cr, AlwaysStrongEngine.KEY_KEYBOX_XML);
        AlwaysStrongEngine.KeyboxBundle kb = getCachedKeybox(xml);
        return kb.isEmpty() ? null : kb.summary();
    }

    static synchronized String currentKeyboxSha256(ContentResolver cr) {
        String xml = getStr(cr, AlwaysStrongEngine.KEY_KEYBOX_XML);
        if (xml.trim().isEmpty()) return "";
        if (xml.equals(sCachedKeyboxShaXml) && sCachedKeyboxSha != null) {
            return sCachedKeyboxSha;
        }
        String sha = sha256Hex(xml.getBytes(StandardCharsets.UTF_8));
        sCachedKeyboxShaXml = xml;
        sCachedKeyboxSha = sha;
        return sha;
    }

    /**
     * Converts pif.json (flat JSON) OR pif.prop (Build Fields or finished ro.build.fingerprint)
     * into normalized KEY=VALUE lines matching AlwaysStrong/module/import_pif.sh.
     */
    static String normalizePifInput(String raw) throws Exception {
        if (raw == null) throw new IllegalArgumentException("Empty input");
        String trimmed = raw.trim();
        if (trimmed.isEmpty()) throw new IllegalArgumentException("Empty input");

        Map<String, String> kv = new LinkedHashMap<>();
        if (trimmed.startsWith("{")) {
            JSONObject obj = new JSONObject(trimmed);
            Iterator<String> keys = obj.keys();
            while (keys.hasNext()) {
                String k = keys.next();
                if (k == null || obj.isNull(k)) continue;
                Object val = obj.get(k);
                kv.put(k.trim(), String.valueOf(val).trim());
            }
        } else {
            String[] lines = trimmed.split("\\r?\\n");
            for (String line : lines) {
                String l = line.trim();
                if (l.isEmpty() || l.startsWith("#")) continue;
                int eq = l.indexOf('=');
                if (eq <= 0) continue;
                String k = l.substring(0, eq).trim();
                String v = l.substring(eq + 1).trim();
                if (v.length() >= 2 && v.startsWith("\"") && v.endsWith("\"")) {
                    v = v.substring(1, v.length() - 1);
                }
                if (!k.isEmpty()) kv.put(k, v);
            }
        }

        // Support finished custom.pif.prop containing ro.build.fingerprint without FINGERPRINT
        String fp = kv.get("FINGERPRINT");
        if (fp == null || fp.isEmpty()) {
            fp = kv.get("ro.build.fingerprint");
            if (fp == null || fp.isEmpty()) {
                throw new IllegalArgumentException("No FINGERPRINT or ro.build.fingerprint found");
            }
            kv.put("FINGERPRINT", fp);
        }

        // Fill missing build fields from ro.* or fingerprint parts (brand/product/device:release/id/inc:type/tags)
        String[] parts = fp.split("[/:]");
        fillIfMissing(kv, "BRAND", kv.get("ro.product.brand"), parts.length > 0 ? parts[0] : "");
        fillIfMissing(kv, "PRODUCT", kv.get("ro.product.name"), parts.length > 1 ? parts[1] : "");
        fillIfMissing(kv, "DEVICE", kv.get("ro.product.device"), parts.length > 2 ? parts[2] : "");
        fillIfMissing(kv, "RELEASE", kv.get("ro.build.version.release"), parts.length > 3 ? parts[3] : "");
        fillIfMissing(kv, "ID", kv.get("ro.build.id"), parts.length > 4 ? parts[4] : "");
        fillIfMissing(kv, "INCREMENTAL", kv.get("ro.build.version.incremental"), parts.length > 5 ? parts[5] : "");
        fillIfMissing(kv, "TYPE", kv.get("ro.build.type"), parts.length > 6 ? parts[6] : "");
        fillIfMissing(kv, "TAGS", kv.get("ro.build.tags"), parts.length > 7 ? parts[7] : "");
        fillIfMissing(kv, "MODEL", kv.get("ro.product.model"), "");
        fillIfMissing(kv, "MANUFACTURER", kv.get("ro.product.manufacturer"),
                "google".equalsIgnoreCase(kv.get("BRAND")) ? "Google" : "");
        fillIfMissing(kv, "SECURITY_PATCH", kv.get("ro.build.version.security_patch"), "");
        fillIfMissing(kv, "DEVICE_INITIAL_SDK_INT", kv.get("ro.product.first_api_level"),
                kv.get("ro.board.first_api_level"));

        StringBuilder out = new StringBuilder();
        for (Map.Entry<String, String> e : kv.entrySet()) {
            if (e.getValue() != null && !e.getValue().isEmpty()) {
                out.append(e.getKey()).append('=').append(e.getValue()).append('\n');
            }
        }
        return out.toString().trim();
    }

    private static void fillIfMissing(Map<String, String> kv, String key, String roVal, String fbVal) {
        String cur = kv.get(key);
        if (cur != null && !cur.isEmpty()) return;
        if (roVal != null && !roVal.isEmpty()) {
            kv.put(key, roVal);
        } else if (fbVal != null && !fbVal.isEmpty()) {
            kv.put(key, fbVal);
        }
    }

    static String fetchCanaryPif(String codename) throws Exception {
        String safe = codename.replaceAll("[^A-Za-z0-9_]", "");
        if (safe.isEmpty()) throw new IllegalArgumentException("Invalid device codename");
        String[] urls = new String[]{
                CANARY_RAW + safe + ".pif.prop",
                CANARY_CDN + safe + ".pif.prop"
        };
        Throwable lastErr = null;
        for (String u : urls) {
            try {
                String body = httpGetString(u);
                if (body != null && body.contains("FINGERPRINT=")) {
                    return normalizePifInput(body);
                }
            } catch (Throwable t) {
                lastErr = t;
            }
        }
        throw new IllegalStateException(lastErr != null ? lastErr.getMessage() : "No valid PIF returned");
    }

    static List<String> fetchBetaDeviceList() {
        try {
            String json = httpGetString(CANARY_API);
            List<String> found = new ArrayList<>();
            Matcher m = Pattern.compile("\"name\"\\s*:\\s*\"([A-Za-z0-9_]+)\\.pif\\.prop\"").matcher(json);
            while (m.find()) {
                String code = m.group(1);
                if (!found.contains(code)) found.add(code);
            }
            if (!found.isEmpty()) return sortBetaCodes(found);
        } catch (Throwable ignored) {}
        return sortBetaCodes(new ArrayList<>(BETA_MODELS.keySet()));
    }

    private static List<String> sortBetaCodes(List<String> codes) {
        Collections.sort(codes, (a, b) -> {
            int ra = BETA_RECOMMENDED.contains(a) ? 0 : 1;
            int rb = BETA_RECOMMENDED.contains(b) ? 0 : 1;
            if (ra != rb) return Integer.compare(ra, rb);
            String na = BETA_MODELS.getOrDefault(a, a);
            String nb = BETA_MODELS.getOrDefault(b, b);
            return na.compareToIgnoreCase(nb);
        });
        return codes;
    }

    static String fetchDefaultKeybox() throws Exception {
        String b64 = httpGetString(EVOKER_DEFAULT_KEY);
        byte[] decoded = Base64.decode(b64.trim(), Base64.DEFAULT);
        String xml = new String(decoded, StandardCharsets.UTF_8).trim();
        AlwaysStrongEngine.KeyboxBundle kb = AlwaysStrongEngine.parseKeyboxXml(xml);
        if (kb.isEmpty()) throw new IllegalStateException("Keybox crypto validation failed");
        return xml;
    }

    static List<EvokerKeyEntry> fetchEvokerKeysIndex() throws Exception {
        String body = httpGetString(EVOKER_KEYS_INDEX);
        JSONArray arr = new JSONArray(body.trim());
        List<EvokerKeyEntry> out = new ArrayList<>();
        for (int i = 0; i < arr.length(); i++) {
            JSONObject o = arr.optJSONObject(i);
            if (o == null) continue;
            String fn = o.optString("filename", "").trim();
            String file = o.optString("file", "").trim();
            if (fn.isEmpty() || !file.matches("^keys/[A-Za-z0-9._-]+\\.xml$")) continue;
            out.add(new EvokerKeyEntry(
                    fn,
                    file,
                    o.optString("manufacturer", "").trim(),
                    o.optString("status", "").trim(),
                    o.optString("expires_at", "").trim(),
                    o.optBoolean("crl_revoked", false),
                    o.optString("sha256_xml", "").trim().toLowerCase(Locale.US),
                    o.optInt("xml_bytes", 0)
            ));
        }
        return out;
    }

    static String downloadAndVerifyEvokerKey(EvokerKeyEntry entry) throws Exception {
        if (entry == null || !entry.file.matches("^keys/[A-Za-z0-9._-]+\\.xml$")) {
            throw new IllegalArgumentException("Invalid key entry");
        }
        byte[] data = httpGetBytes(EVOKER_BASE + entry.file, 512 * 1024);
        if (entry.xmlBytes > 0 && data.length != entry.xmlBytes) {
            throw new IllegalStateException("Size mismatch (" + data.length + " vs " + entry.xmlBytes + ")");
        }
        if (entry.sha256Xml != null && entry.sha256Xml.length() == 64) {
            String got = sha256Hex(data);
            if (!entry.sha256Xml.equalsIgnoreCase(got)) {
                throw new IllegalStateException("SHA-256 checksum mismatch");
            }
        }
        String xml = new String(data, StandardCharsets.UTF_8).trim();
        AlwaysStrongEngine.KeyboxBundle kb = AlwaysStrongEngine.parseKeyboxXml(xml);
        if (kb.isEmpty()) {
            throw new IllegalStateException("Keybox XML failed cryptographic parse");
        }
        return xml;
    }

    static String readFileText(File f, int maxBytes) throws Exception {
        if (f == null || !f.isFile() || !f.canRead()) {
            throw new IllegalArgumentException("File cannot be read");
        }
        long len = f.length();
        if (len <= 0) throw new IllegalArgumentException("File is empty");
        if (len > maxBytes) throw new IllegalArgumentException("File too large (> " + (maxBytes / 1024) + " KB)");
        ByteArrayOutputStream bos = new ByteArrayOutputStream((int) len);
        try (FileInputStream fis = new FileInputStream(f)) {
            byte[] buf = new byte[4096];
            int r;
            while ((r = fis.read(buf)) != -1) {
                bos.write(buf, 0, r);
            }
        }
        return new String(bos.toByteArray(), StandardCharsets.UTF_8);
    }

    static String exportDiagnostics(Context ctx) throws Exception {
        ContentResolver cr = ctx.getContentResolver();
        StringBuilder sb = new StringBuilder();
        SimpleDateFormat df = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss 'UTC'", Locale.US);
        df.setTimeZone(TimeZone.getTimeZone("UTC"));
        sb.append("AlwaysStrong Native Diagnostics\n");
        sb.append("Generated: ").append(df.format(new Date())).append('\n');
        sb.append("Device: ").append(Build.MANUFACTURER).append(' ').append(Build.MODEL)
                .append(" (").append(Build.DEVICE).append(", Android ").append(Build.VERSION.RELEASE)
                .append(" / SDK ").append(Build.VERSION.SDK_INT).append(")\n\n");
        sb.append("[Switches]\n");
        sb.append("enabled=").append(getBool(cr, AlwaysStrongEngine.KEY_ENABLED)).append('\n');
        sb.append("spoofBuild=").append(getBool(cr, AlwaysStrongEngine.KEY_PIF_ENABLED)).append('\n');
        sb.append("spoofProps=").append(getBool(cr, AlwaysStrongEngine.KEY_SPOOF_PROPS)).append('\n');
        sb.append("spoofKeybox=").append(getBool(cr, AlwaysStrongEngine.KEY_KEYBOX_ENABLED)).append('\n');
        sb.append("spoofProvider=").append(getBool(cr, AlwaysStrongEngine.KEY_SPOOF_PROVIDER)).append('\n');
        sb.append("spoofVendingFinger=").append(getBool(cr, AlwaysStrongEngine.KEY_SPOOF_VENDING)).append('\n');
        sb.append("spoofSignature=").append(getBool(cr, AlwaysStrongEngine.KEY_SPOOF_SIGNATURE)).append('\n');
        sb.append("spoofVendingSdk=").append(getBool(cr, AlwaysStrongEngine.KEY_SPOOF_VENDING_SDK)).append('\n');
        sb.append("blockRomSpoof=").append(getBool(cr, AlwaysStrongEngine.KEY_BLOCK_ROM_SPOOF)).append('\n');
        sb.append("cleanRomTraces=").append(getBool(cr, AlwaysStrongEngine.KEY_CLEAN_ROM_TRACES)).append('\n');
        sb.append("hideRomIdentity=").append(getBool(cr, AlwaysStrongEngine.KEY_HIDE_ROM_IDENTITY)).append('\n');
        sb.append("rkpMfrEnabled=").append(getBool(cr, AlwaysStrongEngine.KEY_RKP_MFR_ENABLED)).append('\n');
        sb.append("rkpMfrManual=").append(getStr(cr, AlwaysStrongEngine.KEY_RKP_MFR_MANUAL)).append('\n');
        sb.append("rkpMfrEffective=").append(AlwaysStrongEngine.resolveEffectiveRkpManufacturer(cr)).append('\n');
        sb.append("autoTarget=").append(getBool(cr, AlwaysStrongEngine.KEY_AUTO_TARGET)).append('\n');
        sb.append("customKeybox=").append(getBool(cr, KEY_CUSTOM_KEYBOX)).append('\n');
        sb.append("customPif=").append(getBool(cr, KEY_CUSTOM_PIF)).append("\n\n");
        sb.append("[Fingerprint]\n");
        String pif = detailedPifLabel(cr);
        sb.append("active=").append(pif != null ? pif : "empty").append('\n');
        sb.append("sourceName=").append(getStr(cr, KEY_PIF_NAME)).append("\n\n");
        sb.append("[Keybox]\n");
        String kb = detailedKeyboxLabel(cr);
        sb.append("summary=").append(kb != null ? kb : "empty").append('\n');
        sb.append("name=").append(getStr(cr, KEY_KEYBOX_NAME)).append('\n');
        String sha = currentKeyboxSha256(cr);
        sb.append("sha256=").append(sha.isEmpty() ? "none" : sha).append("\n\n");
        Set<String> extra = RomStealth.parseSet(getStr(cr, AlwaysStrongEngine.KEY_TARGET_APPS));
        sb.append("[Target Apps]\n");
        sb.append("extraCount=").append(extra.size()).append('\n');
        for (String pkg : extra) sb.append(" - ").append(pkg).append('\n');

        File dir = new File("/storage/emulated/0/Download");
        if (!dir.exists()) dir.mkdirs();
        File out = new File(dir, "AlwaysStrong-diag.txt");
        try (FileOutputStream fos = new FileOutputStream(out)) {
            fos.write(sb.toString().getBytes(StandardCharsets.UTF_8));
        }
        return out.getAbsolutePath();
    }

    static void restartPlayIntegrityStack(Context ctx, boolean clearVendingData) {
        try {
            ActivityManager am = (ActivityManager) ctx.getSystemService(Context.ACTIVITY_SERVICE);
            if (am != null) {
                if (clearVendingData) {
                    am.clearApplicationUserData("com.android.vending", new IPackageDataObserver.Stub() {
                        @Override
                        public void onRemoveCompleted(String packageName, boolean succeeded) {}
                    });
                }
                am.forceStopPackage("com.android.vending");
                am.forceStopPackage("com.google.android.gms");
                am.forceStopPackage("com.eltavine.duckdetector");
            }
        } catch (Throwable ignored) {}
    }

    static AlwaysStrongEngine.RkpInfo activeRkpInfo(ContentResolver cr) {
        String xml = getStr(cr, AlwaysStrongEngine.KEY_KEYBOX_XML);
        if (xml.trim().isEmpty()) return new AlwaysStrongEngine.RkpInfo("", "");
        return AlwaysStrongEngine.extractRkpInfoFromXml(xml);
    }

    static String sha256Hex(byte[] data) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] dig = md.digest(data);
            StringBuilder sb = new StringBuilder(dig.length * 2);
            for (byte b : dig) sb.append(String.format(Locale.US, "%02x", b & 0xFF));
            return sb.toString();
        } catch (Throwable t) {
            return "";
        }
    }

    private static String httpGetString(String urlStr) throws Exception {
        byte[] bytes = httpGetBytes(urlStr, 2 * 1024 * 1024);
        return new String(bytes, StandardCharsets.UTF_8);
    }

    private static byte[] httpGetBytes(String urlStr, int maxBytes) throws Exception {
        HttpURLConnection conn = (HttpURLConnection) new URL(urlStr).openConnection();
        conn.setConnectTimeout(12000);
        conn.setReadTimeout(18000);
        conn.setInstanceFollowRedirects(true);
        conn.setRequestProperty("User-Agent", "AlwaysStrong-Native/3.0");
        int code = conn.getResponseCode();
        if (code < 200 || code >= 300) {
            conn.disconnect();
            throw new IllegalStateException("HTTP " + code);
        }
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        try (InputStream is = conn.getInputStream()) {
            byte[] buf = new byte[8192];
            int total = 0;
            int r;
            while ((r = is.read(buf)) != -1) {
                total += r;
                if (total > maxBytes) throw new IllegalStateException("Response exceeds limit");
                bos.write(buf, 0, r);
            }
        } finally {
            conn.disconnect();
        }
        return bos.toByteArray();
    }
}
