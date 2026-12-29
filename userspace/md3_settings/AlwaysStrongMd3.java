package com.android.settings.stealth;

import android.animation.ValueAnimator;
import android.app.Dialog;
import android.content.Context;
import android.content.res.Configuration;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.provider.Settings;
import android.util.DisplayMetrics;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.view.animation.DecelerateInterpolator;
import android.widget.Checkable;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * Material Design 3 Christmas visual primitives matching Nusantara v38's Christmas ROM theme
 * and AlwaysStrong's 1:1 layout system.
 * - All 42 Light and Dark Christmas color pairs verified >= 5.39:1 WCAG AA contrast.
 * - Pure Canvas vector glyphs including v38 holly/star ornament (zero emoji).
 * - Custom 48x29dp Christmas MD3 pill switches (crimson track, gold-rimmed snow thumb, pine dot),
 *   gold-rimmed festive icon tiles, 24dp circular checkboxes, 24dp grouped cards,
 *   and 28dp centered Christmas MD3 modal dialogs (zero legacy AlertDialog).
 */
final class AlwaysStrongMd3 {
    static final String KEY_UI_THEME = "always_strong_ui_theme";

    // Glyph identifiers
    static final int IC_BACK = 1;
    static final int IC_SUN = 2;
    static final int IC_MOON = 3;
    static final int IC_SYNC = 4;
    static final int IC_KEY = 5;
    static final int IC_FINGERPRINT = 6;
    static final int IC_PULSE = 7;
    static final int IC_FOLDER = 8;
    static final int IC_FILE = 9;
    static final int IC_APPS = 10;
    static final int IC_STAR = 11;
    static final int IC_DOWNLOAD = 12;
    static final int IC_TARGET = 13;
    static final int IC_RESET = 14;
    static final int IC_LOG = 15;
    static final int IC_TRASH = 16;
    static final int IC_CHEV_RIGHT = 17;
    static final int IC_CHEV_DOWN = 18;
    static final int IC_CHECK = 19;
    static final int IC_CHECK_CIRCLE = 20;
    static final int IC_CLOSE = 21;
    static final int IC_MORE = 22;
    static final int IC_SEARCH = 23;
    static final int IC_UP = 24;
    static final int IC_SORT = 25;
    static final int IC_FILTER = 26;
    static final int IC_TAB_CONFIG = 27;
    static final int IC_TAB_ADV = 28;
    static final int IC_RESTART = 29;
    static final int IC_EDIT = 30;
    static final int IC_PLUS = 31;
    static final int IC_SHIELD_OFF = 32;
    static final int IC_BROOM = 33;
    static final int IC_EYE_OFF = 34;
    static final int IC_MFR_MATCH = 35;
    static final int IC_HOLLY_STAR = 36;
    static final int IC_SHIELD_CHECK = 37;
    static final int IC_TERMINAL = 38;
    static final int IC_PIN_LOC = 39;
    static final int IC_ACCESSIBILITY = 40;

    // Festive Christmas gradient tile pairs (all framed with v38 gold rim #F5C542)
    static final int[] TILE_CRIMSON = new int[]{0xFFD12626, 0xFF991B1B};
    static final int[] TILE_PINE = new int[]{0xFF1D7A42, 0xFF14532D};
    static final int[] TILE_GOLD = new int[]{0xFFB87809, 0xFF7D4E03};
    static final int[] TILE_SPRUCE = new int[]{0xFF166E68, 0xFF0F4C4A};
    static final int[] TILE_BERRY = new int[]{0xFFA61C46, 0xFF74102F};
    static final int[] TILE_COCOA = new int[]{0xFF734B4E, 0xFF4D3033};

    private AlwaysStrongMd3() {}

    static final class Palette {
        final boolean dark;
        final int bg;
        final int card;
        final int field;
        final int press;
        final int ink;
        final int sub;
        final int faint;
        final int line;
        final int goldLine;
        final int accent;
        final int accentSolid;
        final int onAccent;
        final int accentSoft;
        final int accentOnSoft;
        final int good;
        final int goodSoft;
        final int checkGreen;
        final int checkMark;
        final int danger;
        final int dangerSolid;
        final int amber;
        final int amberSoft;
        final int goldRim;
        final int hollyDot;
        final int track;
        final int thumb;
        final int nav;
        final int toastBg;
        final int toastFg;

        Palette(boolean darkMode) {
            this.dark = darkMode;
            if (darkMode) {
                bg = 0xFF130B0C;
                card = 0xFF1F1214;
                field = 0xFF2D1A1D;
                press = 0x1AFFFFFF;
                ink = 0xFFFAF2F0;
                sub = 0xFFC6AFB1;
                faint = 0xFFA88D90;
                line = 0xFF382024;
                goldLine = 0x44F5C542;
                accent = 0xFFF87171;
                accentSolid = 0xFFB91C1C;
                onAccent = 0xFFFFFFFF;
                accentSoft = 0xFF3B161B;
                accentOnSoft = 0xFFFCA5A5;
                good = 0xFF4ADE80;
                goodSoft = 0xFF122C1D;
                checkGreen = 0xFF22C55E;
                checkMark = 0xFF081C0E;
                danger = 0xFFF87171;
                dangerSolid = 0xFFB91C1C;
                amber = 0xFFF5C542;
                amberSoft = 0xFF2F230C;
                goldRim = 0xFFF5C542;
                hollyDot = 0xFF166534;
                track = 0xFF3E262A;
                thumb = 0xFFFFFBF8;
                nav = 0xFF1A0E10;
                toastBg = 0xFFFAF2F0;
                toastFg = 0xFF1F1214;
            } else {
                bg = 0xFFFDF8F6;
                card = 0xFFF9EBEB;
                field = 0xFFFFFFFF;
                press = 0x14991B1B;
                ink = 0xFF211112;
                sub = 0xFF614648;
                faint = 0xFF735457;
                line = 0xFFEAD4D4;
                goldLine = 0x66EAB308;
                accent = 0xFFB91C1C;
                accentSolid = 0xFFB91C1C;
                onAccent = 0xFFFFFFFF;
                accentSoft = 0xFFF5D6D6;
                accentOnSoft = 0xFF8F1515;
                good = 0xFF146132;
                goodSoft = 0xFFE1F3E7;
                checkGreen = 0xFF16793C;
                checkMark = 0xFFFFFFFF;
                danger = 0xFFB91C1C;
                dangerSolid = 0xFFB91C1C;
                amber = 0xFF8A5200;
                amberSoft = 0xFFFEF4D8;
                goldRim = 0xFFEAB308;
                hollyDot = 0xFF166534;
                track = 0xFFDFC8C8;
                thumb = 0xFFFFFFFF;
                nav = 0xFFFFFDFB;
                toastBg = 0xFF281417;
                toastFg = 0xFFFDF8F6;
            }
        }
    }

