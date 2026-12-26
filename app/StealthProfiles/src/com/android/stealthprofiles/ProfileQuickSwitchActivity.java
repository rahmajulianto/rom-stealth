package com.android.stealthprofiles;

import android.app.Activity;
import android.app.Dialog;
import android.content.Intent;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Build;
import android.os.Bundle;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.util.HashMap;
import java.util.Map;

/**
 * Sleek bottom-sheet profile picker triggered automatically when tapping an
 * enrolled app icon on the Home screen / App Drawer or pinned shortcut.
 */
public class ProfileQuickSwitchActivity extends Activity {
    private UiKit ui;
    private String mPkg;
    private String mLabel;
    private String mActiveProfile = "default";
    private LinearLayout mListContainer;
    private LinearLayout mBusyRow;
    private TextView mBusyText;
    private TextView mSubtitle;
    private TextView mBtnNew;
    private boolean mBusy = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        ui = new UiKit(this);
        super.onCreate(savedInstanceState);

        mPkg = getIntent().getStringExtra("pkg");
        if (TextUtils.isEmpty(mPkg)) {
            finish();
            return;
        }

        Drawable appIcon = null;
        mLabel = getIntent().getStringExtra("label");
        try {
            if (TextUtils.isEmpty(mLabel)) {
                mLabel = getPackageManager().getApplicationLabel(
                        getPackageManager().getApplicationInfo(mPkg, 0)).toString();
            }
            appIcon = getPackageManager().getApplicationIcon(mPkg);
        } catch (Throwable ignored) {}
        if (TextUtils.isEmpty(mLabel)) mLabel = mPkg;

        Window w = getWindow();
        if (w != null) {
            w.setLayout(WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT);
            w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            w.setStatusBarColor(Color.TRANSPARENT);
            w.setNavigationBarColor(ui.bg);
            WindowManager.LayoutParams lp = w.getAttributes();
            lp.dimAmount = ui.dark ? 0.65f : 0.45f;
            w.setAttributes(lp);
            if (Build.VERSION.SDK_INT >= 26) {
                int flags = w.getDecorView().getSystemUiVisibility();
                if (ui.dark) flags &= ~View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
                else flags |= View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
                w.getDecorView().setSystemUiVisibility(flags);
            }
        }

