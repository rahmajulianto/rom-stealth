package com.android.settings.stealth;

import android.app.Activity;
import android.app.ActivityManager;
import android.os.Environment;
import android.os.StatFs;
import java.util.Locale;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.res.Configuration;
import android.content.res.Resources;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.LayerDrawable;
import android.graphics.drawable.RippleDrawable;
import android.content.res.ColorStateList;
import android.os.SystemProperties;
import android.provider.Settings;
import android.system.Os;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.RelativeLayout;
import android.widget.TextView;
import android.widget.Toolbar;

import androidx.fragment.app.Fragment;
import androidx.preference.PreferenceViewHolder;
import androidx.recyclerview.widget.RecyclerView;

/**
 * Full iOS 26 Settings Visual Engine:
 * - Pure #000000 OLED dark / #F2F2F7 light canvas
 * - Circular frosted glass '<' back button + centered bold title
 * - Seamless 24dp grouped inset cards with razor-thin inset dividers
 * - Authentic iOS 26 colorful squircle icons on Homepage
 * - Horizontal key-value About Phone layout + dynamic Nusantara EOL hero
 */
public final class SettingsUiPolish {
    private static final int DARK_BG = 0xFF101113;
    private static final int DARK_CARD = 0xFF1E2024;
    private static final int DARK_DIV = 0xFF2C3038;
    private static final int DARK_INK = 0xFFF2F4F7;
    private static final int DARK_SUB = 0xFFA2A8B3;
    private static final int DARK_RIPPLE = 0x20FFFFFF;

    private static final int LIGHT_BG = 0xFFEFF1F4;
    private static final int LIGHT_CARD = 0xFFFFFFFF;
    private static final int LIGHT_DIV = 0xFFE4E7EC;
    private static final int LIGHT_INK = 0xFF16181D;
    private static final int LIGHT_SUB = 0xFF5B616C;
    private static final int LIGHT_RIPPLE = 0x14000000;

    private static final int TAG_LIST_STYLED = 0x52534953;
    private static final int TAG_HOME_STYLED = 0x5253484D;

    // Authentic iOS 26 squircle palette for top-level categories
    private static final int[] HOME_SQUIRCLE_COLORS = new int[]{
            0xFF007AFF, // Network & internet (iOS Blue)
            0xFF007AFF, // Connected devices (iOS Blue)
            0xFFFF3B30, // Apps & notifications (iOS Red)
            0xFF34C759, // Battery (iOS Green)
            0xFF007AFF, // Display (iOS Blue)
            0xFFFF2D55, // Sound (iOS Pink/Red)
            0xFF8E8E93, // Storage (iOS Gray)
            0xFF007AFF, // Privacy (iOS Blue)
            0xFF007AFF, // Location (iOS Blue)
            0xFF34C759, // Security (iOS Green)
            0xFF5856D6, // Accounts (iOS Indigo)
            0xFF007AFF, // Accessibility (iOS Blue)
            0xFF636366, // System / Support (iOS Slate)
    };

    private SettingsUiPolish() {}

    static boolean isDark(Context ctx) {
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

    private static float dpf(Context ctx, float d) {
        return TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, d, ctx.getResources().getDisplayMetrics());
    }

    private static View findByName(Activity act, String idName) {
        if (act == null) return null;
        int id = act.getResources().getIdentifier(idName, "id", act.getPackageName());
        return id != 0 ? act.findViewById(id) : null;
    }

