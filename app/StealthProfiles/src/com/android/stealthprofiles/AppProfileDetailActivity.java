package com.android.stealthprofiles;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.os.Build;
import android.os.Bundle;
import android.content.Intent;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.ArrayAdapter;
import android.widget.CheckBox;
import android.widget.CompoundButton;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.RadioButton;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

public class AppProfileDetailActivity extends Activity {
    private static final int REQ_PICK_PRESET = 101;
    private static final int REQ_PICK_FOR_CREATE = 102;

    private UiKit ui;
    private String mPkg;
    private String mLabel;
    private int mUid;
    private String mActiveProfile = "default";
    private String mCurrentPreset = "stock";
    private String mPendingCreatePresetKey = "auto";
    private String mPendingCreatePresetLabel = "Auto (Match Host Android)";
    private TextView mTvCreatePresetVal;
    private final List<String> mExistingProfiles = new ArrayList<String>();

    private TextView mHeroBadge;
    private TextView mHeroSub;
    private LinearLayout mChipGrid;
    private LinearLayout mBusyBar;
    private TextView mBusyText;
    private LinearLayout mErrorBox;
    private LinearLayout mProfileList;
    private Switch mSwNative;
    private Switch mSwHideApps;
    private Switch mSwStrictApps;
    private Switch mSwClip;
    private Switch mSwGoogleAccounts;
    private Switch mSwCustomTabs;
    private Switch mSwStorage;
    private TextView mTvInstallerVal;
    private String mCurrentInstaller = "system";
    private TextView mBtnNewProfile;
    private TextView mBtnPreset;
    private TextView mBtnRegen;
    private TextView mBtnBackupTar;
    private TextView mBtnRestoreTar;
    private TextView mBtnClean;
    private TextView mBtnLaunch;
    private boolean mSuppressEvents = false;
    private boolean mBusy = false;

