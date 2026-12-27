package com.android.stealthprofiles;

import android.content.Context;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.util.HashMap;
import java.util.Map;

public final class ProfileBridge {
    private static final Object LOCK = new Object();

    public static final class AppSummary {
        public final String activeProfile;
        public final String model;
        public final String preset;
        public final int profileCount;

        public AppSummary(String activeProfile, String model, String preset, int profileCount) {
            this.activeProfile = activeProfile;
            this.model = model;
            this.preset = preset;
            this.profileCount = profileCount;
        }
    }

    public static String exec(Context ctx, String cmd) {
        synchronized (LOCK) {
            try {
                File ipcDir = new File(ctx.getFilesDir(), "ipc");
                if (!ipcDir.exists() && !ipcDir.mkdirs()) {
                    return "ERR:Cannot create IPC directory";
                }
                File reqTmp = new File(ipcDir, ".req.tmp");
                File req = new File(ipcDir, ".req");
                File res = new File(ipcDir, ".res");
                if (res.exists()) res.delete();
                if (reqTmp.exists()) reqTmp.delete();

                String reqId = "REQ_" + System.nanoTime();
                FileOutputStream fos = new FileOutputStream(reqTmp);
                try {
                    fos.write((reqId + " " + cmd + "\n").getBytes("UTF-8"));
                    fos.flush();
                } finally {
                    fos.close();
                }
                if (!reqTmp.renameTo(req)) {
                    return "ERR:Failed to queue IPC request";
                }

                // Wait up to 30 seconds (600 x 50ms) for sys_cfg_sync response (covers large backup/restore tarballs)
                for (int i = 0; i < 600; i++) {
                    Thread.sleep(50);
                    if (res.exists() && res.length() > 0) {
                        String raw = readFile(res);
                        if (raw.startsWith("REQ_ID=" + reqId + "\n")) {
                            res.delete();
                            return raw.substring(("REQ_ID=" + reqId + "\n").length()).trim();
                        }
                    }
                }
                return "ERR:Daemon sys_cfg_sync timeout (no response in 30s)";
            } catch (Throwable t) {
                return "ERR:" + t.getMessage();
            }
        }
    }

    public static Map<String, String> parseKv(String raw) {
        Map<String, String> m = new HashMap<String, String>();
        if (raw == null) return m;
        for (String line : raw.split("\n")) {
            line = line.trim();
            int eq = line.indexOf('=');
            if (eq > 0) {
                m.put(line.substring(0, eq).trim(), line.substring(eq + 1).trim());
            }
        }
        return m;
    }

    public static Map<String, AppSummary> parseSummary(String raw) {
        Map<String, AppSummary> map = new HashMap<String, AppSummary>();
        if (raw == null || raw.startsWith("ERR:")) return map;
        for (String line : raw.split("\n")) {
            line = line.trim();
            if (line.isEmpty() || "LIST_END".equals(line)) continue;
            String[] parts = line.split("\\|");
            if (parts.length >= 5) {
                int cnt = 1;
                try { cnt = Integer.parseInt(parts[4].trim()); } catch (Throwable ignored) {}
                map.put(parts[0].trim(), new AppSummary(parts[1].trim(), parts[2].trim(), parts[3].trim(), cnt));
            }
        }
        return map;
    }

    private static String readFile(File f) {
        StringBuilder sb = new StringBuilder();
        try {
            BufferedReader br = new BufferedReader(new FileReader(f));
            try {
                String line;
                while ((line = br.readLine()) != null) sb.append(line).append('\n');
            } finally {
                br.close();
            }
        } catch (Throwable ignored) {}
        return sb.toString();
    }
}