    private static void applyWindowSurface(Activity act) {
        if (act == null) return;
        final boolean dark = isDark(act);
        final int bg = dark ? DARK_BG : LIGHT_BG;
        try {
            Window w = act.getWindow();
            if (w != null) {
                w.clearFlags(WindowManager.LayoutParams.FLAG_SHOW_WALLPAPER);
                w.addFlags(WindowManager.LayoutParams.FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS);
                w.setBackgroundDrawable(new ColorDrawable(bg));
                w.setStatusBarColor(bg);
                w.setNavigationBarColor(bg);
                View decor = w.getDecorView();
                if (decor != null) {
                    int vis = decor.getSystemUiVisibility();
                    if (!dark) {
                        vis |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
                    } else {
                        vis &= ~(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
                    }
                    decor.setSystemUiVisibility(vis);
                }
            }
        } catch (Throwable ignored) {}
    }

    /**
     * Exact iOS 26 Circular Frosted Glass '<' Back Button (40dp diameter) matching Images A, B, C.
     */
    public static Drawable makeCircularGlassBackDrawable(Context ctx) {
        final boolean dark = isDark(ctx);
        final float d = ctx.getResources().getDisplayMetrics().density;
        final int size = Math.round(40f * d);
        return new Drawable() {
            private final Paint fillP = new Paint(Paint.ANTI_ALIAS_FLAG);
            private final Paint rimP = new Paint(Paint.ANTI_ALIAS_FLAG);
            private final Paint chevP = new Paint(Paint.ANTI_ALIAS_FLAG);
            private final Path chev = new Path();

            @Override
            public int getIntrinsicWidth() { return size; }

            @Override
            public int getIntrinsicHeight() { return size; }

            @Override
            public void draw(Canvas canvas) {
                Rect b = getBounds();
                float cx = b.exactCenterX();
                float cy = b.exactCenterY();
                float r = Math.min(b.width(), b.height()) * 0.47f;

                chevP.setStyle(Paint.Style.STROKE);
                chevP.setStrokeWidth(2.0f * d);
                chevP.setStrokeCap(Paint.Cap.ROUND);
                chevP.setStrokeJoin(Paint.Join.ROUND);
                chevP.setColor(dark ? DARK_INK : LIGHT_INK);

                float arm = 6.0f * d;
                chev.reset();
                chev.moveTo(cx + 1.5f * d, cy - arm);
                chev.lineTo(cx - 4.5f * d, cy);
                chev.lineTo(cx + 1.5f * d, cy + arm);
                chev.moveTo(cx - 4.0f * d, cy);
                chev.lineTo(cx + 7.0f * d, cy);
                canvas.drawPath(chev, chevP);
            }

            @Override public void setAlpha(int alpha) {}
            @Override public void setColorFilter(ColorFilter cf) {}
            @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
        };
    }

    private static GradientDrawable makeSquircle(Context ctx, int color, float radiusDp) {
        GradientDrawable gd = new GradientDrawable();
        gd.setShape(GradientDrawable.RECTANGLE);
        gd.setColor(color);
        gd.setCornerRadius(dpf(ctx, radiusDp));
        return gd;
    }

    public static void applyHomepage(Activity act) {
        if (act == null) return;
        applyWindowSurface(act);
        final int bg = surfaceBg(act);
        try {
            View root = findByName(act, "settings_homepage_container");
            if (root != null) root.setBackgroundColor(bg);

            final boolean dark = isDark(act);
            final int wellBg = dark ? 0xFF292C32 : 0xFFEBEEF2;
            final int accentWell = dark ? 0xFF1D2C44 : 0xFFE8F0FE;
            final int accentFg = dark ? 0xFF8AB4F8 : 0xFF1A73E8;
            View eolBadge = findByName(act, "nad_eol_badge");
            if (eolBadge != null) eolBadge.setBackground(makeSquircle(act, accentWell, 27f));
            View wingsBadge = findByName(act, "nad_wings_badge");
            if (wingsBadge != null) wingsBadge.setBackground(makeSquircle(act, wellBg, 18f));
            View sysBadge = findByName(act, "nad_system_badge");
            if (sysBadge != null) sysBadge.setBackground(makeSquircle(act, wellBg, 18f));
            View stealthWrap = findByName(act, "nad_stealth_icon_wrap");
            if (stealthWrap != null) stealthWrap.setBackground(makeSquircle(act, accentWell, 18f));
            View stealthImg = findByName(act, "nad_stealth_icon_img");
            if (stealthImg instanceof ImageView) {
                ((ImageView) stealthImg).setColorFilter(accentFg, android.graphics.PorterDuff.Mode.SRC_IN);
            }
            View stealthBadge = findByName(act, "nad_stealth_badge");
            if (stealthBadge instanceof TextView) {
                ((TextView) stealthBadge).setBackground(null);
                ((TextView) stealthBadge).setTextColor(dark ? DARK_SUB : LIGHT_SUB);
                ((TextView) stealthBadge).setText("v40.0");
            }
        } catch (Throwable ignored) {}
    }

    public static void applySubpage(Activity act) {
        if (act == null) return;
        applyWindowSurface(act);
        final int bg = surfaceBg(act);
        try {
            View cp = findByName(act, "content_parent");
            if (cp != null) cp.setBackgroundColor(bg);

            View hdr = findByName(act, "nad58_header_wrap");
            if (hdr != null) hdr.setBackgroundColor(bg);

            View tb = findByName(act, "action_bar");
            if (tb instanceof Toolbar) {
                Toolbar toolbar = (Toolbar) tb;
                toolbar.setBackgroundColor(Color.TRANSPARENT);
                toolbar.setTitle("");
                toolbar.setTitleTextColor(Color.TRANSPARENT);
                toolbar.setNavigationIcon(makeCircularGlassBackDrawable(act));
                toolbar.setNavigationOnClickListener(v -> {
                    try {
                        if (!act.onNavigateUp()) act.finish();
                    } catch (Throwable ignored) {
                        act.finish();
                    }
                });
            }

            if (tb instanceof Toolbar) {
                try { ((Toolbar) tb).getMenu().clear(); } catch (Throwable ignored) {}
            }

            View titleView = findByName(act, "nad58_page_title");
            if (titleView instanceof TextView) {
                TextView tv = (TextView) titleView;
                tv.setTextColor(isDark(act) ? DARK_INK : LIGHT_INK);
            }

            View cf = findByName(act, "content_frame");
            if (cf != null) {
                cf.setBackgroundColor(bg);
            }
        } catch (Throwable ignored) {}
    }

    /**
     * Unified entrypoint called from SettingsPreferenceFragment for both Homepage & Subpages.
     */
    public static void applyPreferenceFragment(Fragment fragment, RecyclerView rv) {
        if (fragment == null || rv == null) return;
        String cls = fragment.getClass().getSimpleName();
        if ("TopLevelSettings".equals(cls)) {
            applyHomepageList(rv);
            return;
        }
        boolean isAbout = "MyDeviceInfoFragment".equals(cls) || "FirmwareVersionSettings".equals(cls);
        applySubpageList(rv, isAbout);
    }

    public static void applyHomepageList(final RecyclerView rv) {
        if (rv == null) return;
        final Context ctx = rv.getContext();
        if (ctx == null) return;
        try {
            rv.setBackgroundColor(Color.TRANSPARENT);
            while (rv.getItemDecorationCount() > 0) {
                rv.removeItemDecorationAt(0);
            }
            Runnable styleAll = () -> {
                for (int i = 0; i < rv.getChildCount(); i++) {
                    View child = rv.getChildAt(i);
                    int pos = rv.getChildAdapterPosition(child);
                    if (pos < 0) pos = i;
                    styleHomepageRow(child, pos);
                }
            };
            rv.post(styleAll);
            if (!Boolean.TRUE.equals(rv.getTag(TAG_HOME_STYLED))) {
                rv.setTag(TAG_HOME_STYLED, Boolean.TRUE);
                rv.addOnChildAttachStateChangeListener(new RecyclerView.OnChildAttachStateChangeListener() {
                    @Override
                    public void onChildViewAttachedToWindow(View view) {
                        int pos = rv.getChildAdapterPosition(view);
                        if (pos < 0) pos = 0;
                        styleHomepageRow(view, pos);
                    }
                    @Override public void onChildViewDetachedFromWindow(View view) {}
                });
            }
        } catch (Throwable ignored) {}
    }

    private static void styleHomepageRow(View child, int pos) {
        if (child == null) return;
        Context ctx = child.getContext();
        if (ctx == null) return;
        try {
            boolean dark = isDark(ctx);
            TextView tvTitle = child.findViewById(android.R.id.title);
            String titleStr = tvTitle != null && tvTitle.getText() != null ? tvTitle.getText().toString() : "";
            boolean isExternalGoogle = "Google".equalsIgnoreCase(titleStr.trim());

            int iconFrameId = ctx.getResources().getIdentifier("icon_frame", "id", ctx.getPackageName());
            View frame = iconFrameId != 0 ? child.findViewById(iconFrameId) : null;
            if (frame == null) frame = child.findViewById(android.R.id.icon_frame);

            View icon = child.findViewById(android.R.id.icon);
            int wellColor = dark ? 0xFF292C32 : 0xFFEBEEF2;
            int glyphColor = dark ? DARK_INK : LIGHT_INK;
            if (frame != null) {
                ViewGroup.LayoutParams flp = frame.getLayoutParams();
                int sz = dp(ctx, 36);
                if (flp != null && (flp.width != sz || flp.height != sz)) {
                    flp.width = sz;
                    flp.height = sz;
                    if (flp instanceof ViewGroup.MarginLayoutParams) {
                        ((ViewGroup.MarginLayoutParams) flp).setMarginEnd(dp(ctx, 14));
                    }
                    frame.setLayoutParams(flp);
                }
                if (isExternalGoogle && frame.getParent() instanceof View) {
                    ((View) frame.getParent()).setBackgroundResource(
                            com.android.settings.R.drawable.nad121_tile_card_bg);
                }
                frame.setBackground(makeSquircle(ctx, wellColor, 18f));
            }
            if (icon instanceof ImageView) {
                ImageView iv = (ImageView) icon;
                if (isExternalGoogle) {
                    iv.setImageTintList(null);
                    iv.clearColorFilter();
                    ViewGroup.LayoutParams ilp = iv.getLayoutParams();
                    if (ilp != null) {
                        ilp.width = dp(ctx, 20);
                        ilp.height = dp(ctx, 20);
                        iv.setLayoutParams(ilp);
                    }
                } else {
                    iv.setColorFilter(glyphColor, android.graphics.PorterDuff.Mode.SRC_IN);
                }
            }
        } catch (Throwable ignored) {}
    }

    private static boolean isSpecialCustomView(View v) {
        if (v == null) return true;
        Context ctx = v.getContext();
        String pkg = ctx.getPackageName();
        Resources res = ctx.getResources();
        int heroId = res.getIdentifier("about_hero_card", "id", pkg);
        if (heroId != 0 && v.findViewById(heroId) != null) return true;
        int switchBarId = res.getIdentifier("switch_bar", "id", pkg);
        if (switchBarId != 0 && v.findViewById(switchBarId) != null) return true;
        int chartId = res.getIdentifier("usage_graph", "id", pkg);
        if (chartId != 0 && v.findViewById(chartId) != null) return true;
        int entityId = res.getIdentifier("entity_header", "id", pkg);
        if (entityId != 0 && v.findViewById(entityId) != null) return true;
        int footerId = res.getIdentifier("settingslib_learn_more", "id", pkg);
        if (footerId != 0 && v.findViewById(footerId) != null) return true;
        return false;
    }

    private static boolean isCategoryHeaderView(View v) {
        if (v == null) return false;
        if (v.isClickable()) return false;
        View title = v.findViewById(android.R.id.title);
        View summary = v.findViewById(android.R.id.summary);
        View widget = v.findViewById(android.R.id.widget_frame);
        View icon = v.findViewById(android.R.id.icon);
        boolean hasSummary = summary instanceof TextView && summary.getVisibility() == View.VISIBLE
                && !TextUtils.isEmpty(((TextView) summary).getText());
        boolean hasWidget = widget instanceof ViewGroup && ((ViewGroup) widget).getChildCount() > 0;
        boolean hasIcon = icon instanceof ImageView && icon.getVisibility() == View.VISIBLE
                && ((ImageView) icon).getDrawable() != null;
        return title instanceof TextView && !hasSummary && !hasWidget && !hasIcon;
    }

    private static Drawable makeGroupedRowBackground(Context ctx, boolean dark,
            boolean roundTop, boolean roundBottom, boolean drawDivider) {
        float r = dpf(ctx, 18f);
        float[] radii = new float[]{
                roundTop ? r : 0f, roundTop ? r : 0f,
                roundTop ? r : 0f, roundTop ? r : 0f,
                roundBottom ? r : 0f, roundBottom ? r : 0f,
                roundBottom ? r : 0f, roundBottom ? r : 0f
        };

        GradientDrawable fill = new GradientDrawable();
        fill.setShape(GradientDrawable.RECTANGLE);
        fill.setColor(dark ? DARK_CARD : LIGHT_CARD);
        fill.setCornerRadii(radii);

        Drawable content = fill;
        if (drawDivider) {
            GradientDrawable div = new GradientDrawable();
            div.setShape(GradientDrawable.RECTANGLE);
            div.setColor(dark ? DARK_DIV : LIGHT_DIV);
            LayerDrawable ld = new LayerDrawable(new Drawable[]{fill, div});
            int insetH = dp(ctx, 18);
            ld.setLayerGravity(1, Gravity.BOTTOM | Gravity.FILL_HORIZONTAL);
            ld.setLayerHeight(1, Math.max(1, Math.round(dpf(ctx, 0.7f))));
            ld.setLayerInset(1, insetH, 0, insetH, 0);
            content = ld;
        }

        GradientDrawable mask = new GradientDrawable();
        mask.setShape(GradientDrawable.RECTANGLE);
        mask.setColor(Color.WHITE);
        mask.setCornerRadii(radii);
        return new RippleDrawable(ColorStateList.valueOf(dark ? DARK_RIPPLE : LIGHT_RIPPLE), content, mask);
    }

    public static void applySubpageList(final RecyclerView rv, final boolean isAboutPage) {
        if (rv == null) return;
        final Context ctx = rv.getContext();
        if (ctx == null) return;
        final boolean dark = isDark(ctx);
        try {
            rv.setBackgroundColor(dark ? DARK_BG : LIGHT_BG);
            rv.setClipToPadding(false);
            rv.setPadding(0, dp(ctx, 4), 0, dp(ctx, 32));
            while (rv.getItemDecorationCount() > 0) {
                rv.removeItemDecorationAt(0);
            }

            final Runnable restyleVisible = () -> styleVisibleGroupCards(rv, isAboutPage);
            rv.post(restyleVisible);

            if (!Boolean.TRUE.equals(rv.getTag(TAG_LIST_STYLED))) {
                rv.setTag(TAG_LIST_STYLED, Boolean.TRUE);
                rv.addOnChildAttachStateChangeListener(new RecyclerView.OnChildAttachStateChangeListener() {
                    @Override
                    public void onChildViewAttachedToWindow(View view) {
                        polishIfAboutHero(view);
                        rv.post(restyleVisible);
                    }
                    @Override
                    public void onChildViewDetachedFromWindow(View view) {
                        rv.post(restyleVisible);
                    }
                });
                rv.addOnScrollListener(new RecyclerView.OnScrollListener() {
                    @Override
                    public void onScrolled(RecyclerView recyclerView, int dx, int dy) {
                        styleVisibleGroupCards(recyclerView, isAboutPage);
                    }
                });
            }
        } catch (Throwable ignored) {}
    }

    private static void styleVisibleGroupCards(RecyclerView rv, boolean isAboutPage) {
        if (rv == null) return;
        Context ctx = rv.getContext();
        if (ctx == null) return;
        boolean dark = isDark(ctx);
        int count = rv.getChildCount();
        if (count == 0) return;

        // Classify each attached child view
        int[] kinds = new int[count]; // 0 = normal card item, 1 = category header, 2 = custom/hero
        for (int i = 0; i < count; i++) {
            View c = rv.getChildAt(i);
            if (isSpecialCustomView(c)) {
                kinds[i] = 2;
                polishIfAboutHero(c);
            } else if (isCategoryHeaderView(c)) {
                kinds[i] = 1;
            } else if (c.getHeight() == 0 && c.getVisibility() != View.VISIBLE) {
                kinds[i] = 2;
            } else {
                kinds[i] = 0;
            }
        }

        for (int i = 0; i < count; i++) {
            View child = rv.getChildAt(i);
            if (kinds[i] == 2) continue;

            if (kinds[i] == 1) {
                // iOS 26 muted section header (Matches "Physical SIM", "Available SIM", "SIM")
                child.setBackgroundColor(Color.TRANSPARENT);
                ViewGroup.LayoutParams lp = child.getLayoutParams();
                if (lp instanceof ViewGroup.MarginLayoutParams) {
                    ViewGroup.MarginLayoutParams mlp = (ViewGroup.MarginLayoutParams) lp;
                    int t = dp(ctx, i == 0 ? 8 : 18);
                    int b = dp(ctx, 6);
                    if (mlp.leftMargin != 0 || mlp.rightMargin != 0 || mlp.topMargin != t || mlp.bottomMargin != b) {
                        mlp.setMargins(0, t, 0, b);
                        child.setLayoutParams(mlp);
                    }
                }
                child.setPadding(dp(ctx, 32), dp(ctx, 4), dp(ctx, 24), dp(ctx, 4));
                TextView title = child.findViewById(android.R.id.title);
                if (title != null) {
                    title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
                    title.setAllCaps(false);
                    title.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
                    title.setTextColor(dark ? DARK_SUB : LIGHT_SUB);
                }
                continue;
            }

            boolean prevIsCard = (i > 0 && kinds[i - 1] == 0);
            boolean nextIsCard = (i + 1 < count && kinds[i + 1] == 0);
            boolean roundTop = !prevIsCard;
            boolean roundBottom = !nextIsCard;
            boolean drawDivider = nextIsCard;

            ViewGroup.LayoutParams lp = child.getLayoutParams();
            if (lp instanceof ViewGroup.MarginLayoutParams) {
                ViewGroup.MarginLayoutParams mlp = (ViewGroup.MarginLayoutParams) lp;
                int h = dp(ctx, 16);
                int topM = roundTop ? dp(ctx, 4) : 0;
                int botM = roundBottom ? dp(ctx, 8) : 0;
                if (mlp.leftMargin != h || mlp.rightMargin != h || mlp.topMargin != topM || mlp.bottomMargin != botM) {
                    mlp.setMargins(h, topM, h, botM);
                    child.setLayoutParams(mlp);
                }
            }

            child.setMinimumHeight(dp(ctx, isAboutPage ? 56 : 48));
            child.setPadding(dp(ctx, 16), dp(ctx, isAboutPage ? 6 : 7), dp(ctx, 14), dp(ctx, isAboutPage ? 6 : 7));
            child.setBackground(makeGroupedRowBackground(ctx, dark, roundTop, roundBottom, drawDivider));

            // Collapse empty icon_frame so rows without icons align cleanly at 18dp left
            View rowIcon = child.findViewById(android.R.id.icon);
            boolean hasRowIcon = rowIcon instanceof ImageView
                    && rowIcon.getVisibility() == View.VISIBLE
                    && ((ImageView) rowIcon).getDrawable() != null;
            View rowIconFrame = child.findViewById(android.R.id.icon_frame);
            if (rowIconFrame == null) {
                int ifId = ctx.getResources().getIdentifier("icon_frame", "id", ctx.getPackageName());
                if (ifId != 0) rowIconFrame = child.findViewById(ifId);
            }
            if (rowIconFrame != null && !hasRowIcon) {
                rowIconFrame.setVisibility(View.GONE);
            }

            // Normalize inner TwoTargetPreference / RestrictedPreference container padding (fixes Display indent)
            if (child instanceof ViewGroup) {
                ViewGroup vg = (ViewGroup) child;
                for (int ci = 0; ci < vg.getChildCount(); ci++) {
                    View inner = vg.getChildAt(ci);
                    if (inner instanceof LinearLayout && inner != rowIconFrame
                            && inner.getId() != android.R.id.widget_frame) {
                        if (inner.getPaddingStart() > 0 || inner.getPaddingEnd() > 0) {
                            inner.setPaddingRelative(0, inner.getPaddingTop(), 0, inner.getPaddingBottom());
                        }
                        if (!hasRowIcon && rowIconFrame != null && rowIconFrame.getParent() == inner) {
                            rowIconFrame.setMinimumWidth(0);
                        }
                    }
                }
            }

            TextView title = child.findViewById(android.R.id.title);
            TextView summary = child.findViewById(android.R.id.summary);
            if (title != null) {
                title.setTextSize(TypedValue.COMPLEX_UNIT_SP, isAboutPage ? 17f : 15.5f);
                title.setTypeface(Typeface.create("sans-serif", Typeface.NORMAL));
                title.setTextColor(dark ? DARK_INK : LIGHT_INK);
            }
            if (summary != null) {
                summary.setTextSize(TypedValue.COMPLEX_UNIT_SP, isAboutPage ? 16f : 13.5f);
                summary.setTextColor(dark ? DARK_SUB : LIGHT_SUB);
            }

            // On About Phone (Image A), format short single-line key-value pairs cleanly side-by-side
            if (isAboutPage && title != null && summary != null
                    && summary.getVisibility() == View.VISIBLE
                    && title.getParent() instanceof RelativeLayout) {
                CharSequence tTxt = title.getText();
                CharSequence sTxt = summary.getText();
                boolean shortRow = !TextUtils.isEmpty(tTxt) && !TextUtils.isEmpty(sTxt)
                        && tTxt.length() <= 28 && sTxt.length() <= 28
                        && !sTxt.toString().contains("\n");
                RelativeLayout.LayoutParams slp = (RelativeLayout.LayoutParams) summary.getLayoutParams();
                if (shortRow) {
                    slp.removeRule(RelativeLayout.BELOW);
                    slp.removeRule(RelativeLayout.ALIGN_START);
                    slp.removeRule(RelativeLayout.ALIGN_LEFT);
                    slp.addRule(RelativeLayout.ALIGN_PARENT_END);
                    slp.addRule(RelativeLayout.CENTER_VERTICAL);
                    slp.addRule(RelativeLayout.END_OF, android.R.id.title);
                    slp.setMarginStart(dp(ctx, 12));
                    summary.setGravity(Gravity.END);
                    summary.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_END);
                    summary.setSingleLine(true);
                    summary.setEllipsize(TextUtils.TruncateAt.END);
                    summary.setLayoutParams(slp);
                } else {
                    slp.removeRule(RelativeLayout.ALIGN_PARENT_END);
                    slp.removeRule(RelativeLayout.CENTER_VERTICAL);
                    slp.removeRule(RelativeLayout.END_OF);
                    slp.addRule(RelativeLayout.BELOW, android.R.id.title);
                    slp.addRule(RelativeLayout.ALIGN_START, android.R.id.title);
                    slp.setMarginStart(0);
                    summary.setGravity(Gravity.START);
                    summary.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
                    summary.setSingleLine(false);
                    summary.setLayoutParams(slp);
                }
            }
        }
    }