    private static String getHostHardwareLabel() {
        String board = Build.BOARD;
        String hw = Build.HARDWARE;
        if (!TextUtils.isEmpty(board) && !"unknown".equalsIgnoreCase(board)) {
            return board.toUpperCase(java.util.Locale.US);
        }
        if (!TextUtils.isEmpty(hw) && !"unknown".equalsIgnoreCase(hw)) {
            return hw.toUpperCase(java.util.Locale.US);
        }
        return "STOCK";
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        ui = new UiKit(this);
        ui.configureWindow(this);
        super.onCreate(savedInstanceState);

        mPkg = getIntent().getStringExtra("pkg");
        mLabel = getIntent().getStringExtra("label");
        mUid = getIntent().getIntExtra("uid", 0);
        if (mPkg == null) { finish(); return; }
        if (mUid <= 0 || TextUtils.isEmpty(mLabel)) {
            try {
                android.content.pm.ApplicationInfo ai = getPackageManager().getApplicationInfo(mPkg, 0);
                if (mUid <= 0) mUid = ai.uid;
                if (TextUtils.isEmpty(mLabel)) mLabel = getPackageManager().getApplicationLabel(ai).toString();
            } catch (Throwable ignored) {}
        }

        Drawable appIcon = null;
        try { appIcon = getPackageManager().getApplicationIcon(mPkg); } catch (Throwable ignored) {}

        LinearLayout outer = new LinearLayout(this);
        outer.setOrientation(LinearLayout.VERTICAL);
        outer.setBackgroundColor(ui.bg);

        outer.addView(ui.makeTopBar(this, mLabel != null ? mLabel : mPkg, null));
        outer.addView(ui.makeDivider());

        // Busy indicator bar (hidden when idle)
        mBusyBar = new LinearLayout(this);
        mBusyBar.setOrientation(LinearLayout.HORIZONTAL);
        mBusyBar.setGravity(Gravity.CENTER_VERTICAL);
        mBusyBar.setBackgroundColor(ui.accentSoftBg);
        mBusyBar.setPadding(ui.dp(20), ui.dp(8), ui.dp(20), ui.dp(8));
        mBusyBar.setVisibility(View.GONE);
        mBusyBar.addView(new ProgressBar(this, null, android.R.attr.progressBarStyleSmall));
        mBusyText = new TextView(this);
        mBusyText.setTextColor(ui.accentSoftText);
        mBusyText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        mBusyText.setTypeface(null, Typeface.BOLD);
        mBusyText.setPadding(ui.dp(10), 0, 0, 0);
        mBusyBar.addView(mBusyText);
        outer.addView(mBusyBar);

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(0, ui.dp(14), 0, ui.dp(28));

        // Inline error box
        mErrorBox = new LinearLayout(this);
        mErrorBox.setOrientation(LinearLayout.VERTICAL);
        mErrorBox.setPadding(ui.dp(16), 0, ui.dp(16), ui.dp(12));
        mErrorBox.setVisibility(View.GONE);
        root.addView(mErrorBox);

        // Hero Card (24dp soft surface + App Icon + Badge + 2x2 Identity Chips)
        LinearLayout heroWrap = new LinearLayout(this);
        heroWrap.setOrientation(LinearLayout.VERTICAL);
        heroWrap.setPadding(ui.dp(16), 0, ui.dp(16), ui.dp(16));

        LinearLayout heroCard = new LinearLayout(this);
        heroCard.setOrientation(LinearLayout.VERTICAL);
        heroCard.setPadding(ui.dp(18), ui.dp(18), ui.dp(18), ui.dp(18));
        heroCard.setBackground(ui.roundedSurface(ui.cardBg, 0, 24));

        LinearLayout heroHeader = new LinearLayout(this);
        heroHeader.setOrientation(LinearLayout.HORIZONTAL);
        heroHeader.setGravity(Gravity.CENTER_VERTICAL);

        if (appIcon != null) {
            ImageView iv = new ImageView(this);
            iv.setImageDrawable(appIcon);
            LinearLayout.LayoutParams ilp = new LinearLayout.LayoutParams(ui.dp(46), ui.dp(46));
            ilp.rightMargin = ui.dp(14);
            heroHeader.addView(iv, ilp);
        }

        LinearLayout heroTitles = new LinearLayout(this);
        heroTitles.setOrientation(LinearLayout.VERTICAL);

        TextView tvPkgTitle = new TextView(this);
        tvPkgTitle.setText(mLabel != null ? mLabel : mPkg);
        tvPkgTitle.setTextColor(ui.textPrimary);
        tvPkgTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        tvPkgTitle.setTypeface(null, Typeface.BOLD);
        tvPkgTitle.setSingleLine(true);
        tvPkgTitle.setEllipsize(TextUtils.TruncateAt.END);
        heroTitles.addView(tvPkgTitle);

        mHeroSub = new TextView(this);
        mHeroSub.setText(mPkg + " • UID " + mUid);
        mHeroSub.setTextColor(ui.textSecondary);
        mHeroSub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        mHeroSub.setSingleLine(true);
        mHeroSub.setEllipsize(TextUtils.TruncateAt.END);
        heroTitles.addView(mHeroSub);

        heroHeader.addView(heroTitles, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        mHeroBadge = ui.makeSoftBadge("STOCK", false);
        heroHeader.addView(mHeroBadge);
        heroCard.addView(heroHeader);

        // 2x2 White Identity Chips
        mChipGrid = new LinearLayout(this);
        mChipGrid.setOrientation(LinearLayout.VERTICAL);
        mChipGrid.setPadding(0, ui.dp(14), 0, 0);
        heroCard.addView(mChipGrid);

        heroWrap.addView(heroCard);
        root.addView(heroWrap);
        root.addView(ui.makeDivider());

        // Section 1: Isolated Profiles (Non-Destructive)
        root.addView(ui.makeSectionHeader("ISOLATED PROFILES"));
        mProfileList = new LinearLayout(this);
        mProfileList.setOrientation(LinearLayout.VERTICAL);
        root.addView(mProfileList);

        LinearLayout profBtns = new LinearLayout(this);
        profBtns.setOrientation(LinearLayout.HORIZONTAL);
        profBtns.setPadding(ui.dp(16), ui.dp(12), ui.dp(16), ui.dp(16));

        mBtnNewProfile = ui.makePillButton("+ New Profile", 1);
        mBtnNewProfile.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!mBusy) showCreateDialog(); }
        });
        LinearLayout.LayoutParams b1 = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        b1.rightMargin = ui.dp(10);
        profBtns.addView(mBtnNewProfile, b1);

        mBtnPreset = ui.makePillButton("Device Preset", 2);
        mBtnPreset.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!mBusy) showPresetDialog(); }
        });
        profBtns.addView(mBtnPreset, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        root.addView(profBtns);
        root.addView(ui.makeDivider());

        // Section 2: Privacy Isolation (Native CEOS Settings Preference Rows)
        root.addView(ui.makeSectionHeader("PRIVACY ISOLATION"));
        mSwNative = addSwitchRow(root, "Deep Native Property Sync", "Syncs C/C++ getprop & kernel /proc identity", "DEEP_NATIVE");
        mSwHideApps = addSwitchRow(root, "Isolate Installed Apps", "Enrolls app in ROM Stealth Hide AppList", "HIDE_APPS");
        mSwStrictApps = addSwitchRow(root, "Isolate All User Apps", "Hides all other installed user apps (keeps system & Google Play Services)", "STRICT_APPLIST");
        mSwClip = addSwitchRow(root, "Block Background Clipboard", "Denies READ_CLIPBOARD via AppOps", "CLIP_GUARD");
        mSwGoogleAccounts = addSwitchRow(root, "Isolate Google Accounts", "Hides host com.google accounts & isolates GAID/AppSetId/GSF per profile", "ISOLATE_GOOGLE");
        mSwCustomTabs = addSwitchRow(root, "Isolate Custom Tabs", "Hides Chrome Custom Tabs so web logins stay inside app WebView", "ISOLATE_CUSTOM_TABS");
        mSwStorage = addSwitchRow(root, "Isolate Public Storage", "Blocks shared /sdcard access & MANAGE_EXTERNAL_STORAGE (keeps Android/data & Photo Picker)", "STORAGE_ISOLATION");

        // Install Source row (Play Store / Huawei AppGallery / OEM stores)
        LinearLayout instRow = new LinearLayout(this);
        instRow.setOrientation(LinearLayout.HORIZONTAL);
        instRow.setGravity(Gravity.CENTER_VERTICAL);
        instRow.setMinimumHeight(ui.dp(64));
        instRow.setPadding(ui.dp(20), ui.dp(12), ui.dp(20), ui.dp(12));
        instRow.setClickable(true);
        instRow.setFocusable(true);
        LinearLayout instCol = new LinearLayout(this);
        instCol.setOrientation(LinearLayout.VERTICAL);
        TextView instTitle = new TextView(this);
        instTitle.setText("Install Source (Store)");
        instTitle.setTextColor(ui.textPrimary);
        instTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        instCol.addView(instTitle);
        mTvInstallerVal = new TextView(this);
        mTvInstallerVal.setText("System Default");
        mTvInstallerVal.setTextColor(ui.textSecondary);
        mTvInstallerVal.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        mTvInstallerVal.setPadding(0, ui.dp(2), 0, 0);
        instCol.addView(mTvInstallerVal);
        instRow.addView(instCol, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        TextView instChevron = ui.makeSoftBadge("CHANGE", false);
        instRow.addView(instChevron);
        instRow.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!mBusy) showInstallerDialog(); }
        });
        root.addView(instRow);
        root.addView(ui.makeDivider());

        // Section 3: Quick Actions
        root.addView(ui.makeSectionHeader("ACTIONS"));
        LinearLayout actRow = new LinearLayout(this);
        actRow.setOrientation(LinearLayout.HORIZONTAL);
        actRow.setPadding(ui.dp(16), ui.dp(6), ui.dp(16), ui.dp(8));

        mBtnRegen = ui.makePillButton("Regenerate IDs", 0);
        mBtnRegen.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!mBusy) confirmRegenDialog(); }
        });
        LinearLayout.LayoutParams a1 = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        a1.rightMargin = ui.dp(10);
        actRow.addView(mBtnRegen, a1);

        mBtnLaunch = ui.makePillButton("Launch App", 1);
        mBtnLaunch.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                Intent li = getPackageManager().getLaunchIntentForPackage(mPkg);
                if (li != null) {
                    li.putExtra("rom_stealth_direct_launch", true);
                    startActivity(li);
                } else {
                    Toast.makeText(AppProfileDetailActivity.this, "No launchable activity for this app", Toast.LENGTH_SHORT).show();
                }
            }
        });
        actRow.addView(mBtnLaunch, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        root.addView(actRow);

        LinearLayout pinWrap = new LinearLayout(this);
        pinWrap.setOrientation(LinearLayout.HORIZONTAL);
        pinWrap.setPadding(ui.dp(16), ui.dp(4), ui.dp(16), ui.dp(6));
        TextView btnPin = ui.makePillButton("Pin Quick Switcher to Home", 0);
        btnPin.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!mBusy) pinQuickSwitcherShortcut(); }
        });
        pinWrap.addView(btnPin, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        root.addView(pinWrap);

        LinearLayout bkRow = new LinearLayout(this);
        bkRow.setOrientation(LinearLayout.HORIZONTAL);
        bkRow.setPadding(ui.dp(16), ui.dp(6), ui.dp(16), ui.dp(6));

        mBtnBackupTar = ui.makePillButton("Backup (.tar.gz)", 2);
        mBtnBackupTar.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!mBusy) showBackupTarDialog(); }
        });
        LinearLayout.LayoutParams bk1 = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        bk1.rightMargin = ui.dp(10);
        bkRow.addView(mBtnBackupTar, bk1);

        mBtnRestoreTar = ui.makePillButton("Restore (.tar.gz)", 0);
        mBtnRestoreTar.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!mBusy) showRestoreTarDialog(); }
        });
        bkRow.addView(mBtnRestoreTar, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        root.addView(bkRow);

        LinearLayout cleanWrap = new LinearLayout(this);
        cleanWrap.setOrientation(LinearLayout.HORIZONTAL);
        cleanWrap.setPadding(ui.dp(16), ui.dp(6), ui.dp(16), ui.dp(8));
        mBtnClean = ui.makePillButton("Clean Up Residue & Cache", 4);
        mBtnClean.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!mBusy) confirmCleanupDialog(); }
        });
        cleanWrap.addView(mBtnClean, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        root.addView(cleanWrap);

        scroll.addView(root);
        outer.addView(scroll, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        setContentView(outer);

        refreshState("Loading profile status...");
    }

    private void populateChipGrid(String deviceTxt, String ssaidTxt, String socTxt, String hwTxt) {
        mChipGrid.removeAllViews();

        LinearLayout row1 = new LinearLayout(this);
        row1.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams c1 = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        c1.rightMargin = ui.dp(8);
        row1.addView(ui.makeInfoChip("Device Identity", deviceTxt, false), c1);
        row1.addView(ui.makeInfoChip("SSAID", ssaidTxt, true), new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        LinearLayout.LayoutParams r1Lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        r1Lp.bottomMargin = ui.dp(8);
        mChipGrid.addView(row1, r1Lp);

        LinearLayout row2 = new LinearLayout(this);
        row2.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams c2 = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        c2.rightMargin = ui.dp(8);
        row2.addView(ui.makeInfoChip("Kernel SoC ID", socTxt, true), c2);
        row2.addView(ui.makeInfoChip("Hardware / Boot", hwTxt, false), new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        mChipGrid.addView(row2);
    }

    private Switch addSwitchRow(LinearLayout parent, final String title, String sub, final String key) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinimumHeight(ui.dp(64));
        row.setPadding(ui.dp(20), ui.dp(12), ui.dp(20), ui.dp(12));
        row.setClickable(true);
        row.setFocusable(true);

        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(0, 0, ui.dp(14), 0);

        TextView t1 = new TextView(this);
        t1.setText(title);
        t1.setTextColor(ui.textPrimary);
        t1.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        col.addView(t1);

        TextView t2 = new TextView(this);
        t2.setText(sub);
        t2.setTextColor(ui.textSecondary);
        t2.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        t2.setPadding(0, ui.dp(2), 0, 0);
        col.addView(t2);
        row.addView(col, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        final Switch sw = new Switch(this);
        sw.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            @Override
            public void onCheckedChanged(CompoundButton b, boolean checked) {
                if (mSuppressEvents) return;
                runCtl("set-flag " + mPkg + " " + key + " " + (checked ? "1" : "0"),
                    "Updating " + title + "...",
                    title + ": " + (checked ? "Enabled" : "Disabled"));
            }
        });
        row.addView(sw);

        row.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!mBusy) sw.toggle(); }
        });

        parent.addView(row);
        return sw;
    }

    private void setBusy(boolean busy, String message) {
        mBusy = busy;
        mBusyBar.setVisibility(busy ? View.VISIBLE : View.GONE);
        if (message != null) mBusyText.setText(message);
        float alpha = busy ? 0.5f : 1.0f;
        mBtnNewProfile.setAlpha(alpha);
        mBtnPreset.setAlpha(alpha);
        mBtnRegen.setAlpha(alpha);
        if (mBtnBackupTar != null) mBtnBackupTar.setAlpha(alpha);
        if (mBtnRestoreTar != null) mBtnRestoreTar.setAlpha(alpha);
        if (mBtnClean != null) mBtnClean.setAlpha(alpha);
        mSwNative.setEnabled(!busy);
        mSwHideApps.setEnabled(!busy);
        if (mSwStrictApps != null) mSwStrictApps.setEnabled(!busy);
        mSwClip.setEnabled(!busy);
        if (mSwGoogleAccounts != null) mSwGoogleAccounts.setEnabled(!busy);
        if (mSwCustomTabs != null) mSwCustomTabs.setEnabled(!busy);
        if (mSwStorage != null) mSwStorage.setEnabled(!busy);
    }

    private void showError(String msg) {
        mErrorBox.removeAllViews();
        if (msg == null || msg.isEmpty()) {
            mErrorBox.setVisibility(View.GONE);
            return;
        }
        mErrorBox.addView(ui.makeErrorBanner(msg, "Retry", new View.OnClickListener() {
            @Override public void onClick(View v) { refreshState("Retrying..."); }
        }));
        mErrorBox.setVisibility(View.VISIBLE);
    }

    private void runCtl(final String args, final String busyLabel, final String successToast) {
        setBusy(true, busyLabel);
        showError(null);
        new Thread(new Runnable() {
            @Override
            public void run() {
                final String res = ProfileBridge.exec(AppProfileDetailActivity.this, args);
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        if (res == null || res.startsWith("ERR:")) {
                            setBusy(false, null);
                            showError(res != null ? res.substring(4).trim() : "Unknown IPC error");
                        } else {
                            Toast.makeText(AppProfileDetailActivity.this, successToast, Toast.LENGTH_SHORT).show();
                            refreshState("Refreshing state...");
                        }
                    }
                });
            }
        }).start();
    }

    private void refreshState(String busyLabel) {
        setBusy(true, busyLabel);
        new Thread(new Runnable() {
            @Override
            public void run() {
                final String raw = ProfileBridge.exec(AppProfileDetailActivity.this, "status " + mPkg);
                final boolean failed = (raw == null || raw.startsWith("ERR:"));
                final Map<String, String> st = failed ? null : ProfileBridge.parseKv(raw);
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        setBusy(false, null);
                        if (failed) {
                            showError(raw != null ? raw.substring(4).trim() : "Failed to read profile status");
                            return;
                        }
                        showError(null);
                        bindState(st);
                    }
                });
            }
        }).start();
    }

    private void bindState(Map<String, String> st) {
        mSuppressEvents = true;

        boolean isProtected = "1".equals(st.get("PROTECTED"));
        mActiveProfile = st.containsKey("ACTIVE") ? st.get("ACTIVE") : "default";
        mCurrentPreset = st.containsKey("PRESET") ? st.get("PRESET") : "stock";
        String profs = st.containsKey("PROFILES") ? st.get("PROFILES") : "default";
        String hostModel = !TextUtils.isEmpty(Build.MODEL) ? Build.MODEL : "Android";
        String hostDevice = !TextUtils.isEmpty(Build.DEVICE) ? Build.DEVICE : "generic";
        String hostHw = getHostHardwareLabel();
        String model = (st.containsKey("MODEL") && !TextUtils.isEmpty(st.get("MODEL"))) ? st.get("MODEL") : hostModel;
        String device = (st.containsKey("DEVICE") && !TextUtils.isEmpty(st.get("DEVICE"))) ? st.get("DEVICE") : hostDevice;
        String ssaid = st.containsKey("SSAID") ? st.get("SSAID") : "Stock";
        String soc = st.containsKey("SOC_SERIAL") ? ("0x" + st.get("SOC_SERIAL")) : "Masked (0x0)";
        String ramMb = st.containsKey("RAM_MB") ? st.get("RAM_MB") : "0";
        String cpuHw = (st.containsKey("CPU_HW") && !TextUtils.isEmpty(st.get("CPU_HW"))) ? st.get("CPU_HW") : hostHw;

        mHeroSub.setText("Profile: " + mActiveProfile + " • UID " + mUid);

        boolean spoofed = isProtected && !"stock".equals(mCurrentPreset);
        if (spoofed) {
            mHeroBadge.setText("SPOOFED");
            mHeroBadge.setTextColor(ui.accentSoftText);
            mHeroBadge.setBackground(ui.roundedSurface(ui.accentSoftBg, 0, 14));
        } else if (isProtected) {
            mHeroBadge.setText("ISOLATED");
            mHeroBadge.setTextColor(ui.accentSoftText);
            mHeroBadge.setBackground(ui.roundedSurface(ui.accentSoftBg, 0, 14));
        } else {
            mHeroBadge.setText("STOCK");
            mHeroBadge.setTextColor(ui.neutralPillText);
            mHeroBadge.setBackground(ui.roundedSurface(ui.neutralPillBg, 0, 14));
        }

        String hwShort = cpuHw.replace("Qualcomm_Technologies,_Inc_", "").replace('_', ' ');
        if (!"0".equals(ramMb) && !ramMb.isEmpty()) {
            hwShort = hwShort + " • " + (Integer.parseInt(ramMb) / 1024) + "GB";
        }
        populateChipGrid(
            isProtected ? (model + " (" + device + ")") : (hostModel + " (" + hostDevice + ")"),
            isProtected ? ssaid : "System default",
            soc,
            hwShort
        );

        // Rebuild Profile List rows
        mProfileList.removeAllViews();
        mExistingProfiles.clear();
        String[] arr = profs.split(",");
        for (int idx = 0; idx < arr.length; idx++) {
            final String pname = arr[idx].trim();
            if (pname.isEmpty()) continue;
            mExistingProfiles.add(pname);
            final boolean isActive = pname.equals(mActiveProfile);

            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setMinimumHeight(ui.dp(54));
            row.setPadding(ui.dp(16), ui.dp(8), ui.dp(20), ui.dp(8));
            row.setClickable(true);
            row.setFocusable(true);

            RadioButton rb = new RadioButton(this);
            rb.setChecked(isActive);
            rb.setClickable(false);
            rb.setFocusable(false);
            row.addView(rb);

            LinearLayout col = new LinearLayout(this);
            col.setOrientation(LinearLayout.VERTICAL);
            col.setPadding(ui.dp(10), 0, ui.dp(8), 0);

            TextView tvName = new TextView(this);
            tvName.setText(pname);
            tvName.setTextColor(ui.textPrimary);
            tvName.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
            tvName.setTypeface(null, isActive ? Typeface.BOLD : Typeface.NORMAL);
            col.addView(tvName);

            if (isActive) {
                TextView tvSub = new TextView(this);
                tvSub.setText(model + " • Active data container");
                tvSub.setTextColor(ui.textSecondary);
                tvSub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
                col.addView(tvSub);
            }
            row.addView(col, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

            if (isActive) {
                row.addView(ui.makeSoftBadge("ACTIVE", true));
            } else if (!"default".equals(pname)) {
                TextView btnDel = ui.makePillButton("Delete", 4);
                btnDel.setMinimumHeight(ui.dp(34));
                btnDel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
                btnDel.setPadding(ui.dp(14), dpCompat(6), ui.dp(14), dpCompat(6));
                btnDel.setOnClickListener(new View.OnClickListener() {
                    @Override public void onClick(View v) { if (!mBusy) confirmDeleteProfile(pname); }
                });
                row.addView(btnDel);
            }

            row.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) {
                    if (!mBusy && !isActive) {
                        runCtl("switch " + mPkg + " " + pname,
                            "Switching to '" + pname + "'...",
                            "Switched to " + pname + " (data preserved)");
                    }
                }
            });

            mProfileList.addView(row);
        }

        mSwNative.setChecked("1".equals(st.get("DEEP_NATIVE")));
        mSwHideApps.setChecked("1".equals(st.get("HIDE_APPS")));
        if (mSwStrictApps != null) mSwStrictApps.setChecked(!"0".equals(st.get("STRICT_APPLIST")));
        mSwClip.setChecked("1".equals(st.get("CLIP_GUARD")));
        if (mSwGoogleAccounts != null) mSwGoogleAccounts.setChecked(!"0".equals(st.get("ISOLATE_GOOGLE")));
        if (mSwCustomTabs != null) mSwCustomTabs.setChecked("1".equals(st.get("ISOLATE_CUSTOM_TABS")));
        if (mSwStorage != null) mSwStorage.setChecked(!"0".equals(st.get("STORAGE_ISOLATION")));
        mCurrentInstaller = (st.containsKey("INSTALLER_PKG") && !TextUtils.isEmpty(st.get("INSTALLER_PKG")))
                ? st.get("INSTALLER_PKG") : "system";
        if (mTvInstallerVal != null) {
            mTvInstallerVal.setText(formatInstallerLabel(mCurrentInstaller));
        }

        mSuppressEvents = false;
    }

    private static String formatInstallerLabel(String pkg) {
        if ("com.android.vending".equals(pkg)) return "Google Play Store (com.android.vending)";
        if ("com.huawei.appmarket".equals(pkg)) return "Huawei AppGallery (com.huawei.appmarket)";
        if ("com.xiaomi.mipicks".equals(pkg)) return "Xiaomi GetApps (com.xiaomi.mipicks)";
        if ("com.sec.android.app.samsungapps".equals(pkg)) return "Samsung Galaxy Store (com.sec.android.app.samsungapps)";
        if ("com.heytap.market".equals(pkg)) return "OPPO App Market (com.heytap.market)";
        if ("com.vivo.appstore".equals(pkg)) return "vivo App Store (com.vivo.appstore)";
        if (TextUtils.isEmpty(pkg) || "system".equals(pkg)) return "System Default";
        return pkg;
    }

    private void showInstallerDialog() {
        final String[] labels = new String[] {
            "Google Play Store (com.android.vending)",
            "Huawei AppGallery (com.huawei.appmarket)",
            "Xiaomi GetApps (com.xiaomi.mipicks)",
            "Samsung Galaxy Store (com.sec.android.app.samsungapps)",
            "OPPO App Market (com.heytap.market)",
            "vivo App Store (com.vivo.appstore)",
            "System Default (no override)"
        };
        final String[] values = new String[] {
            "com.android.vending",
            "com.huawei.appmarket",
            "com.xiaomi.mipicks",
            "com.sec.android.app.samsungapps",
            "com.heytap.market",
            "com.vivo.appstore",
            "system"
        };
        int cur = 6;
        for (int i = 0; i < values.length; i++) {
            if (values[i].equals(mCurrentInstaller)) { cur = i; break; }
        }
        new AlertDialog.Builder(this)
                .setTitle("Install Source (getInstallerPackageName)")
                .setSingleChoiceItems(labels, cur, new android.content.DialogInterface.OnClickListener() {
                    @Override public void onClick(android.content.DialogInterface d, int which) {
                        d.dismiss();
                        runCtl("set-flag " + mPkg + " INSTALLER_PKG " + values[which],
                                "Updating install source...",
                                "Install Source: " + labels[which]);
                    }
                })
                .setNegativeButton("Cancel", null)
                .show();
    }

    private void pinQuickSwitcherShortcut() {
        try {
            android.content.pm.ShortcutManager sm = getSystemService(android.content.pm.ShortcutManager.class);
            if (sm == null || !sm.isRequestPinShortcutSupported()) {
                Toast.makeText(this, "Pinned shortcuts not supported by current launcher", Toast.LENGTH_SHORT).show();
                return;
            }
            Intent launch = new Intent(this, ProfileQuickSwitchActivity.class);
            launch.setAction("com.android.stealthprofiles.ACTION_QUICK_SWITCH");
            launch.putExtra("pkg", mPkg);
            launch.putExtra("label", mLabel);

            android.graphics.drawable.Icon icon = null;
            try {
                Drawable d = getPackageManager().getApplicationIcon(mPkg);
                int sz = ui.dp(48);
                android.graphics.Bitmap bmp = android.graphics.Bitmap.createBitmap(sz, sz, android.graphics.Bitmap.Config.ARGB_8888);
                android.graphics.Canvas c = new android.graphics.Canvas(bmp);
                d.setBounds(0, 0, sz, sz);
                d.draw(c);
                icon = android.graphics.drawable.Icon.createWithBitmap(bmp);
            } catch (Throwable ignored) {}

            android.content.pm.ShortcutInfo.Builder b = new android.content.pm.ShortcutInfo.Builder(
                    this, "stealth_qs_" + mPkg)
                    .setShortLabel((mLabel != null ? mLabel : mPkg) + " (Profiles)")
                    .setIntent(launch);
            if (icon != null) b.setIcon(icon);
            sm.requestPinShortcut(b.build(), null);
            Toast.makeText(this, "Quick Switcher shortcut requested for Home screen", Toast.LENGTH_SHORT).show();
        } catch (Throwable t) {
            Toast.makeText(this, "Pin failed: " + t.getMessage(), Toast.LENGTH_SHORT).show();
        }
    }

    private int dpCompat(int v) { return ui.dp(v); }

    private void showCreateDialog() {
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);

        TextView lblName = new TextView(this);
        lblName.setText("Profile name");
        lblName.setTextColor(ui.textSecondary);
        lblName.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        lblName.setTypeface(null, Typeface.BOLD);
        lblName.setPadding(0, 0, 0, ui.dp(6));
        body.addView(lblName);

        final EditText et = new EditText(this);
        et.setHint("e.g. akun2, work");
        et.setHintTextColor(ui.textSecondary);
        et.setTextColor(ui.textPrimary);
        et.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        et.setSingleLine(true);
        et.setPadding(ui.dp(16), ui.dp(12), ui.dp(16), ui.dp(12));
        et.setBackground(ui.roundedSurface(ui.cardBg, ui.chipBorder, 14));
        LinearLayout.LayoutParams etLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        etLp.bottomMargin = ui.dp(14);
        body.addView(et, etLp);

        TextView lblPreset = new TextView(this);
        lblPreset.setText("Device identity (KuySpoof-FingerOTA)");
        lblPreset.setTextColor(ui.textSecondary);
        lblPreset.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        lblPreset.setTypeface(null, Typeface.BOLD);
        lblPreset.setPadding(0, 0, 0, ui.dp(6));
        body.addView(lblPreset);

        LinearLayout pickRow = new LinearLayout(this);
        pickRow.setOrientation(LinearLayout.HORIZONTAL);
        pickRow.setGravity(Gravity.CENTER_VERTICAL);
        pickRow.setPadding(ui.dp(14), ui.dp(12), ui.dp(12), ui.dp(12));
        pickRow.setBackground(ui.roundedSurface(ui.cardBg, ui.chipBorder, 14));
        pickRow.setClickable(true);
        pickRow.setFocusable(true);

        mTvCreatePresetVal = new TextView(this);
        mTvCreatePresetVal.setText(mPendingCreatePresetLabel);
        mTvCreatePresetVal.setTextColor(ui.textPrimary);
        mTvCreatePresetVal.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        mTvCreatePresetVal.setTypeface(null, Typeface.BOLD);
        mTvCreatePresetVal.setSingleLine(true);
        mTvCreatePresetVal.setEllipsize(TextUtils.TruncateAt.END);
        pickRow.addView(mTvCreatePresetVal, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView tvChange = ui.makeSoftBadge("CHOOSE", true);
        pickRow.addView(tvChange);

        pickRow.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                Intent i = new Intent(AppProfileDetailActivity.this, DevicePickerActivity.class);
                i.putExtra(DevicePickerActivity.EXTRA_CURRENT_PRESET, mPendingCreatePresetKey);
                startActivityForResult(i, REQ_PICK_FOR_CREATE);
            }
        });
        LinearLayout.LayoutParams spLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        spLp.bottomMargin = ui.dp(14);
        body.addView(pickRow, spLp);

        final CheckBox cbSwitch = new CheckBox(this);
        cbSwitch.setText("Switch to this profile immediately");
        cbSwitch.setTextColor(ui.textPrimary);
        cbSwitch.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        cbSwitch.setChecked(true);
        body.addView(cbSwitch);

        ui.showMd3Dialog(
            this,
            "Create Isolated Profile",
            "Creates a separate app data, KeyStore, and hardware identity container.",
            body,
            "Create",
            false,
            new Runnable() {
                @Override public void run() {
                    String raw = et.getText().toString().trim();
                    String name = raw.replaceAll("[^a-zA-Z0-9_-]", "");
                    if (name.isEmpty()) name = "profile" + (mExistingProfiles.size() + 1);
                    if (mExistingProfiles.contains(name)) {
                        Toast.makeText(AppProfileDetailActivity.this, "Profile '" + name + "' already exists", Toast.LENGTH_SHORT).show();
                        return;
                    }
                    String switchFlag = cbSwitch.isChecked() ? "1" : "0";
                    runCtl("create " + mPkg + " " + name + " " + mPendingCreatePresetKey + " " + switchFlag,
                        "Creating profile '" + name + "'...",
                        cbSwitch.isChecked() ? ("Created & switched to " + name) : ("Created profile " + name));
                }
            }
        );
    }

    private void showPresetDialog() {
        Intent i = new Intent(this, DevicePickerActivity.class);
        i.putExtra(DevicePickerActivity.EXTRA_CURRENT_PRESET, mCurrentPreset);
        startActivityForResult(i, REQ_PICK_PRESET);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (resultCode != RESULT_OK || data == null) return;
        String key = data.getStringExtra(DevicePickerActivity.RESULT_PRESET_KEY);
        String label = data.getStringExtra(DevicePickerActivity.RESULT_LABEL);
        if (key == null || key.isEmpty()) return;

        if (requestCode == REQ_PICK_PRESET) {
            runCtl("set-preset " + mPkg + " " + key,
                "Applying " + label + "...",
                "Device preset set to " + label);
        } else if (requestCode == REQ_PICK_FOR_CREATE) {
            mPendingCreatePresetKey = key;
            mPendingCreatePresetLabel = label != null ? label : key;
            if (mTvCreatePresetVal != null) {
                mTvCreatePresetVal.setText(mPendingCreatePresetLabel);
            }
        }
    }

    private void confirmDeleteProfile(final String pname) {
        ui.showMd3Dialog(
            this,
            "Delete profile '" + pname + "'?",
            "Saved app data, KeyStore keys, and device IDs for '" + pname + "' will be permanently removed. Your active profile will not be affected.",
            null,
            "Delete",
            true,
            new Runnable() {
                @Override public void run() {
                    runCtl("delete " + mPkg + " " + pname,
                        "Deleting profile '" + pname + "'...",
                        "Deleted profile " + pname);
                }
            }
        );
    }

    private void confirmCleanupDialog() {
        ui.showMd3Dialog(
            this,
            "Clean Up Residue & Cache?",
            "Stops the app, clears internal & external caches, removes hidden /sdcard/ UDID tracking files (.snssdk, .bytedance, .utdid, .umeng), and cleans scan bait folders. Your logged-in profile data stays safe.",
            null,
            "Clean Up",
            true,
            new Runnable() {
                @Override public void run() {
                    runCtl("cleanup " + mPkg,
                        "Cleaning residue & caches...",
                        "Cleaned hidden /sdcard/ residue & app caches");
                }
            }
        );
    }

    private void showBackupTarDialog() {
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);

        final CheckBox cbExt = new CheckBox(this);
        cbExt.setText("Include /sdcard/Android/data/" + mPkg);
        cbExt.setTextColor(ui.textPrimary);
        cbExt.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        cbExt.setChecked(false);
        body.addView(cbExt);

        final EditText etNotes = new EditText(this);
        etNotes.setHint("Optional backup note...");
        etNotes.setHintTextColor(ui.textSecondary);
        etNotes.setTextColor(ui.textPrimary);
        etNotes.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        etNotes.setSingleLine(true);
        etNotes.setPadding(ui.dp(14), ui.dp(10), ui.dp(14), ui.dp(10));
        etNotes.setBackground(ui.roundedSurface(ui.cardBg, ui.chipBorder, 14));
        LinearLayout.LayoutParams nlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        nlp.topMargin = ui.dp(10);
        body.addView(etNotes, nlp);

        ui.showMd3Dialog(
            this,
            "Backup Profile (.tar.gz)",
            "Archives '" + mActiveProfile + "' into /sdcard/StealthBackups/" + mPkg + "/ (data, KeyStore, SSAID & device identity).",
            body,
            "Backup",
            false,
            new Runnable() {
                @Override public void run() {
                    String incExt = cbExt.isChecked() ? "1" : "0";
                    String note = etNotes.getText().toString().trim().replaceAll("[^a-zA-Z0-9 _.,-]", "");
                    String cmd = "backup-tar " + mPkg + " " + mActiveProfile + " " + incExt;
                    if (!note.isEmpty()) cmd = cmd + " " + note.replace(' ', '_');
                    runCtl(cmd, "Creating .tar.gz backup...", "Saved .tar.gz to /sdcard/StealthBackups/");
                }
            }
        );
    }

    private void showRestoreTarDialog() {
        setBusy(true, "Scanning backups...");
        new Thread(new Runnable() {
            @Override
            public void run() {
                final String raw = ProfileBridge.exec(AppProfileDetailActivity.this, "list-backups " + mPkg);
                final List<String[]> items = new ArrayList<String[]>();
                if (raw != null && !raw.startsWith("ERR:")) {
                    for (String line : raw.split("\n")) {
                        line = line.trim();
                        if (line.isEmpty() || "BACKUPS_END".equals(line)) continue;
                        String[] p = line.split("\\|", -1);
                        if (p.length >= 5) items.add(p);
                    }
                }
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        setBusy(false, null);
                        if (items.isEmpty()) {
                            ui.showMd3Dialog(
                                AppProfileDetailActivity.this,
                                "No Backups Found",
                                "No .tar.gz archives found in /sdcard/StealthBackups/ or /sdcard/KuySpoof/ for " + mPkg + ".",
                                null,
                                null,
                                false,
                                null
                            );
                            return;
                        }
                        LinearLayout listBox = new LinearLayout(AppProfileDetailActivity.this);
                        listBox.setOrientation(LinearLayout.VERTICAL);
                        for (final String[] it : items) {
                            LinearLayout row = new LinearLayout(AppProfileDetailActivity.this);
                            row.setOrientation(LinearLayout.HORIZONTAL);
                            row.setGravity(Gravity.CENTER_VERTICAL);
                            row.setPadding(ui.dp(12), ui.dp(10), ui.dp(10), ui.dp(10));
                            row.setBackground(ui.roundedSurface(ui.cardBg, ui.chipBorder, 14));
                            LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
                            rlp.bottomMargin = ui.dp(8);

                            LinearLayout col = new LinearLayout(AppProfileDetailActivity.this);
                            col.setOrientation(LinearLayout.VERTICAL);
                            TextView t1 = new TextView(AppProfileDetailActivity.this);
                            t1.setText(it[0]);
                            t1.setTextColor(ui.textPrimary);
                            t1.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
                            t1.setTypeface(null, Typeface.BOLD);
                            t1.setSingleLine(true);
                            t1.setEllipsize(TextUtils.TruncateAt.MIDDLE);
                            col.addView(t1);

                            long szKb = 0;
                            try { szKb = Long.parseLong(it[2]) / 1024L; } catch (Throwable ignored) {}
                            String sub = it[4] + " • " + szKb + " KB";
                            if (it.length > 5 && !TextUtils.isEmpty(it[5])) sub = sub + " • " + it[5];
                            TextView t2 = new TextView(AppProfileDetailActivity.this);
                            t2.setText(sub);
                            t2.setTextColor(ui.textSecondary);
                            t2.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
                            t2.setSingleLine(true);
                            t2.setEllipsize(TextUtils.TruncateAt.END);
                            col.addView(t2);
                            row.addView(col, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

                            TextView btnRst = ui.makePillButton("Restore", 2);
                            btnRst.setMinimumHeight(ui.dp(34));
                            btnRst.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
                            btnRst.setPadding(ui.dp(12), ui.dp(6), ui.dp(12), ui.dp(6));
                            btnRst.setOnClickListener(new View.OnClickListener() {
                                @Override public void onClick(View v) { confirmRestoreTar(it[0], it[1]); }
                            });
                            row.addView(btnRst);
                            listBox.addView(row, rlp);
                        }
                        ScrollView sv = new ScrollView(AppProfileDetailActivity.this);
                        sv.addView(listBox);
                        ui.showMd3Dialog(
                            AppProfileDetailActivity.this,
                            "Restore Backup (.tar.gz)",
                            "Restores app data, KeyStore, SSAID, and device identity into '" + mActiveProfile + "'.",
                            sv,
                            null,
                            false,
                            null
                        );
                    }
                });
            }
        }).start();
    }

    private void confirmRestoreTar(final String fileName, final String fullPath) {
        ui.showMd3Dialog(
            this,
            "Restore '" + fileName + "'?",
            "Overwrites current data of profile '" + mActiveProfile + "' and restores archived SSAID and identity.",
            null,
            "Restore",
            true,
            new Runnable() {
                @Override public void run() {
                    runCtl("restore-tar " + mPkg + " " + fullPath + " " + mActiveProfile,
                        "Restoring " + fileName + "...",
                        "Restored " + fileName);
                }
            }
        );
    }

    private void confirmRegenDialog() {
        ui.showMd3Dialog(
            this,
            "Regenerate IDs?",
            "Generates a new SSAID, Serial, Boot ID, Uptime offset, and Kernel SoC ID for profile '" + mActiveProfile + "' and restarts the app.",
            null,
            "Regenerate",
            false,
            new Runnable() {
                @Override public void run() {
                    runCtl("regen-ids " + mPkg,
                        "Regenerating IDs...",
                        "Generated new SSAID, Boot ID & Kernel SoC ID");
                }
            }
        );
    }
}