        FrameLayout backdrop = new FrameLayout(this);
        backdrop.setBackgroundColor(Color.TRANSPARENT);
        backdrop.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!mBusy) finish(); }
        });

        // Edge-to-edge modern bottom sheet (rounded top corners only)
        LinearLayout sheet = new LinearLayout(this);
        sheet.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable sheetBg = new GradientDrawable();
        sheetBg.setColor(ui.bg);
        float topR = ui.dp(28);
        sheetBg.setCornerRadii(new float[] { topR, topR, topR, topR, 0f, 0f, 0f, 0f });
        if (ui.dark) {
            sheetBg.setStroke(ui.dp(1), ui.divider);
        }
        sheet.setBackground(sheetBg);
        sheet.setElevation(ui.dp(16));
        sheet.setPadding(ui.dp(20), ui.dp(12), ui.dp(20), ui.dp(24));
        sheet.setClickable(true);

        // Centered pill handle
        View handle = new View(this);
        handle.setBackground(ui.roundedSurface(ui.dark ? 0xFF3E444D : 0xFFD5DCE2, 0, 3));
        LinearLayout.LayoutParams hlp = new LinearLayout.LayoutParams(ui.dp(40), ui.dp(4));
        hlp.gravity = Gravity.CENTER_HORIZONTAL;
        hlp.bottomMargin = ui.dp(18);
        sheet.addView(handle, hlp);

        // Header: App Icon + Title/Subtitle + Settings button
        LinearLayout hdr = new LinearLayout(this);
        hdr.setOrientation(LinearLayout.HORIZONTAL);
        hdr.setGravity(Gravity.CENTER_VERTICAL);
        if (appIcon != null) {
            FrameLayout iconFrame = new FrameLayout(this);
            iconFrame.setBackground(ui.roundedSurface(ui.cardBg, ui.chipBorder, 14));
            iconFrame.setPadding(ui.dp(6), ui.dp(6), ui.dp(6), ui.dp(6));
            ImageView iv = new ImageView(this);
            iv.setImageDrawable(appIcon);
            iconFrame.addView(iv, new FrameLayout.LayoutParams(ui.dp(34), ui.dp(34)));
            LinearLayout.LayoutParams ilp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            ilp.rightMargin = ui.dp(14);
            hdr.addView(iconFrame, ilp);
        }

        LinearLayout titles = new LinearLayout(this);
        titles.setOrientation(LinearLayout.VERTICAL);
        TextView tvTitle = new TextView(this);
        tvTitle.setText(mLabel);
        tvTitle.setTextColor(ui.textPrimary);
        tvTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 19);
        tvTitle.setTypeface(null, Typeface.BOLD);
        tvTitle.setSingleLine(true);
        tvTitle.setEllipsize(TextUtils.TruncateAt.END);
        titles.addView(tvTitle);

        mSubtitle = new TextView(this);
        mSubtitle.setText("Choose profile to open");
        mSubtitle.setTextColor(ui.textSecondary);
        mSubtitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        mSubtitle.setPadding(0, ui.dp(2), 0, 0);
        titles.addView(mSubtitle);
        hdr.addView(titles, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView btnSettings = new TextView(this);
        btnSettings.setText("Manage");
        btnSettings.setTextColor(ui.textPrimary);
        btnSettings.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        btnSettings.setTypeface(null, Typeface.BOLD);
        btnSettings.setPadding(ui.dp(14), ui.dp(8), ui.dp(14), ui.dp(8));
        btnSettings.setBackground(makeRippleCard(ui.cardBg, ui.chipBorder, 20));
        btnSettings.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                if (mBusy) return;
                Intent i = new Intent(ProfileQuickSwitchActivity.this, AppProfileDetailActivity.class);
                i.putExtra("pkg", mPkg);
                i.putExtra("label", mLabel);
                startActivity(i);
                finish();
            }
        });
        hdr.addView(btnSettings);
        sheet.addView(hdr);

        // Subtle divider
        View div = new View(this);
        div.setBackgroundColor(ui.divider);
        LinearLayout.LayoutParams dlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ui.dp(1));
        dlp.topMargin = ui.dp(16);
        dlp.bottomMargin = ui.dp(14);
        sheet.addView(div, dlp);

        // Busy row
        mBusyRow = new LinearLayout(this);
        mBusyRow.setOrientation(LinearLayout.HORIZONTAL);
        mBusyRow.setGravity(Gravity.CENTER_VERTICAL);
        mBusyRow.setPadding(ui.dp(4), ui.dp(4), ui.dp(4), ui.dp(10));
        mBusyRow.setVisibility(View.GONE);
        mBusyRow.addView(new ProgressBar(this, null, android.R.attr.progressBarStyleSmall));
        mBusyText = new TextView(this);
        mBusyText.setTextColor(ui.accentSoftText);
        mBusyText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        mBusyText.setTypeface(null, Typeface.BOLD);
        mBusyText.setPadding(ui.dp(10), 0, 0, 0);
        mBusyRow.addView(mBusyText);
        sheet.addView(mBusyRow);

        // Scrollable profile list (bounded height so sheet stays crisp)
        ScrollView sv = new ScrollView(this);
        sv.setOverScrollMode(View.OVER_SCROLL_NEVER);
        mListContainer = new LinearLayout(this);
        mListContainer.setOrientation(LinearLayout.VERTICAL);
        sv.addView(mListContainer);
        LinearLayout.LayoutParams svLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        svLp.weight = 1f;
        sheet.addView(sv, svLp);

        // Full-width primary "+ New Profile" CTA
        mBtnNew = new TextView(this);
        mBtnNew.setText("+ New Profile");
        mBtnNew.setTextColor(ui.onAccent);
        mBtnNew.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        mBtnNew.setTypeface(null, Typeface.BOLD);
        mBtnNew.setGravity(Gravity.CENTER);
        mBtnNew.setMinHeight(ui.dp(48));
        mBtnNew.setPadding(ui.dp(18), ui.dp(12), ui.dp(18), ui.dp(12));
        mBtnNew.setBackground(makeRippleCard(ui.accent, 0, 24));
        mBtnNew.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!mBusy) showQuickCreateDialog(); }
        });
        LinearLayout.LayoutParams nLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        nLp.topMargin = ui.dp(10);
        sheet.addView(mBtnNew, nLp);

        FrameLayout.LayoutParams slp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM);
        backdrop.addView(sheet, slp);
        setContentView(backdrop);

        loadProfiles();
    }

    private Drawable makeRippleCard(int fillColor, int strokeColor, int radiusDp) {
        GradientDrawable bg = new GradientDrawable();
        bg.setCornerRadius(ui.dp(radiusDp));
        bg.setColor(fillColor);
        if (strokeColor != 0) {
            bg.setStroke(ui.dp(1), strokeColor);
        }
        GradientDrawable mask = new GradientDrawable();
        mask.setCornerRadius(ui.dp(radiusDp));
        mask.setColor(0xFFFFFFFF);
        return new RippleDrawable(ColorStateList.valueOf(ui.ripple), bg, mask);
    }

    private void setBusy(boolean busy, String msg) {
        mBusy = busy;
        mBusyRow.setVisibility(busy ? View.VISIBLE : View.GONE);
        if (msg != null) mBusyText.setText(msg);
        if (mBtnNew != null) mBtnNew.setAlpha(busy ? 0.5f : 1.0f);
    }

    private void loadProfiles() {
        setBusy(true, "Loading profiles...");
        new Thread(new Runnable() {
            @Override public void run() {
                final String raw = ProfileBridge.exec(ProfileQuickSwitchActivity.this, "status " + mPkg);
                final Map<String, String> st = ProfileBridge.parseKv(raw);
                runOnUiThread(new Runnable() {
                    @Override public void run() {
                        setBusy(false, null);
                        bindProfiles(st);
                    }
                });
            }
        }).start();
    }

    private void bindProfiles(Map<String, String> st) {
        mListContainer.removeAllViews();
        mActiveProfile = st.containsKey("ACTIVE") ? st.get("ACTIVE") : "default";
        String profs = st.containsKey("PROFILES") ? st.get("PROFILES") : "default";
        String activeModel = st.containsKey("MODEL") ? st.get("MODEL") : "Stock";

        // Parse per-profile device models from PROFILE_META
        Map<String, String> modelMap = new HashMap<String, String>();
        String meta = st.get("PROFILE_META");
        if (!TextUtils.isEmpty(meta)) {
            for (String entry : meta.split(";")) {
                String[] parts = entry.split("\\|");
                if (parts.length >= 2) {
                    modelMap.put(parts[0].trim(), parts[1].trim());
                }
            }
        }

        String[] arr = profs.split(",");
        int count = 0;
        for (String p : arr) {
            if (!p.trim().isEmpty()) count++;
        }
        mSubtitle.setText(count + (count == 1 ? " profile" : " profiles") + " • Tap to launch");

        for (String rawName : arr) {
            final String pname = rawName.trim();
            if (pname.isEmpty()) continue;
            final boolean isActive = pname.equals(mActiveProfile);
            String pModel = modelMap.containsKey(pname) ? modelMap.get(pname) : (isActive ? activeModel : "Isolated");

            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setPadding(ui.dp(14), ui.dp(14), ui.dp(14), ui.dp(14));
            row.setBackground(makeRippleCard(
                    isActive ? ui.accentSoftBg : ui.cardBg,
                    isActive ? ui.accent : ui.chipBorder,
                    18));
            LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            rlp.bottomMargin = ui.dp(10);

            // Clean circular avatar badge (replaces mismatched green RadioButton)
            TextView avatar = new TextView(this);
            avatar.setGravity(Gravity.CENTER);
            avatar.setText(isActive ? "\u2713" : pname.substring(0, 1).toUpperCase(java.util.Locale.US));
            avatar.setTextColor(isActive ? ui.onAccent : ui.textSecondary);
            avatar.setTextSize(TypedValue.COMPLEX_UNIT_SP, isActive ? 15 : 14);
            avatar.setTypeface(null, Typeface.BOLD);
            GradientDrawable avBg = new GradientDrawable();
            avBg.setShape(GradientDrawable.OVAL);
            avBg.setColor(isActive ? ui.accent : ui.neutralPillBg);
            avatar.setBackground(avBg);
            LinearLayout.LayoutParams avLp = new LinearLayout.LayoutParams(ui.dp(36), ui.dp(36));
            avLp.rightMargin = ui.dp(12);
            row.addView(avatar, avLp);

            LinearLayout info = new LinearLayout(this);
            info.setOrientation(LinearLayout.VERTICAL);

            TextView tvName = new TextView(this);
            tvName.setText(pname);
            tvName.setTextColor(ui.textPrimary);
            tvName.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
            tvName.setTypeface(null, Typeface.BOLD);
            tvName.setSingleLine(true);
            tvName.setEllipsize(TextUtils.TruncateAt.END);
            info.addView(tvName);

            TextView tvSub = new TextView(this);
            tvSub.setText(pModel + (isActive ? " • Active" : ""));
            tvSub.setTextColor(isActive ? ui.accentSoftText : ui.textSecondary);
            tvSub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
            tvSub.setSingleLine(true);
            tvSub.setEllipsize(TextUtils.TruncateAt.END);
            tvSub.setPadding(0, ui.dp(2), 0, 0);
            info.addView(tvSub);

            row.addView(info, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

            TextView actionPill = new TextView(this);
            actionPill.setText(isActive ? "Open" : "Switch");
            actionPill.setTextColor(isActive ? ui.onAccent : ui.textPrimary);
            actionPill.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
            actionPill.setTypeface(null, Typeface.BOLD);
            actionPill.setPadding(ui.dp(14), ui.dp(7), ui.dp(14), ui.dp(7));
            actionPill.setBackground(ui.roundedSurface(
                    isActive ? ui.accent : ui.neutralPillBg, 0, 16));
            row.addView(actionPill);

            row.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) {
                    if (mBusy) return;
                    if (isActive) {
                        launchTargetApp();
                    } else {
                        switchAndLaunch(pname);
                    }
                }
            });
            mListContainer.addView(row, rlp);
        }
    }

    private void switchAndLaunch(final String targetProfile) {
        setBusy(true, "Switching to '" + targetProfile + "'...");
        new Thread(new Runnable() {
            @Override public void run() {
                final String res = ProfileBridge.exec(
                        ProfileQuickSwitchActivity.this, "switch " + mPkg + " " + targetProfile);
                runOnUiThread(new Runnable() {
                    @Override public void run() {
                        if (res != null && res.startsWith("ERR:")) {
                            setBusy(false, null);
                            Toast.makeText(ProfileQuickSwitchActivity.this, res, Toast.LENGTH_LONG).show();
                        } else {
                            launchTargetApp();
                        }
                    }
                });
            }
        }).start();
    }

    private void showQuickCreateDialog() {
        final Dialog dlg = new Dialog(this);
        dlg.requestWindowFeature(Window.FEATURE_NO_TITLE);

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(ui.roundedSurface(ui.dialogBg, ui.dark ? ui.chipBorder : 0, 24));
        card.setPadding(ui.dp(22), ui.dp(22), ui.dp(22), ui.dp(20));

        TextView title = new TextView(this);
        title.setText("New Profile");
        title.setTextColor(ui.textPrimary);
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 19);
        title.setTypeface(null, Typeface.BOLD);
        card.addView(title);

        TextView sub = new TextView(this);
        sub.setText("Create an isolated container for " + mLabel);
        sub.setTextColor(ui.textSecondary);
        sub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        sub.setPadding(0, ui.dp(4), 0, ui.dp(16));
        card.addView(sub);

        final EditText et = new EditText(this);
        et.setHint("Profile name (e.g. acc2, work)");
        et.setHintTextColor(ui.textSecondary);
        et.setTextColor(ui.textPrimary);
        et.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        et.setSingleLine(true);
        et.setBackground(ui.roundedSurface(ui.cardBg, ui.chipBorder, 14));
        et.setPadding(ui.dp(14), ui.dp(12), ui.dp(14), ui.dp(12));
        LinearLayout.LayoutParams etLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        etLp.bottomMargin = ui.dp(18);
        card.addView(et, etLp);

        LinearLayout btnRow = new LinearLayout(this);
        btnRow.setOrientation(LinearLayout.HORIZONTAL);
        btnRow.setGravity(Gravity.END);

        TextView btnCancel = new TextView(this);
        btnCancel.setText("Cancel");
        btnCancel.setTextColor(ui.textPrimary);
        btnCancel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        btnCancel.setTypeface(null, Typeface.BOLD);
        btnCancel.setGravity(Gravity.CENTER);
        btnCancel.setPadding(ui.dp(18), ui.dp(11), ui.dp(18), ui.dp(11));
        btnCancel.setBackground(makeRippleCard(ui.cardBg, ui.chipBorder, 20));
        btnCancel.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { dlg.dismiss(); }
        });
        LinearLayout.LayoutParams cLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cLp.rightMargin = ui.dp(10);
        btnRow.addView(btnCancel, cLp);

        TextView btnCreate = new TextView(this);
        btnCreate.setText("Create & Open");
        btnCreate.setTextColor(ui.onAccent);
        btnCreate.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        btnCreate.setTypeface(null, Typeface.BOLD);
        btnCreate.setGravity(Gravity.CENTER);
        btnCreate.setPadding(ui.dp(20), ui.dp(11), ui.dp(20), ui.dp(11));
        btnCreate.setBackground(makeRippleCard(ui.accent, 0, 20));
        btnCreate.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                final String name = et.getText().toString().trim().replaceAll("[^a-zA-Z0-9_-]", "");
                if (name.isEmpty()) {
                    Toast.makeText(ProfileQuickSwitchActivity.this, "Invalid profile name", Toast.LENGTH_SHORT).show();
                    return;
                }
                dlg.dismiss();
                setBusy(true, "Creating '" + name + "'...");
                new Thread(new Runnable() {
                    @Override public void run() {
                        final String res = ProfileBridge.exec(
                                ProfileQuickSwitchActivity.this,
                                "create " + mPkg + " " + name + " pixel6 1");
                        runOnUiThread(new Runnable() {
                            @Override public void run() {
                                if (res != null && res.startsWith("ERR:")) {
                                    setBusy(false, null);
                                    Toast.makeText(ProfileQuickSwitchActivity.this, res, Toast.LENGTH_LONG).show();
                                } else {
                                    switchAndLaunch(name);
                                }
                            }
                        });
                    }
                }).start();
            }
        });
        btnRow.addView(btnCreate);
        card.addView(btnRow);

        FrameLayout outer = new FrameLayout(this);
        outer.setPadding(ui.dp(24), 0, ui.dp(24), 0);
        outer.addView(card, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        dlg.setContentView(outer);
        Window dw = dlg.getWindow();
        if (dw != null) {
            dw.setBackgroundDrawableResource(android.R.color.transparent);
            dw.setLayout(WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.WRAP_CONTENT);
            dw.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE);
        }
        dlg.show();
        et.requestFocus();
    }

    private void launchTargetApp() {
        Intent li = getPackageManager().getLaunchIntentForPackage(mPkg);
        if (li != null) {
            li.putExtra("rom_stealth_direct_launch", true);
            li.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
            startActivity(li);
        } else {
            Toast.makeText(this, "No launchable activity for " + mPkg, Toast.LENGTH_SHORT).show();
        }
        finish();
    }
}