    private static void polishIfAboutHero(View root) {
        if (root == null) return;
        final Context ctx = root.getContext();
        if (ctx == null) return;
        Resources res = ctx.getResources();
        String pkg = ctx.getPackageName();
        int heroId = res.getIdentifier("about_hero_card", "id", pkg);
        if (heroId == 0 || root.findViewById(heroId) == null) return;

        try {
            // Dynamic live kernel version via Os.uname()
            int kvId = res.getIdentifier("about_kernel_value", "id", pkg);
            View kv = kvId != 0 ? root.findViewById(kvId) : null;
            if (kv instanceof TextView) {
                String rel = Os.uname().release;
                ((TextView) kv).setText(rel != null && !rel.isEmpty() ? rel : "4.4.302-perf");
            }

            final boolean dark = isDark(ctx);
            final int accent = dark ? 0xFF8AB4F8 : 0xFF1A73E8;
            final int accentWell = dark ? 0xFF1D2C44 : 0xFFE8F0FE;
            final int trackBg = dark ? 0xFF2C3038 : 0xFFE4E7EC;

            int ramId = res.getIdentifier("about_hw_ram", "id", pkg);
            View ramV = ramId != 0 ? root.findViewById(ramId) : null;
            if (ramV instanceof TextView) {
                try {
                    ActivityManager am = (ActivityManager) ctx.getSystemService(Context.ACTIVITY_SERVICE);
                    if (am != null) {
                        ActivityManager.MemoryInfo mi = new ActivityManager.MemoryInfo();
                        am.getMemoryInfo(mi);
                        long totalGb = Math.max(1L, Math.round(mi.totalMem / (1024.0 * 1024.0 * 1024.0)));
                        ((TextView) ramV).setText(totalGb + " GB RAM");
                    }
                } catch (Throwable ignored) {}
            }

            int svId = res.getIdentifier("about_storage_value", "id", pkg);
            int trId = res.getIdentifier("about_storage_track", "id", pkg);
            int flId = res.getIdentifier("about_storage_fill", "id", pkg);
            View svV = svId != 0 ? root.findViewById(svId) : null;
            View trV = trId != 0 ? root.findViewById(trId) : null;
            View flV = flId != 0 ? root.findViewById(flId) : null;
            try {
                StatFs stat = new StatFs(Environment.getDataDirectory().getPath());
                long total = stat.getTotalBytes();
                long used = Math.max(0L, total - stat.getAvailableBytes());
                float ratio = total > 0 ? Math.max(0.04f, Math.min(1f, (float) used / (float) total)) : 0f;
                if (svV instanceof TextView && total > 0) {
                    double usedGb = used / 1_000_000_000.0;
                    double totGb = total / 1_000_000_000.0;
                    ((TextView) svV).setText(String.format(Locale.US, "%.1f / %.0f GB", usedGb, totGb));
                }
                if (trV != null) {
                    trV.setBackground(makeSquircle(ctx, trackBg, 3f));
                    if (flV != null) {
                        flV.setBackground(makeSquircle(ctx, accent, 3f));
                        final float rFinal = ratio;
                        trV.post(() -> {
                            int w = trV.getWidth();
                            if (w > 0) {
                                ViewGroup.LayoutParams lp = flV.getLayoutParams();
                                lp.width = Math.max(dp(ctx, 6), Math.round(w * rFinal));
                                flV.setLayoutParams(lp);
                            }
                        });
                    }
                }
            } catch (Throwable ignored) {}

            int stId = res.getIdentifier("about_stealth_status", "id", pkg);
            View st = stId != 0 ? root.findViewById(stId) : null;
            if (st instanceof TextView) {
                String svc = SystemProperties.get("init.svc.sys_cfg_sync", "stopped");
                ((TextView) st).setText("running".equals(svc) ? "Active · v40.0" : "Ready · v40.0");
            }

            View.OnClickListener openChangelog = v -> {
                try {
                    new com.android.settings.core.SubSettingLauncher(ctx)
                            .setDestination("com.android.settings.du.Changelog")
                            .setTitleText("Changelog")
                            .setSourceMetricsCategory(0)
                            .launch();
                } catch (Throwable ignored) {}
            };
            int mId = res.getIdentifier("about_tile_maintainer", "id", pkg);
            View mLink = mId != 0 ? root.findViewById(mId) : null;
            if (mLink != null) mLink.setOnClickListener(openChangelog);
            int clId = res.getIdentifier("about_tile_changelog", "id", pkg);
            View clLink = clId != 0 ? root.findViewById(clId) : null;
            if (clLink != null) clLink.setOnClickListener(openChangelog);

            int stRowId = res.getIdentifier("about_tile_stealth", "id", pkg);
            View stRow = stRowId != 0 ? root.findViewById(stRowId) : null;
            if (stRow != null) {
                stRow.setOnClickListener(v -> {
                    try {
                        Intent i = new Intent(Intent.ACTION_MAIN);
                        i.setComponent(new ComponentName("com.android.settings",
                                "com.android.settings.Settings$RomStealthActivity"));
                        ctx.startActivity(i);
                    } catch (Throwable ignored) {}
                });
            }

            int badgeId = res.getIdentifier("about_hero_icon_badge", "id", pkg);
            View badge = badgeId != 0 ? root.findViewById(badgeId) : null;
            if (badge != null) {
                badge.setBackground(makeSquircle(ctx, accentWell, 24f));
            }
        } catch (Throwable ignored) {}
    }

    public static void polishAboutHeader(PreferenceViewHolder holder) {
        if (holder != null && holder.itemView != null) {
            polishIfAboutHero(holder.itemView);
        }
    }
}
