package com.android.stealthprofiles;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Build;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.widget.LinearLayout;
import android.widget.TextView;

public final class UiKit {
    public final boolean dark;
    public final int bg;
    public final int cardBg;
    public final int chipWhiteBg;
    public final int chipBorder;
    public final int textPrimary;
    public final int textSecondary;
    public final int accent;
    public final int onAccent;
    public final int accentSoftBg;
    public final int accentSoftText;
    public final int neutralPillBg;
    public final int neutralPillText;
    public final int danger;
    public final int onDanger;
    public final int dangerSoftBg;
    public final int errorBg;
    public final int errorText;
    public final int divider;
    public final int ripple;
    public final int dialogBg;

    private final Context mCtx;

    public UiKit(Context ctx) {
        mCtx = ctx;
        int uiMode = ctx.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK;
        this.dark = (uiMode == Configuration.UI_MODE_NIGHT_YES);
        if (dark) {
            bg = 0xFF121316;
            cardBg = 0xFF1C1F24;
            chipWhiteBg = 0xFF262A31;
            chipBorder = 0xFF31363F;
            textPrimary = 0xFFF1F3F5;
            textSecondary = 0xFFA2ABB5;
            accent = 0xFF4DB6AC;
            onAccent = 0xFF05201D;
            accentSoftBg = 0xFF163330;
            accentSoftText = 0xFF80CBC4;
            neutralPillBg = 0xFF262A31;
            neutralPillText = 0xFFD0D6DC;
            danger = 0xFFEF5350;
            onDanger = 0xFF2A0707;
            dangerSoftBg = 0xFF3A1A1A;
            errorBg = 0xFF331818;
            errorText = 0xFFFFB4AB;
            divider = 0xFF262A30;
            ripple = 0x2AFFFFFF;
            dialogBg = 0xFF1E2228;
        } else {
            bg = 0xFFFFFFFF;
            cardBg = 0xFFF2F5F8;
            chipWhiteBg = 0xFFFFFFFF;
            chipBorder = 0xFFE3E8EE;
            textPrimary = 0xFF1B1E22;
            textSecondary = 0xFF5F6872;
            accent = 0xFF00796B;
            onAccent = 0xFFFFFFFF;
            accentSoftBg = 0xFFD9F2EC;
            accentSoftText = 0xFF00695C;
            neutralPillBg = 0xFFE9EEF2;
            neutralPillText = 0xFF454E57;
            danger = 0xFFC62828;
            onDanger = 0xFFFFFFFF;
            dangerSoftBg = 0xFFFDE8E8;
            errorBg = 0xFFFDECEA;
            errorText = 0xFF93000A;
            divider = 0xFFECEFF2;
            ripple = 0x1A000000;
            dialogBg = 0xFFFFFFFF;
        }
    }