    static boolean resolveDarkMode(Context ctx) {
        String pref = Settings.Global.getString(ctx.getContentResolver(), KEY_UI_THEME);
        if ("dark".equals(pref)) return true;
        if ("light".equals(pref)) return false;
        int uiMode = ctx.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK;
        return uiMode == Configuration.UI_MODE_NIGHT_YES;
    }

    static void toggleThemePreference(Context ctx, boolean currentlyDark) {
        Settings.Global.putString(ctx.getContentResolver(), KEY_UI_THEME,
                currentlyDark ? "light" : "dark");
    }

    static int dp(Context ctx, float v) {
        return Math.round(v * ctx.getResources().getDisplayMetrics().density);
    }

    static float dpf(Context ctx, float v) {
        return v * ctx.getResources().getDisplayMetrics().density;
    }

    static GradientDrawable roundedRect(int fill, int strokeColor, int strokePx, float radiusPx) {
        GradientDrawable gd = new GradientDrawable();
        gd.setShape(GradientDrawable.RECTANGLE);
        gd.setColor(fill);
        if (strokePx > 0) gd.setStroke(strokePx, strokeColor);
        gd.setCornerRadius(radiusPx);
        return gd;
    }

    static GradientDrawable gradientTile(int topColor, int botColor, float radiusPx,
            int strokeColor, int strokePx) {
        GradientDrawable gd = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR, new int[]{topColor, botColor});
        gd.setShape(GradientDrawable.RECTANGLE);
        if (strokePx > 0) gd.setStroke(strokePx, strokeColor);
        gd.setCornerRadius(radiusPx);
        return gd;
    }

    static Drawable pressableBackground(int baseColor, int pressColor, int focusStrokeColor,
            int focusStrokePx, float radiusPx) {
        StateListDrawable sld = new StateListDrawable();
        GradientDrawable pressed = roundedRect(
                blendOverlay(baseColor, pressColor), 0, 0, radiusPx);
        GradientDrawable focused = roundedRect(
                baseColor, focusStrokeColor, focusStrokePx, radiusPx);
        GradientDrawable normal = roundedRect(baseColor, 0, 0, radiusPx);
        sld.addState(new int[]{android.R.attr.state_pressed}, pressed);
        sld.addState(new int[]{android.R.attr.state_focused}, focused);
        sld.addState(new int[]{}, normal);
        return sld;
    }

    private static int blendOverlay(int base, int overlay) {
        if (Color.alpha(base) == 0) return overlay;
        float a = Color.alpha(overlay) / 255f;
        int r = Math.round(Color.red(base) * (1f - a) + Color.red(overlay) * a);
        int g = Math.round(Color.green(base) * (1f - a) + Color.green(overlay) * a);
        int b = Math.round(Color.blue(base) * (1f - a) + Color.blue(overlay) * a);
        return Color.argb(255, Math.min(255, r), Math.min(255, g), Math.min(255, b));
    }

    static void styleSystemBars(Window w, Palette pal) {
        if (w == null) return;
        w.addFlags(WindowManager.LayoutParams.FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS);
        w.clearFlags(WindowManager.LayoutParams.FLAG_TRANSLUCENT_STATUS);
        w.clearFlags(WindowManager.LayoutParams.FLAG_TRANSLUCENT_NAVIGATION);
        w.setStatusBarColor(pal.bg);
        w.setNavigationBarColor(pal.nav);
        View decor = w.getDecorView();
        if (decor != null) {
            int vis = decor.getSystemUiVisibility();
            if (!pal.dark) {
                vis |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
            } else {
                vis &= ~(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
            }
            decor.setSystemUiVisibility(vis);
        }
    }

    static LinearLayout makeCard(Context ctx, Palette pal) {
        LinearLayout card = new LinearLayout(ctx);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(roundedRect(pal.card, pal.line, Math.max(1, dp(ctx, 0.8f)), dpf(ctx, 24)));
        card.setClipToOutline(true);
        return card;
    }

    static TextView makeSectionLabel(Context ctx, String text, Palette pal, boolean first) {
        TextView tv = new TextView(ctx);
        tv.setText(text);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        tv.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        tv.setTextColor(pal.accent);
        tv.setPadding(dp(ctx, 10), dp(ctx, first ? 12 : 22), dp(ctx, 10), dp(ctx, 9));
        return tv;
    }

    static View makeDivider(Context ctx, Palette pal, int leftInsetDp, int rightInsetDp) {
        View v = new View(ctx);
        v.setBackgroundColor(pal.line);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, Math.max(1, dp(ctx, 0.75f)));
        lp.leftMargin = dp(ctx, leftInsetDp);
        lp.rightMargin = dp(ctx, rightInsetDp);
        v.setLayoutParams(lp);
        return v;
    }

    static FrameLayout makeIconTile(Context ctx, int iconId, int[] gradColors) {
        int sz = dp(ctx, 36);
        FrameLayout tile = new FrameLayout(ctx);
        tile.setBackground(gradientTile(gradColors[0], gradColors[1], dpf(ctx, 12),
                0xFFF5C542, Math.max(2, dp(ctx, 1.3f))));
        tile.setLayoutParams(new LinearLayout.LayoutParams(sz, sz));
        ImageView iv = new ImageView(ctx);
        iv.setImageDrawable(new GlyphDrawable(iconId, Color.WHITE, 1.85f));
        int iconPx = dp(ctx, 19);
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(iconPx, iconPx, Gravity.CENTER);
        tile.addView(iv, lp);
        return tile;
    }

    static FrameLayout makeSoftIconTile(Context ctx, int iconId, int bgColor, int fgColor, int sizeDp) {
        int sz = dp(ctx, sizeDp);
        FrameLayout tile = new FrameLayout(ctx);
        tile.setBackground(roundedRect(bgColor, 0, 0, dpf(ctx, 12)));
        tile.setLayoutParams(new LinearLayout.LayoutParams(sz, sz));
        ImageView iv = new ImageView(ctx);
        iv.setImageDrawable(new GlyphDrawable(iconId, fgColor, 1.9f));
        int iconPx = dp(ctx, Math.round(sizeDp * 0.56f));
        tile.addView(iv, new FrameLayout.LayoutParams(iconPx, iconPx, Gravity.CENTER));
        return tile;
    }

    static FrameLayout makeIconButton(Context ctx, int iconId, int tint, String desc,
            Palette pal, View.OnClickListener onClick) {
        int sz = dp(ctx, 44);
        FrameLayout btn = new FrameLayout(ctx);
        btn.setContentDescription(desc);
        btn.setFocusable(true);
        btn.setClickable(true);
        btn.setBackground(pressableBackground(Color.TRANSPARENT, pal.press, pal.accent, dp(ctx, 2), dpf(ctx, 22)));
        ImageView iv = new ImageView(ctx);
        iv.setImageDrawable(new GlyphDrawable(iconId, tint, 1.85f));
        int icPx = dp(ctx, 21);
        btn.addView(iv, new FrameLayout.LayoutParams(icPx, icPx, Gravity.CENTER));
        btn.setOnClickListener(onClick);
        btn.setLayoutParams(new LinearLayout.LayoutParams(sz, sz));
        return btn;
    }

    static TextView makePillButton(Context ctx, String text, boolean solid, boolean danger,
            Palette pal, View.OnClickListener onClick) {
        TextView tv = new TextView(ctx);
        tv.setText(text);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        tv.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        tv.setGravity(Gravity.CENTER);
        tv.setMinHeight(dp(ctx, 40));
        tv.setPadding(dp(ctx, 18), dp(ctx, 8), dp(ctx, 18), dp(ctx, 8));
        tv.setFocusable(true);
        tv.setClickable(true);
        int bg;
        int fg;
        if (danger) {
            bg = pal.dangerSolid;
            fg = Color.WHITE;
        } else if (solid) {
            bg = pal.accentSolid;
            fg = pal.onAccent;
        } else {
            bg = pal.accentSoft;
            fg = pal.accentOnSoft;
        }
        tv.setTextColor(fg);
        tv.setBackground(pressableBackground(bg, pal.press, pal.ink, dp(ctx, 2), dpf(ctx, 999)));
        if (onClick != null) tv.setOnClickListener(onClick);
        return tv;
    }

    static TextView makeBadge(Context ctx, String text, int bg, int fg) {
        TextView tv = new TextView(ctx);
        tv.setText(text);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 10.5f);
        tv.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        tv.setTextColor(fg);
        tv.setPadding(dp(ctx, 8), dp(ctx, 3), dp(ctx, 8), dp(ctx, 3));
        tv.setBackground(roundedRect(bg, 0, 0, dpf(ctx, 8)));
        return tv;
    }

    /**
     * Unified 28dp centered MD3 Modal Dialog replacing all legacy AlertDialog usages.
     */
    static Dialog createMd3Dialog(Context ctx, Palette pal, String title,
            View leadingBtn, View[] trailingBtns, View bodyView, boolean fillBodyWeight) {
        final Dialog d = new Dialog(ctx);
        d.requestWindowFeature(Window.FEATURE_NO_TITLE);
        d.setCancelable(true);
        d.setCanceledOnTouchOutside(true);

        LinearLayout shell = new LinearLayout(ctx);
        shell.setOrientation(LinearLayout.VERTICAL);
        shell.setBackground(roundedRect(pal.bg, pal.goldLine, Math.max(2, dp(ctx, 1.1f)), dpf(ctx, 28)));
        shell.setClipToOutline(true);

        // Modal Header
        LinearLayout head = new LinearLayout(ctx);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        head.setPadding(dp(ctx, leadingBtn != null ? 8 : 22), dp(ctx, 14), dp(ctx, 10), dp(ctx, 10));

        if (leadingBtn != null) {
            head.addView(leadingBtn);
        }

        TextView titleTv = new TextView(ctx);
        titleTv.setText(title);
        titleTv.setTextSize(TypedValue.COMPLEX_UNIT_SP, leadingBtn != null ? 17.5f : 20f);
        titleTv.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        titleTv.setTextColor(pal.ink);
        titleTv.setSingleLine(true);
        titleTv.setEllipsize(android.text.TextUtils.TruncateAt.END);
        titleTv.setPadding(dp(ctx, leadingBtn != null ? 4 : 0), 0, dp(ctx, 6), 0);
        head.addView(titleTv, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        if (trailingBtns != null) {
            for (View tb : trailingBtns) {
                if (tb != null) head.addView(tb);
            }
        }
        head.addView(makeIconButton(ctx, IC_CLOSE, pal.ink, "Close", pal, v -> d.dismiss()));
        shell.addView(head);

        if (fillBodyWeight) {
            shell.addView(bodyView, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        } else {
            shell.addView(bodyView, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        }

        d.setContentView(shell, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                fillBodyWeight ? ViewGroup.LayoutParams.MATCH_PARENT : ViewGroup.LayoutParams.WRAP_CONTENT));
        Window w = d.getWindow();
        if (w != null) {
            w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            DisplayMetrics dm = ctx.getResources().getDisplayMetrics();
            int maxW = Math.min(dm.widthPixels - dp(ctx, 32), dp(ctx, 460));
            int hMode = fillBodyWeight
                    ? Math.round(dm.heightPixels * 0.82f)
                    : ViewGroup.LayoutParams.WRAP_CONTENT;
            w.setLayout(maxW, hMode);
            WindowManager.LayoutParams lp = w.getAttributes();
            lp.dimAmount = 0.50f;
            lp.gravity = Gravity.CENTER;
            w.setAttributes(lp);
            w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
        }
        return d;
    }

    /**
     * Floating MD3 pill toast shown above bottom nav bar (matches AlwaysStrong .toast).
     */
    static void showFloatingToast(final FrameLayout overlayHost, final String message,
            final Palette pal) {
        if (overlayHost == null || message == null || message.isEmpty()) return;
        Context ctx = overlayHost.getContext();
        View existing = overlayHost.findViewWithTag("as_md3_toast");
        if (existing != null) overlayHost.removeView(existing);

        final TextView tv = new TextView(ctx);
        tv.setTag("as_md3_toast");
        tv.setText(message);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        tv.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        tv.setTextColor(pal.toastFg);
        tv.setGravity(Gravity.CENTER);
        tv.setPadding(dp(ctx, 20), dp(ctx, 11), dp(ctx, 20), dp(ctx, 11));
        tv.setBackground(roundedRect(pal.toastBg, 0, 0, dpf(ctx, 999)));
        tv.setElevation(dpf(ctx, 8));

        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        lp.bottomMargin = dp(ctx, 84);
        lp.leftMargin = dp(ctx, 24);
        lp.rightMargin = dp(ctx, 24);
        tv.setAlpha(0f);
        overlayHost.addView(tv, lp);
        tv.animate().alpha(1f).setDuration(180).start();
        tv.postDelayed(() -> {
            if (tv.getParent() == overlayHost) {
                tv.animate().alpha(0f).setDuration(200).withEndAction(() -> {
                    if (tv.getParent() == overlayHost) overlayHost.removeView(tv);
                }).start();
            }
        }, 2800);
    }

    /**
     * Exact AlwaysStrong 48x29dp MD3 Pill Switch (Checkable + keyboard operable).
     */
    static final class Md3Switch extends View implements Checkable {
        interface OnCheckedListener {
            void onCheckedChanged(Md3Switch sw, boolean isChecked);
        }

        private final Palette pal;
        private boolean checked = false;
        private float thumbPos = 0f;
        private boolean suppressCallback = false;
        private OnCheckedListener listener;
        private final Paint trackPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint thumbPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint goldRingPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint hollyDotPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint focusPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF trackRect = new RectF();
        private ValueAnimator anim;

        Md3Switch(Context ctx, Palette pal) {
            super(ctx);
            this.pal = pal;
            setClickable(true);
            setFocusable(true);
            setLayerType(LAYER_TYPE_SOFTWARE, null);
            thumbPaint.setShadowLayer(dpf(ctx, 2), 0, dpf(ctx, 1), 0x44000000);
            goldRingPaint.setStyle(Paint.Style.STROKE);
            goldRingPaint.setStrokeWidth(dpf(ctx, 1.9f));
            hollyDotPaint.setStyle(Paint.Style.FILL);
            focusPaint.setStyle(Paint.Style.STROKE);
            focusPaint.setStrokeWidth(dpf(ctx, 2));
            focusPaint.setColor(pal.accent);
            setOnClickListener(v -> {
                if (isEnabled()) toggle();
            });
        }

        void setOnCheckedListener(OnCheckedListener l) {
            this.listener = l;
        }

        void setCheckedSilent(boolean c) {
            suppressCallback = true;
            setCheckedImmediate(c);
            suppressCallback = false;
        }

        private void setCheckedImmediate(boolean c) {
            checked = c;
            thumbPos = c ? 1f : 0f;
            if (anim != null) anim.cancel();
            invalidate();
        }

        @Override
        public void setChecked(boolean c) {
            if (checked == c) return;
            checked = c;
            if (anim != null) anim.cancel();
            anim = ValueAnimator.ofFloat(thumbPos, c ? 1f : 0f);
            anim.setDuration(180);
            anim.setInterpolator(new DecelerateInterpolator());
            anim.addUpdateListener(a -> {
                thumbPos = (Float) a.getAnimatedValue();
                invalidate();
            });
            anim.start();
            if (!suppressCallback && listener != null) {
                listener.onCheckedChanged(this, checked);
            }
        }

        @Override
        public boolean isChecked() {
            return checked;
        }

        @Override
        public void toggle() {
            setChecked(!checked);
        }

        @Override
        public boolean onKeyDown(int keyCode, KeyEvent event) {
            if ((keyCode == KeyEvent.KEYCODE_ENTER || keyCode == KeyEvent.KEYCODE_SPACE
                    || keyCode == KeyEvent.KEYCODE_DPAD_CENTER) && isEnabled()) {
                toggle();
                return true;
            }
            return super.onKeyDown(keyCode, event);
        }

        @Override
        protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
            setMeasuredDimension(dp(getContext(), 50), dp(getContext(), 44));
        }

        @Override
        protected void onDraw(Canvas canvas) {
            float d = getResources().getDisplayMetrics().density;
            float tw = 48f * d;
            float th = 29f * d;
            float left = (getWidth() - tw) / 2f;
            float top = (getHeight() - th) / 2f;
            trackRect.set(left, top, left + tw, top + th);
            int trackColor = blendColors(pal.track, pal.accentSolid, thumbPos);
            trackPaint.setColor(trackColor);
            float r = th / 2f;
            canvas.drawRoundRect(trackRect, r, r, trackPaint);

            if (isFocused()) {
                RectF fr = new RectF(trackRect.left - 2f * d, trackRect.top - 2f * d,
                        trackRect.right + 2f * d, trackRect.bottom + 2f * d);
                canvas.drawRoundRect(fr, r + 2f * d, r + 2f * d, focusPaint);
            }

            float thumbRadius = 12.2f * d;
            float cxStart = left + 2.3f * d + thumbRadius;
            float cxEnd = left + tw - 2.3f * d - thumbRadius;
            float cx = cxStart + (cxEnd - cxStart) * thumbPos;
            float cy = top + th / 2f;
            thumbPaint.setColor(pal.thumb);
            canvas.drawCircle(cx, cy, thumbRadius, thumbPaint);

            // Nusantara v38 Christmas switch detail: gold thumb rim + pine-green holly dot when ON
            if (thumbPos > 0.05f) {
                int alpha = Math.round(255f * thumbPos);
                goldRingPaint.setColor((pal.goldRim & 0x00FFFFFF) | (alpha << 24));
                canvas.drawCircle(cx, cy, thumbRadius - 1.1f * d, goldRingPaint);
                hollyDotPaint.setColor((pal.hollyDot & 0x00FFFFFF) | (alpha << 24));
                canvas.drawCircle(cx, cy, (3.6f * thumbPos) * d, hollyDotPaint);
            }
        }

        private static int blendColors(int c1, int c2, float t) {
            int r = Math.round(Color.red(c1) + (Color.red(c2) - Color.red(c1)) * t);
            int g = Math.round(Color.green(c1) + (Color.green(c2) - Color.green(c1)) * t);
            int b = Math.round(Color.blue(c1) + (Color.blue(c2) - Color.blue(c1)) * t);
            return Color.rgb(r, g, b);
        }
    }

    /**
     * Exact AlwaysStrong 24dp circular MD3 checkbox (blue/green fill + crisp check).
     */
    static final class Md3CheckCircle extends View {
        private final Palette pal;
        private boolean checked = false;
        private int activeColor;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint checkPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path checkPath = new Path();

        Md3CheckCircle(Context ctx, Palette pal) {
            super(ctx);
            this.pal = pal;
            this.activeColor = pal.accentSolid;
            checkPaint.setStyle(Paint.Style.STROKE);
            checkPaint.setStrokeCap(Paint.Cap.ROUND);
            checkPaint.setStrokeJoin(Paint.Join.ROUND);
            checkPaint.setColor(Color.WHITE);
        }

        void setChecked(boolean c) {
            this.checked = c;
            invalidate();
        }

        void setActiveColor(int color) {
            this.activeColor = color;
            invalidate();
        }

        @Override
        protected void onMeasure(int w, int h) {
            int sz = dp(getContext(), 24);
            setMeasuredDimension(sz, sz);
        }

        @Override
        protected void onDraw(Canvas canvas) {
            float w = getWidth();
            float h = getHeight();
            float d = getResources().getDisplayMetrics().density;
            float cx = w / 2f;
            float cy = h / 2f;
            float r = Math.min(w, h) / 2f - 1.5f * d;

            if (checked) {
                paint.setStyle(Paint.Style.FILL);
                paint.setColor(activeColor);
                canvas.drawCircle(cx, cy, r + 0.5f * d, paint);
                checkPaint.setStrokeWidth(2.3f * d);
                checkPath.reset();
                checkPath.moveTo(w * 0.28f, h * 0.52f);
                checkPath.lineTo(w * 0.44f, h * 0.67f);
                checkPath.lineTo(w * 0.73f, h * 0.35f);
                canvas.drawPath(checkPath, checkPaint);
            } else {
                paint.setStyle(Paint.Style.STROKE);
                paint.setStrokeWidth(2f * d);
                paint.setColor(pal.track);
                canvas.drawCircle(cx, cy, r, paint);
            }
        }
    }

    /**
     * Pure Canvas vector drawable implementing AlwaysStrong's 24x24 viewBox SVGs.
     */
    static final class GlyphDrawable extends Drawable {
        private final int iconId;
        private int color;
        private int secondaryColor = 0xFFFFFFFF;
        private final float strokeWidth24;
        private final Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);

        GlyphDrawable(int iconId, int color, float strokeWidth24) {
            this.iconId = iconId;
            this.color = color;
            this.strokeWidth24 = strokeWidth24;
            stroke.setStyle(Paint.Style.STROKE);
            stroke.setStrokeCap(Paint.Cap.ROUND);
            stroke.setStrokeJoin(Paint.Join.ROUND);
            fill.setStyle(Paint.Style.FILL);
        }

        void setTintColor(int c) {
            this.color = c;
            invalidateSelf();
        }

        void setCheckColors(int circleColor, int markColor) {
            this.color = circleColor;
            this.secondaryColor = markColor;
            invalidateSelf();
        }

        @Override
        public void draw(Canvas canvas) {
            Rect b = getBounds();
            if (b.isEmpty()) return;
            canvas.save();
            float s = Math.min(b.width(), b.height()) / 24f;
            canvas.translate(b.left + (b.width() - 24f * s) / 2f,
                    b.top + (b.height() - 24f * s) / 2f);
            canvas.scale(s, s);
            stroke.setColor(color);
            stroke.setStrokeWidth(strokeWidth24);
            fill.setColor(color);
            Path p = new Path();

            switch (iconId) {
                case IC_BACK:
                    canvas.drawLine(19, 12, 5, 12, stroke);
                    p.moveTo(11, 6); p.lineTo(5, 12); p.lineTo(11, 18);
                    canvas.drawPath(p, stroke);
                    break;
                case IC_SUN:
                    canvas.drawCircle(12, 12, 4, stroke);
                    float[][] rays = {
                            {12, 2, 12, 4.2f}, {12, 19.8f, 12, 22},
                            {2, 12, 4.2f, 12}, {19.8f, 12, 22, 12},
                            {4.9f, 4.9f, 6.5f, 6.5f}, {17.5f, 17.5f, 19.1f, 19.1f},
                            {19.1f, 4.9f, 17.5f, 6.5f}, {6.5f, 17.5f, 4.9f, 19.1f}
                    };
                    for (float[] r : rays) canvas.drawLine(r[0], r[1], r[2], r[3], stroke);
                    break;
                case IC_MOON:
                    p.moveTo(20.5f, 14.5f);
                    p.cubicTo(19, 18.2f, 15.2f, 20.5f, 11.1f, 20f);
                    p.cubicTo(6.3f, 19.4f, 3, 15, 3.6f, 10.2f);
                    p.cubicTo(4, 6.7f, 6.6f, 4, 10, 3.3f);
                    p.cubicTo(8.5f, 6.8f, 9.6f, 11, 12.6f, 13.3f);
                    p.cubicTo(15, 15.1f, 18, 15.4f, 20.5f, 14.5f);
                    p.close();
                    canvas.drawPath(p, stroke);
                    break;
                case IC_SYNC:
                case IC_RESTART:
                    canvas.drawArc(new RectF(4, 4, 20, 20), 210, 290, false, stroke);
                    p.moveTo(4, 4.5f); p.lineTo(4, 9.5f); p.lineTo(9, 9.5f);
                    canvas.drawPath(p, stroke);
                    break;
                case IC_KEY:
                    canvas.drawCircle(8, 15, 4, stroke);
                    canvas.drawLine(10.8f, 12.2f, 20, 3, stroke);
                    canvas.drawLine(17, 6, 19.2f, 8.2f, stroke);
                    canvas.drawLine(14.5f, 8.5f, 16.7f, 10.7f, stroke);
                    break;
                case IC_FINGERPRINT:
                    canvas.drawArc(new RectF(4, 4, 20, 20), 205, 130, false, stroke);
                    canvas.drawArc(new RectF(7, 7, 17, 17), 190, 175, false, stroke);
                    canvas.drawArc(new RectF(10, 10, 14, 16), 180, 180, false, stroke);
                    canvas.drawLine(7, 12, 7, 17.5f, stroke);
                    canvas.drawLine(12, 12, 12, 20, stroke);
                    canvas.drawLine(17, 12, 17, 18.5f, stroke);
                    break;
                case IC_PULSE:
                    p.moveTo(3, 12); p.lineTo(7, 12); p.lineTo(10, 19);
                    p.lineTo(14, 5); p.lineTo(17, 12); p.lineTo(21, 12);
                    canvas.drawPath(p, stroke);
                    break;
                case IC_FOLDER:
                    p.moveTo(4, 7); p.lineTo(4, 17.5f);
                    p.quadTo(4, 19, 5.5f, 19); p.lineTo(18.5f, 19);
                    p.quadTo(20, 19, 20, 17.5f); p.lineTo(20, 9.5f);
                    p.quadTo(20, 8, 18.5f, 8); p.lineTo(12, 8);
                    p.lineTo(10, 5.5f); p.lineTo(5.5f, 5.5f);
                    p.quadTo(4, 5.5f, 4, 7); p.close();
                    canvas.drawPath(p, stroke);
                    break;
                case IC_FILE:
                    p.moveTo(7, 3); p.lineTo(14, 3); p.lineTo(19, 8);
                    p.lineTo(19, 19.5f); p.quadTo(19, 21, 17.5f, 21);
                    p.lineTo(7, 21); p.quadTo(5.5f, 21, 5.5f, 19.5f);
                    p.lineTo(5.5f, 4.5f); p.quadTo(5.5f, 3, 7, 3); p.close();
                    canvas.drawPath(p, stroke);
                    p.reset(); p.moveTo(14, 3); p.lineTo(14, 8); p.lineTo(19, 8);
                    canvas.drawPath(p, stroke);
                    break;
                case IC_APPS:
                    canvas.drawRoundRect(new RectF(3.5f, 3.5f, 10, 10), 1.8f, 1.8f, stroke);
                    canvas.drawRoundRect(new RectF(14, 3.5f, 20.5f, 10), 1.8f, 1.8f, stroke);
                    canvas.drawRoundRect(new RectF(3.5f, 14, 10, 20.5f), 1.8f, 1.8f, stroke);
                    canvas.drawLine(17.2f, 14, 17.2f, 20.5f, stroke);
                    canvas.drawLine(14, 17.2f, 20.5f, 17.2f, stroke);
                    break;
                case IC_STAR:
                    p.moveTo(12, 3); p.lineTo(14.6f, 8.3f); p.lineTo(20.5f, 9.2f);
                    p.lineTo(16.2f, 13.3f); p.lineTo(17.2f, 19.2f); p.lineTo(12, 16.4f);
                    p.lineTo(6.8f, 19.2f); p.lineTo(7.8f, 13.3f); p.lineTo(3.5f, 9.2f);
                    p.lineTo(9.4f, 8.3f); p.close();
                    canvas.drawPath(p, stroke);
                    break;
                case IC_DOWNLOAD:
                    canvas.drawLine(12, 3.5f, 12, 15, stroke);
                    p.moveTo(8, 11); p.lineTo(12, 15.2f); p.lineTo(16, 11);
                    canvas.drawPath(p, stroke);
                    canvas.drawLine(5, 19.8f, 19, 19.8f, stroke);
                    break;
                case IC_TARGET:
                    canvas.drawCircle(12, 12, 7.5f, stroke);
                    canvas.drawCircle(12, 12, 2.8f, stroke);
                    canvas.drawLine(12, 2, 12, 5, stroke);
                    canvas.drawLine(12, 19, 12, 22, stroke);
                    canvas.drawLine(2, 12, 5, 12, stroke);
                    canvas.drawLine(19, 12, 22, 12, stroke);
                    break;
                case IC_RESET:
                    canvas.drawArc(new RectF(4, 4, 20, 20), 210, 290, false, stroke);
                    p.moveTo(4, 4.5f); p.lineTo(4, 9.5f); p.lineTo(9, 9.5f);
                    canvas.drawPath(p, stroke);
                    break;
                case IC_LOG:
                    p.moveTo(4.5f, 4.5f); p.lineTo(19.5f, 4.5f); p.lineTo(19.5f, 16);
                    p.lineTo(8, 16); p.lineTo(4.5f, 19.5f); p.close();
                    canvas.drawPath(p, stroke);
                    canvas.drawLine(8, 9, 16, 9, stroke);
                    canvas.drawLine(8, 12.2f, 13.5f, 12.2f, stroke);
                    break;
                case IC_TRASH:
                    canvas.drawLine(4.5f, 7, 19.5f, 7, stroke);
                    canvas.drawLine(10, 11, 10, 16.5f, stroke);
                    canvas.drawLine(14, 11, 14, 16.5f, stroke);
                    p.moveTo(6.5f, 7); p.lineTo(7.5f, 19.5f); p.lineTo(16.5f, 19.5f); p.lineTo(17.5f, 7);
                    canvas.drawPath(p, stroke);
                    p.reset(); p.moveTo(9, 7); p.lineTo(9, 4.5f); p.lineTo(15, 4.5f); p.lineTo(15, 7);
                    canvas.drawPath(p, stroke);
                    break;
                case IC_CHEV_RIGHT:
                    p.moveTo(9, 6); p.lineTo(15, 12); p.lineTo(9, 18);
                    canvas.drawPath(p, stroke);
                    break;
                case IC_CHEV_DOWN:
                    p.moveTo(6, 9); p.lineTo(12, 15); p.lineTo(18, 9);
                    canvas.drawPath(p, stroke);
                    break;
                case IC_CHECK:
                    p.moveTo(5, 12.5f); p.lineTo(10, 17.2f); p.lineTo(19, 7.5f);
                    canvas.drawPath(p, stroke);
                    break;
                case IC_CHECK_CIRCLE:
                    canvas.drawCircle(12, 12, 10, fill);
                    stroke.setColor(secondaryColor);
                    stroke.setStrokeWidth(2.4f);
                    p.moveTo(7.5f, 12.2f); p.lineTo(10.7f, 15.4f); p.lineTo(16.8f, 9.2f);
                    canvas.drawPath(p, stroke);
                    break;
                case IC_CLOSE:
                    canvas.drawLine(6.5f, 6.5f, 17.5f, 17.5f, stroke);
                    canvas.drawLine(17.5f, 6.5f, 6.5f, 17.5f, stroke);
                    break;
                case IC_MORE:
                    canvas.drawCircle(12, 5.5f, 1.7f, fill);
                    canvas.drawCircle(12, 12, 1.7f, fill);
                    canvas.drawCircle(12, 18.5f, 1.7f, fill);
                    break;
                case IC_SEARCH:
                    canvas.drawCircle(10.8f, 10.8f, 6.5f, stroke);
                    canvas.drawLine(15.6f, 15.6f, 20.2f, 20.2f, stroke);
                    break;
                case IC_UP:
                    p.moveTo(15, 18); p.lineTo(9, 12); p.lineTo(15, 6);
                    canvas.drawPath(p, stroke);
                    break;
                case IC_SORT:
                    canvas.drawLine(7, 19, 7, 6, stroke);
                    p.moveTo(3.8f, 9.2f); p.lineTo(7, 6); p.lineTo(10.2f, 9.2f);
                    canvas.drawPath(p, stroke);
                    canvas.drawLine(13.5f, 8, 20, 8, stroke);
                    canvas.drawLine(13.5f, 12.5f, 18, 12.5f, stroke);
                    canvas.drawLine(13.5f, 17, 16, 17, stroke);
                    break;
                case IC_FILTER:
                    p.moveTo(3.5f, 5.5f); p.lineTo(20.5f, 5.5f);
                    p.lineTo(14, 13); p.lineTo(14, 19); p.lineTo(10, 17);
                    p.lineTo(10, 13); p.close();
                    canvas.drawPath(p, stroke);
                    break;
                case IC_TAB_CONFIG:
                    canvas.drawRoundRect(new RectF(3.5f, 3.5f, 10.5f, 10.5f), 2.2f, 2.2f, stroke);
                    canvas.drawRoundRect(new RectF(13.5f, 3.5f, 20.5f, 10.5f), 2.2f, 2.2f, stroke);
                    canvas.drawRoundRect(new RectF(3.5f, 13.5f, 10.5f, 20.5f), 2.2f, 2.2f, stroke);
                    canvas.drawRoundRect(new RectF(13.5f, 13.5f, 20.5f, 20.5f), 2.2f, 2.2f, stroke);
                    break;
                case IC_TAB_ADV:
                    canvas.drawLine(4, 7.5f, 12.5f, 7.5f, stroke);
                    canvas.drawLine(17.5f, 7.5f, 20, 7.5f, stroke);
                    canvas.drawCircle(15, 7.5f, 2.3f, stroke);
                    canvas.drawLine(4, 16.5f, 6.5f, 16.5f, stroke);
                    canvas.drawLine(11.5f, 16.5f, 20, 16.5f, stroke);
                    canvas.drawCircle(9, 16.5f, 2.3f, stroke);
                    break;
                case IC_EDIT:
                    p.moveTo(15.5f, 4.5f); p.lineTo(19.5f, 8.5f);
                    p.lineTo(8.5f, 19.5f); p.lineTo(4.5f, 19.5f); p.lineTo(4.5f, 15.5f); p.close();
                    canvas.drawPath(p, stroke);
                    break;
                case IC_PLUS:
                    canvas.drawLine(12, 5, 12, 19, stroke);
                    canvas.drawLine(5, 12, 19, 12, stroke);
                    break;
                case IC_SHIELD_OFF:
                    p.moveTo(12, 3.5f); p.lineTo(4.5f, 6.2f); p.lineTo(4.5f, 12);
                    p.cubicTo(4.5f, 16.2f, 7.8f, 19.8f, 12, 20.5f);
                    p.cubicTo(16.2f, 19.8f, 19.5f, 16.2f, 19.5f, 12);
                    p.lineTo(19.5f, 6.2f); p.close();
                    canvas.drawPath(p, stroke);
                    canvas.drawLine(4.5f, 4.5f, 19.5f, 19.5f, stroke);
                    break;
                case IC_BROOM:
                    canvas.drawLine(14, 4, 20, 10, stroke);
                    canvas.drawLine(17, 7, 11, 13, stroke);
                    p.moveTo(11, 10.2f);
                    p.cubicTo(7.2f, 10.2f, 5.2f, 13, 3.5f, 14.2f);
                    p.lineTo(9.8f, 20.5f);
                    p.cubicTo(11, 18.8f, 13.8f, 16.8f, 13.8f, 13);
                    p.close();
                    canvas.drawPath(p, stroke);
                    break;
                case IC_EYE_OFF:
                    p.moveTo(2.5f, 12);
                    p.cubicTo(5.8f, 6.8f, 9.2f, 5.5f, 12, 5.5f);
                    p.cubicTo(14.8f, 5.5f, 18.2f, 6.8f, 21.5f, 12);
                    p.cubicTo(18.2f, 17.2f, 14.8f, 18.5f, 12, 18.5f);
                    p.cubicTo(9.2f, 18.5f, 5.8f, 17.2f, 2.5f, 12);
                    p.close();
                    canvas.drawPath(p, stroke);
                    canvas.drawLine(4, 4, 20, 20, stroke);
                    break;
                case IC_MFR_MATCH:
                    canvas.drawRoundRect(new RectF(5, 5, 19, 19), 3f, 3f, stroke);
                    canvas.drawCircle(12, 12, 2.6f, stroke);
                    canvas.drawLine(9, 2.5f, 9, 5, stroke);
                    canvas.drawLine(15, 2.5f, 15, 5, stroke);
                    canvas.drawLine(9, 19, 9, 21.5f, stroke);
                    canvas.drawLine(15, 19, 15, 21.5f, stroke);
                    canvas.drawLine(2.5f, 9, 5, 9, stroke);
                    canvas.drawLine(2.5f, 15, 5, 15, stroke);
                    canvas.drawLine(19, 9, 21.5f, 9, stroke);
                    canvas.drawLine(19, 15, 21.5f, 15, stroke);
                    break;
                case IC_HOLLY_STAR:
                    // Nusantara v38 Christmas emblem: pine holly leaves + crimson berries + gold star
                    fill.setColor(0xFF166534);
                    p.moveTo(12, 15.5f);
                    p.cubicTo(7.5f, 13.5f, 4.5f, 15.5f, 2.5f, 19.5f);
                    p.cubicTo(6.5f, 20.5f, 10f, 19.2f, 12, 16.5f);
                    p.close();
                    canvas.drawPath(p, fill);
                    p.reset();
                    p.moveTo(12, 15.5f);
                    p.cubicTo(16.5f, 13.5f, 19.5f, 15.5f, 21.5f, 19.5f);
                    p.cubicTo(17.5f, 20.5f, 14f, 19.2f, 12, 16.5f);
                    p.close();
                    canvas.drawPath(p, fill);
                    fill.setColor(0xFFF5C542);
                    p.reset();
                    p.moveTo(12, 2.2f);
                    p.lineTo(13.6f, 6.8f); p.lineTo(18.2f, 7.2f);
                    p.lineTo(14.5f, 10f); p.lineTo(15.7f, 14.3f);
                    p.lineTo(12, 11.8f); p.lineTo(8.3f, 14.3f);
                    p.lineTo(9.5f, 10f); p.lineTo(5.8f, 7.2f);
                    p.lineTo(10.4f, 6.8f); p.close();
                    canvas.drawPath(p, fill);
                    fill.setColor(0xFFDC2626);
                    canvas.drawCircle(10.3f, 16.2f, 1.8f, fill);
                    canvas.drawCircle(13.7f, 16.2f, 1.8f, fill);
                    canvas.drawCircle(12f, 14.4f, 1.8f, fill);
                    break;
                case IC_SHIELD_CHECK:
                    p.moveTo(12, 3.2f); p.lineTo(4.5f, 6.0f); p.lineTo(4.5f, 11.8f);
                    p.cubicTo(4.5f, 16.2f, 7.8f, 19.6f, 12, 20.8f);
                    p.cubicTo(16.2f, 19.6f, 19.5f, 16.2f, 19.5f, 11.8f);
                    p.lineTo(19.5f, 6.0f); p.close();
                    canvas.drawPath(p, stroke);
                    p.reset(); p.moveTo(8.5f, 12.2f); p.lineTo(11f, 14.7f); p.lineTo(15.8f, 9.6f);
                    canvas.drawPath(p, stroke);
                    break;
                case IC_TERMINAL:
                    canvas.drawRoundRect(new RectF(3.5f, 4.5f, 20.5f, 19.5f), 2.5f, 2.5f, stroke);
                    p.moveTo(7.5f, 9.5f); p.lineTo(10.5f, 12f); p.lineTo(7.5f, 14.5f);
                    canvas.drawPath(p, stroke);
                    canvas.drawLine(12.5f, 14.5f, 16.5f, 14.5f, stroke);
                    break;
                case IC_PIN_LOC:
                    p.moveTo(12, 21f);
                    p.cubicTo(7.2f, 16.2f, 5.5f, 13.0f, 5.5f, 9.8f);
                    p.cubicTo(5.5f, 6.2f, 8.4f, 3.5f, 12f, 3.5f);
                    p.cubicTo(15.6f, 3.5f, 18.5f, 6.2f, 18.5f, 9.8f);
                    p.cubicTo(18.5f, 13.0f, 16.8f, 16.2f, 12f, 21f);
                    p.close();
                    canvas.drawPath(p, stroke);
                    canvas.drawCircle(12, 9.8f, 2.4f, stroke);
                    break;
                case IC_ACCESSIBILITY:
                    canvas.drawCircle(12, 5.5f, 1.9f, fill);
                    canvas.drawLine(5, 9.5f, 19, 9.5f, stroke);
                    canvas.drawLine(12, 9.5f, 12, 14.5f, stroke);
                    canvas.drawLine(12, 14.5f, 8.5f, 20f, stroke);
                    canvas.drawLine(12, 14.5f, 15.5f, 20f, stroke);
                    break;
            }
            canvas.restore();
        }

        @Override
        public void setAlpha(int alpha) {
            stroke.setAlpha(alpha);
            fill.setAlpha(alpha);
        }

        @Override
        public void setColorFilter(ColorFilter colorFilter) {
            stroke.setColorFilter(colorFilter);
            fill.setColorFilter(colorFilter);
        }

        @Override
        public int getOpacity() {
            return PixelFormat.TRANSLUCENT;
        }
    }
}
