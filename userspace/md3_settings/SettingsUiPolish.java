package com.android.settings.stealth;

import android.app.Activity;
import android.content.Context;
import android.content.res.Configuration;
import android.content.res.Resources;
import android.graphics.drawable.ColorDrawable;
import android.os.Build;
import android.os.SystemProperties;
import android.util.TypedValue;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.widget.TextView;
import android.widget.Toolbar;

import androidx.preference.PreferenceViewHolder;

/**
 * Eliminates Activity transition white/translucent flashes and compacts MD3 spacing
 * consistently across Settings Homepage, About Phone, System, and all subpages.
 */
public final class SettingsUiPolish {
    private static final int DARK_BG = 0xFF130B0C;
    private static final int LIGHT_BG = 0xFFFDF8F6;

    private SettingsUiPolish() {}

    private static boolean isDark(Context ctx) {
        if (ctx == null) return true;
        int mode = ctx.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK;
        return mode == Configuration.UI_MODE_NIGHT_YES;
    }

    private static int surfaceBg(Context ctx) {
        return isDark(ctx) ? DARK_BG : LIGHT_BG;
    }

    private static int dp(Context ctx, int d) {
        return Math.round(TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, d, ctx.getResources().getDisplayMetrics()));
    }

    private static View findByName(Activity act, String idName) {
        if (act == null) return null;
        int id = act.getResources().getIdentifier(idName, "id", act.getPackageName());
        return id != 0 ? act.findViewById(id) : null;
    }

    private static void applyWindowSurface(Activity act) {
        if (act == null) return;
        final int bg = surfaceBg(act);
        try {
            Window w = act.getWindow();
            if (w != null) {
                w.setBackgroundDrawable(new ColorDrawable(bg));
                w.setStatusBarColor(bg);
                w.setNavigationBarColor(bg);
            }
        } catch (Throwable ignored) {}
    }

    public static void applyHomepage(Activity act) {
        if (act == null) return;
        applyWindowSurface(act);
        final int bg = surfaceBg(act);
        try {
            View root = findByName(act, "settings_homepage_container");
            if (root != null) root.setBackgroundColor(bg);

            // Disable LayoutTransition on main_content to prevent card list blinking on resume
            View mainContent = findByName(act, "main_content");
            if (mainContent instanceof ViewGroup) {
                ((ViewGroup) mainContent).setLayoutTransition(null);
            }

            // Compact top quick-access cards (About phone & System)
            for (String cardId : new String[]{"nad_card_about", "nad_card_system"}) {
                View card = findByName(act, cardId);
                if (card != null) {
                    card.setMinimumHeight(dp(act, 52));
                    card.setPadding(dp(act, 16), dp(act, 11), dp(act, 14), dp(act, 11));
                }
            }
        } catch (Throwable ignored) {}
    }

    public static void applySubpage(Activity act) {
        if (act == null) return;
        applyWindowSurface(act);
        final int bg = surfaceBg(act);
        try {
            // Unify header and parent background with window surface (zero two-tone flash)
            View cp = findByName(act, "content_parent");
            if (cp != null) cp.setBackgroundColor(bg);

            View hdr = findByName(act, "nad58_header_wrap");
            if (hdr != null) hdr.setBackgroundColor(bg);

            View tb = findByName(act, "action_bar");
            if (tb instanceof Toolbar) {
                ViewGroup.LayoutParams lp = tb.getLayoutParams();
                if (lp != null) {
                    lp.height = dp(act, 48);
                    tb.setLayoutParams(lp);
                }
            }

            View titleView = findByName(act, "nad58_page_title");
            if (titleView instanceof TextView) {
                TextView tv = (TextView) titleView;
                tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 24f);
                tv.setPadding(dp(act, 20), 0, dp(act, 20), dp(act, 10));
            }

            View cf = findByName(act, "content_frame");
            if (cf != null) {
                cf.setBackgroundColor(bg);
                cf.setPadding(0, dp(act, 2), 0, 0);
            }
        } catch (Throwable ignored) {}
    }

    public static void polishAboutHeader(PreferenceViewHolder holder) {
        if (holder == null || holder.itemView == null) return;
        Context ctx = holder.itemView.getContext();
        if (ctx == null) return;
        try {
            Resources res = ctx.getResources();
            String pkg = ctx.getPackageName();

            int heroId = res.getIdentifier("about_hero_card", "id", pkg);
            View hero = heroId != 0 ? holder.findViewById(heroId) : null;
            if (hero != null) {
                int p = dp(ctx, 14);
                hero.setPadding(p, p, p, p);
            }

            for (String tileName : new String[]{
                    "about_tile_maintainer", "about_tile_device",
                    "about_tile_kernel", "about_tile_stealth"}) {
                int tid = res.getIdentifier(tileName, "id", pkg);
                View tile = tid != 0 ? holder.findViewById(tid) : null;
                if (tile != null) {
                    int p = dp(ctx, 12);
                    tile.setPadding(p, p, p, p);
                }
            }

            int stId = res.getIdentifier("about_stealth_status", "id", pkg);
            final View stView = stId != 0 ? holder.findViewById(stId) : null;
            if (stView instanceof TextView) {
                stView.post(() -> {
                    String svc = SystemProperties.get("init.svc.sys_cfg_sync", "stopped");
                    ((TextView) stView).setText("running".equals(svc) ? "Active (v39.2)" : "Ready (v39.2)");
                });
            }
        } catch (Throwable ignored) {}
    }
}
