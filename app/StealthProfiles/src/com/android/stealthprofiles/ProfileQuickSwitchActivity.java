package com.android.stealthprofiles;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.DialogInterface;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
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
import android.widget.RadioButton;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * Lightweight translucent bottom-sheet profile picker triggered directly when
 * tapping a target app icon on the Home screen / App Drawer or pinned shortcut.
 */
public class ProfileQuickSwitchActivity extends Activity {
    private UiKit ui;
    private String mPkg;
    private String mLabel;
    private String mActiveProfile = "default";
    private final List<String> mProfiles = new ArrayList<String>();
    private LinearLayout mListContainer;
    private LinearLayout mBusyRow;
    private TextView mBusyText;
    private TextView mSubtitle;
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
            WindowManager.LayoutParams lp = w.getAttributes();
            lp.dimAmount = 0.55f;
            w.setAttributes(lp);
        }

        FrameLayout backdrop = new FrameLayout(this);
        backdrop.setBackgroundColor(Color.TRANSPARENT);
        backdrop.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!mBusy) finish(); }
        });

        LinearLayout sheet = new LinearLayout(this);
        sheet.setOrientation(LinearLayout.VERTICAL);
        sheet.setBackground(ui.roundedSurface(ui.bg, 0, 26));
        sheet.setPadding(ui.dp(20), ui.dp(14), ui.dp(20), ui.dp(20));
        sheet.setClickable(true);

        // Drag handle
        View handle = new View(this);
        handle.setBackground(ui.roundedSurface(ui.divider, 0, 4));
        LinearLayout.LayoutParams hlp = new LinearLayout.LayoutParams(ui.dp(38), ui.dp(4));
        hlp.gravity = Gravity.CENTER_HORIZONTAL;
        hlp.bottomMargin = ui.dp(14);
        sheet.addView(handle, hlp);

        // Header
        LinearLayout hdr = new LinearLayout(this);
        hdr.setOrientation(LinearLayout.HORIZONTAL);
        hdr.setGravity(Gravity.CENTER_VERTICAL);
        if (appIcon != null) {
            ImageView iv = new ImageView(this);
            iv.setImageDrawable(appIcon);
            LinearLayout.LayoutParams ilp = new LinearLayout.LayoutParams(ui.dp(42), ui.dp(42));
            ilp.rightMargin = ui.dp(12);
            hdr.addView(iv, ilp);
        }
        LinearLayout titles = new LinearLayout(this);
        titles.setOrientation(LinearLayout.VERTICAL);
        TextView tvTitle = new TextView(this);
        tvTitle.setText(mLabel);
        tvTitle.setTextColor(ui.textPrimary);
        tvTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        tvTitle.setTypeface(null, Typeface.BOLD);
        tvTitle.setSingleLine(true);
        tvTitle.setEllipsize(TextUtils.TruncateAt.END);
        titles.addView(tvTitle);

        mSubtitle = new TextView(this);
        mSubtitle.setText("Choose profile to launch");
        mSubtitle.setTextColor(ui.textSecondary);
        mSubtitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        titles.addView(mSubtitle);
        hdr.addView(titles, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView btnManage = ui.makePillButton("Manage", 0);
        btnManage.setPadding(ui.dp(14), ui.dp(8), ui.dp(14), ui.dp(8));
        btnManage.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                if (mBusy) return;
                Intent i = new Intent(ProfileQuickSwitchActivity.this, AppProfileDetailActivity.class);
                i.putExtra("pkg", mPkg);
                i.putExtra("label", mLabel);
                startActivity(i);
                finish();
            }
        });
        hdr.addView(btnManage);
        sheet.addView(hdr);

        // Busy row
        mBusyRow = new LinearLayout(this);
        mBusyRow.setOrientation(LinearLayout.HORIZONTAL);
        mBusyRow.setGravity(Gravity.CENTER_VERTICAL);
        mBusyRow.setPadding(0, ui.dp(10), 0, ui.dp(4));
        mBusyRow.setVisibility(View.GONE);
        mBusyRow.addView(new ProgressBar(this, null, android.R.attr.progressBarStyleSmall));
        mBusyText = new TextView(this);
        mBusyText.setTextColor(ui.accentSoftText);
        mBusyText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        mBusyText.setPadding(ui.dp(10), 0, 0, 0);
        mBusyRow.addView(mBusyText);
        sheet.addView(mBusyRow);

        // Scrollable profile list
        ScrollView sv = new ScrollView(this);
        mListContainer = new LinearLayout(this);
        mListContainer.setOrientation(LinearLayout.VERTICAL);
        mListContainer.setPadding(0, ui.dp(12), 0, ui.dp(12));
        sv.addView(mListContainer);
        LinearLayout.LayoutParams svLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        svLp.weight = 1f;
        sheet.addView(sv, svLp);

        // Footer action row: + New Profile | Cancel
        LinearLayout footer = new LinearLayout(this);
        footer.setOrientation(LinearLayout.HORIZONTAL);
        footer.setPadding(0, ui.dp(6), 0, 0);

        TextView btnNew = ui.makePillButton("+ New Profile", 1);
        btnNew.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!mBusy) showQuickCreateDialog(); }
        });
        LinearLayout.LayoutParams f1 = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        f1.rightMargin = ui.dp(10);
        footer.addView(btnNew, f1);

        TextView btnCancel = ui.makePillButton("Cancel", 0);
        btnCancel.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!mBusy) finish(); }
        });
        footer.addView(btnCancel, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 0.7f));
        sheet.addView(footer);

        FrameLayout.LayoutParams slp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM);
        slp.setMargins(ui.dp(12), ui.dp(48), ui.dp(12), ui.dp(18));
        backdrop.addView(sheet, slp);
        setContentView(backdrop);

        loadProfiles();
    }

    private void setBusy(boolean busy, String msg) {
        mBusy = busy;
        mBusyRow.setVisibility(busy ? View.VISIBLE : View.GONE);
        if (msg != null) mBusyText.setText(msg);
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
        mProfiles.clear();
        mActiveProfile = st.containsKey("ACTIVE") ? st.get("ACTIVE") : "default";
        String profs = st.containsKey("PROFILES") ? st.get("PROFILES") : "default";
        String model = st.containsKey("MODEL") ? st.get("MODEL") : "Stock";
        mSubtitle.setText("Active: " + mActiveProfile + " • " + model);

        for (String rawName : profs.split(",")) {
            final String pname = rawName.trim();
            if (pname.isEmpty()) continue;
            mProfiles.add(pname);
            final boolean isActive = pname.equals(mActiveProfile);

            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setPadding(ui.dp(14), ui.dp(12), ui.dp(14), ui.dp(12));
            row.setBackground(ui.roundedSurface(isActive ? ui.accentSoftBg : ui.cardBg, 0, 16));
            LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            rlp.bottomMargin = ui.dp(8);

            RadioButton rb = new RadioButton(this);
            rb.setChecked(isActive);
            rb.setClickable(false);
            rb.setFocusable(false);
            row.addView(rb);

            TextView tvName = new TextView(this);
            tvName.setText(pname);
            tvName.setTextColor(ui.textPrimary);
            tvName.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
            tvName.setTypeface(null, isActive ? Typeface.BOLD : Typeface.NORMAL);
            tvName.setPadding(ui.dp(10), 0, ui.dp(8), 0);
            row.addView(tvName, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

            TextView badge = ui.makeSoftBadge(isActive ? "LAUNCH" : "SWITCH", isActive);
            row.addView(badge);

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
        final EditText et = new EditText(this);
        et.setHint("Profile name (e.g. acc2, work)");
        et.setSingleLine(true);
        LinearLayout wrap = new LinearLayout(this);
        wrap.setOrientation(LinearLayout.VERTICAL);
        wrap.setPadding(ui.dp(20), ui.dp(12), ui.dp(20), ui.dp(4));
        wrap.addView(et);

        new AlertDialog.Builder(this)
                .setTitle("Create & Launch Profile")
                .setView(wrap)
                .setPositiveButton("Create & Launch", new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface d, int w) {
                        final String name = et.getText().toString().trim().replaceAll("[^a-zA-Z0-9_-]", "");
                        if (name.isEmpty()) {
                            Toast.makeText(ProfileQuickSwitchActivity.this, "Invalid profile name", Toast.LENGTH_SHORT).show();
                            return;
                        }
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
                })
                .setNegativeButton("Cancel", null)
                .show();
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