    public int dp(int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, mCtx.getResources().getDisplayMetrics());
    }

    public void configureWindow(Activity act) {
        act.requestWindowFeature(Window.FEATURE_NO_TITLE);
        Window w = act.getWindow();
        w.setStatusBarColor(bg);
        w.setNavigationBarColor(bg);
        if (Build.VERSION.SDK_INT >= 23) {
            int flags = w.getDecorView().getSystemUiVisibility();
            if (dark) flags &= ~View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            else flags |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            if (Build.VERSION.SDK_INT >= 26) {
                if (dark) flags &= ~View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
                else flags |= View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
            }
            w.getDecorView().setSystemUiVisibility(flags);
        }
    }

    public LinearLayout makeTopBar(final Activity act, String title, String subtitle) {
        LinearLayout bar = new LinearLayout(act);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setBackgroundColor(bg);
        bar.setMinimumHeight(dp(58));
        bar.setPadding(dp(4), dp(4), dp(16), dp(4));

        BackArrowView back = new BackArrowView(act, textPrimary, dp(2));
        back.setContentDescription("Navigate up");
        back.setClickable(true);
        back.setFocusable(true);
        GradientDrawable mask = new GradientDrawable();
        mask.setShape(GradientDrawable.OVAL);
        mask.setColor(0xFFFFFFFF);
        back.setBackground(new RippleDrawable(ColorStateList.valueOf(ripple), null, mask));
        back.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { act.finish(); }
        });
        bar.addView(back, new LinearLayout.LayoutParams(dp(48), dp(48)));

        LinearLayout titles = new LinearLayout(act);
        titles.setOrientation(LinearLayout.VERTICAL);
        titles.setPadding(dp(4), 0, dp(8), 0);

        TextView tvTitle = new TextView(act);
        tvTitle.setText(title);
        tvTitle.setTextColor(textPrimary);
        tvTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 20);
        tvTitle.setTypeface(null, Typeface.BOLD);
        tvTitle.setSingleLine(true);
        tvTitle.setEllipsize(TextUtils.TruncateAt.END);
        titles.addView(tvTitle);

        if (subtitle != null && !subtitle.isEmpty()) {
            TextView tvSub = new TextView(act);
            tvSub.setText(subtitle);
            tvSub.setTextColor(textSecondary);
            tvSub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
            tvSub.setSingleLine(true);
            tvSub.setEllipsize(TextUtils.TruncateAt.END);
            titles.addView(tvSub);
        }

        bar.addView(titles, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        return bar;
    }

    public View makeDivider() {
        View v = new View(mCtx);
        v.setBackgroundColor(divider);
        v.setLayoutParams(new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(1)));
        return v;
    }

    public GradientDrawable roundedSurface(int fillColor, int strokeColor, int radiusDp) {
        GradientDrawable gd = new GradientDrawable();
        gd.setCornerRadius(dp(radiusDp));
        gd.setColor(fillColor);
        if (strokeColor != 0) gd.setStroke(dp(1), strokeColor);
        return gd;
    }

    public TextView makeSectionHeader(String text) {
        TextView tv = new TextView(mCtx);
        tv.setText(text);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        tv.setTypeface(null, Typeface.BOLD);
        tv.setTextColor(textSecondary);
        tv.setLetterSpacing(0.06f);
        tv.setPadding(dp(20), dp(18), dp(20), dp(8));
        return tv;
    }

    // Soft pastel pill badge matching CEOS 11.3 ROM Stealth "ACTIVE" badge
    public TextView makeSoftBadge(String text, boolean active) {
        TextView tv = new TextView(mCtx);
        tv.setText(text);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        tv.setTypeface(null, Typeface.BOLD);
        tv.setLetterSpacing(0.04f);
        tv.setPadding(dp(12), dp(5), dp(12), dp(5));
        tv.setTextColor(active ? accentSoftText : neutralPillText);
        tv.setBackground(roundedSurface(active ? accentSoftBg : neutralPillBg, 0, 14));
        return tv;
    }

    // White info pill inside the CEOS hero card (like "SELinux Enforcing", "VFS & Prop Hide")
    public LinearLayout makeInfoChip(String label, String value, boolean mono) {
        LinearLayout chip = new LinearLayout(mCtx);
        chip.setOrientation(LinearLayout.VERTICAL);
        chip.setGravity(Gravity.CENTER_VERTICAL);
        chip.setPadding(dp(14), dp(10), dp(14), dp(10));
        chip.setBackground(roundedSurface(chipWhiteBg, dark ? chipBorder : 0, 16));

        TextView tvLbl = new TextView(mCtx);
        tvLbl.setText(label);
        tvLbl.setTextColor(textSecondary);
        tvLbl.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        tvLbl.setSingleLine(true);
        chip.addView(tvLbl);

        TextView tvVal = new TextView(mCtx);
        tvVal.setText(value);
        tvVal.setTextColor(textPrimary);
        tvVal.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        tvVal.setTypeface(mono ? Typeface.MONOSPACE : Typeface.DEFAULT, Typeface.BOLD);
        tvVal.setSingleLine(true);
        tvVal.setEllipsize(TextUtils.TruncateAt.END);
        chip.addView(tvVal);

        return chip;
    }

    // MD3 Pill Buttons: primary (filled accent), tonal (soft accent), neutral (soft grey), danger (filled red)
    public TextView makePillButton(String label, int style) {
        TextView btn = new TextView(mCtx);
        btn.setText(label);
        btn.setGravity(Gravity.CENTER);
        btn.setSingleLine(true);
        btn.setEllipsize(TextUtils.TruncateAt.END);
        btn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        btn.setTypeface(null, Typeface.BOLD);
        btn.setMinimumHeight(dp(46));
        btn.setPadding(dp(18), dp(10), dp(18), dp(10));
        btn.setClickable(true);
        btn.setFocusable(true);

        int fill, txt, rpl;
        if (style == 1) { // Primary filled
            fill = accent; txt = onAccent; rpl = 0x33FFFFFF;
        } else if (style == 2) { // Tonal accent
            fill = accentSoftBg; txt = accentSoftText; rpl = ripple;
        } else if (style == 3) { // Destructive filled
            fill = danger; txt = onDanger; rpl = 0x33FFFFFF;
        } else if (style == 4) { // Destructive tonal
            fill = dangerSoftBg; txt = danger; rpl = ripple;
        } else { // Neutral tonal
            fill = neutralPillBg; txt = neutralPillText; rpl = ripple;
        }
        btn.setTextColor(txt);
        GradientDrawable shape = roundedSurface(fill, 0, 24);
        btn.setBackground(new RippleDrawable(ColorStateList.valueOf(rpl), shape, shape));
        return btn;
    }

    public LinearLayout makeErrorBanner(String message, String retryLabel, View.OnClickListener onRetry) {
        LinearLayout box = new LinearLayout(mCtx);
        box.setOrientation(LinearLayout.HORIZONTAL);
        box.setGravity(Gravity.CENTER_VERTICAL);
        box.setPadding(dp(16), dp(12), dp(12), dp(12));
        box.setBackground(roundedSurface(errorBg, danger, 16));

        TextView tv = new TextView(mCtx);
        tv.setText(message);
        tv.setTextColor(errorText);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        box.addView(tv, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        if (retryLabel != null && onRetry != null) {
            TextView act = makePillButton(retryLabel, 4);
            act.setMinimumHeight(dp(36));
            act.setPadding(dp(14), dp(6), dp(14), dp(6));
            act.setOnClickListener(onRetry);
            box.addView(act);
        }
        return box;
    }

    // Custom MD3 Dialog (28dp rounded corners, crisp padding, styled pill buttons)
    public AlertDialog showMd3Dialog(
            Activity act,
            String title,
            String message,
            View customBody,
            String positiveLabel,
            boolean destructive,
            final Runnable onPositive) {
        LinearLayout container = new LinearLayout(act);
        container.setOrientation(LinearLayout.VERTICAL);
        container.setPadding(dp(24), dp(22), dp(24), dp(20));
        container.setBackground(roundedSurface(dialogBg, dark ? chipBorder : 0, 28));

        TextView tvTitle = new TextView(act);
        tvTitle.setText(title);
        tvTitle.setTextColor(textPrimary);
        tvTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 20);
        tvTitle.setTypeface(null, Typeface.BOLD);
        container.addView(tvTitle);

        if (message != null && !message.isEmpty()) {
            TextView tvMsg = new TextView(act);
            tvMsg.setText(message);
            tvMsg.setTextColor(textSecondary);
            tvMsg.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
            tvMsg.setLineSpacing(dp(2), 1.0f);
            tvMsg.setPadding(0, dp(10), 0, dp(6));
            container.addView(tvMsg);
        }

        if (customBody != null) {
            LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            blp.topMargin = dp(12);
            container.addView(customBody, blp);
        }

        LinearLayout btnRow = new LinearLayout(act);
        btnRow.setOrientation(LinearLayout.HORIZONTAL);
        btnRow.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        btnRow.setPadding(0, dp(20), 0, 0);

        final AlertDialog dlg = new AlertDialog.Builder(act)
            .setView(container)
            .create();

        TextView btnCancel = makePillButton("Cancel", 0);
        btnCancel.setMinimumHeight(dp(42));
        btnCancel.setPadding(dp(18), dp(8), dp(18), dp(8));
        btnCancel.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { dlg.dismiss(); }
        });
        LinearLayout.LayoutParams cLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cLp.rightMargin = dp(10);
        btnRow.addView(btnCancel, cLp);

        if (positiveLabel != null && onPositive != null) {
            TextView btnOk = makePillButton(positiveLabel, destructive ? 3 : 1);
            btnOk.setMinimumHeight(dp(42));
            btnOk.setPadding(dp(20), dp(8), dp(20), dp(8));
            btnOk.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) {
                    dlg.dismiss();
                    onPositive.run();
                }
            });
            btnRow.addView(btnOk);
        }

        container.addView(btnRow);
        dlg.show();
        if (dlg.getWindow() != null) {
            dlg.getWindow().setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        }
        return dlg;
    }

    private static final class BackArrowView extends View {
        private final Paint mPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path mPath = new Path();

        BackArrowView(Context ctx, int color, int strokePx) {
            super(ctx);
            mPaint.setColor(color);
            mPaint.setStyle(Paint.Style.STROKE);
            mPaint.setStrokeWidth(strokePx);
            mPaint.setStrokeCap(Paint.Cap.ROUND);
            mPaint.setStrokeJoin(Paint.Join.ROUND);
        }

        @Override
        protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            float cx = getWidth() * 0.5f;
            float cy = getHeight() * 0.5f;
            float s = Math.min(getWidth(), getHeight()) * 0.17f;
            mPath.reset();
            mPath.moveTo(cx + s, cy);
            mPath.lineTo(cx - s, cy);
            mPath.moveTo(cx - s * 0.15f, cy - s * 0.85f);
            mPath.lineTo(cx - s, cy);
            mPath.lineTo(cx - s * 0.15f, cy + s * 0.85f);
            canvas.drawPath(mPath, mPaint);
        }
    }
}
