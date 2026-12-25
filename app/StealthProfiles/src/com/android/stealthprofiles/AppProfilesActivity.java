package com.android.stealthprofiles;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.AdapterView;
import android.widget.BaseAdapter;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ProgressBar;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;
import java.util.Map;

public class AppProfilesActivity extends Activity {
    private static class AppEntry {
        String label;
        String pkg;
        int uid;
        Drawable icon;
        String activeProfile;
        String model;
        int profileCount;
        boolean protectedApp;
    }

    private UiKit ui;
    private final List<AppEntry> mAll = new ArrayList<AppEntry>();
    private final List<AppEntry> mFiltered = new ArrayList<AppEntry>();
    private AppAdapter mAdapter;
    private String mQuery = "";
    private boolean mProtectedOnly = false;

    private EditText mSearchInput;
    private TextView mBtnClearSearch;
    private TextView mChipAll;
    private TextView mChipProtected;
    private LinearLayout mErrorContainer;
    private LinearLayout mLoadingBox;
    private LinearLayout mEmptyBox;
    private TextView mEmptyText;
    private TextView mEmptyAction;
    private ListView mListView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        ui = new UiKit(this);
        ui.configureWindow(this);
        super.onCreate(savedInstanceState);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(ui.bg);

        root.addView(ui.makeTopBar(this, "App Profiles & Privacy", "Per-app multi-profile data & device identity"));
        root.addView(ui.makeDivider());

        LinearLayout controls = new LinearLayout(this);
        controls.setOrientation(LinearLayout.VERTICAL);
        controls.setPadding(ui.dp(16), ui.dp(14), ui.dp(16), ui.dp(10));

        // MD3 Pill Search Bar
        LinearLayout searchWrap = new LinearLayout(this);
        searchWrap.setOrientation(LinearLayout.HORIZONTAL);
        searchWrap.setGravity(Gravity.CENTER_VERTICAL);
        searchWrap.setBackground(ui.roundedSurface(ui.cardBg, 0, 26));
        searchWrap.setPadding(ui.dp(18), 0, ui.dp(8), 0);

        mSearchInput = new EditText(this);
        mSearchInput.setHint("Search apps or package name...");
        mSearchInput.setHintTextColor(ui.textSecondary);
        mSearchInput.setTextColor(ui.textPrimary);
        mSearchInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        mSearchInput.setSingleLine(true);
        mSearchInput.setBackground(null);
        mSearchInput.setMinimumHeight(ui.dp(48));
        searchWrap.addView(mSearchInput, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        mBtnClearSearch = new TextView(this);
        mBtnClearSearch.setText("Clear");
        mBtnClearSearch.setTextColor(ui.accent);
        mBtnClearSearch.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        mBtnClearSearch.setTypeface(null, Typeface.BOLD);
        mBtnClearSearch.setPadding(ui.dp(12), ui.dp(10), ui.dp(12), ui.dp(10));
        mBtnClearSearch.setVisibility(View.GONE);
        mBtnClearSearch.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { mSearchInput.setText(""); }
        });
        searchWrap.addView(mBtnClearSearch);

        LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        slp.bottomMargin = ui.dp(12);
        controls.addView(searchWrap, slp);

        mSearchInput.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void onTextChanged(CharSequence s, int a, int b, int c) {
                mQuery = s == null ? "" : s.toString().toLowerCase().trim();
                mBtnClearSearch.setVisibility(mQuery.isEmpty() ? View.GONE : View.VISIBLE);
                applyFilter();
            }
            @Override public void afterTextChanged(Editable s) {}
        });

        // Filter Pill Chips
        LinearLayout chipRow = new LinearLayout(this);
        chipRow.setOrientation(LinearLayout.HORIZONTAL);

        mChipAll = makeFilterChip("All Apps");
        mChipAll.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                mProtectedOnly = false;
                updateChipStyles();
                applyFilter();
            }
        });
        LinearLayout.LayoutParams c1 = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        c1.rightMargin = ui.dp(8);
        chipRow.addView(mChipAll, c1);

        mChipProtected = makeFilterChip("Protected");
        mChipProtected.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                mProtectedOnly = true;
                updateChipStyles();
                applyFilter();
            }
        });
        chipRow.addView(mChipProtected);
        controls.addView(chipRow);

        mErrorContainer = new LinearLayout(this);
        mErrorContainer.setOrientation(LinearLayout.VERTICAL);
        mErrorContainer.setPadding(0, ui.dp(10), 0, 0);
        mErrorContainer.setVisibility(View.GONE);
        controls.addView(mErrorContainer);

        root.addView(controls);
        root.addView(ui.makeDivider());

        // Main Content Frame (Native Settings List + Loading + Empty)
        FrameLayout content = new FrameLayout(this);

        mListView = new ListView(this);
        mListView.setDivider(new android.graphics.drawable.ColorDrawable(ui.divider));
        mListView.setDividerHeight(ui.dp(1));
        mListView.setClipToPadding(false);
        mListView.setPadding(0, 0, 0, ui.dp(20));
        mAdapter = new AppAdapter();
        mListView.setAdapter(mAdapter);
        mListView.setOnItemClickListener(new AdapterView.OnItemClickListener() {
            @Override
            public void onItemClick(AdapterView<?> parent, View view, int pos, long id) {
                AppEntry e = mFiltered.get(pos);
                Intent i = new Intent(AppProfilesActivity.this, AppProfileDetailActivity.class);
                i.putExtra("pkg", e.pkg);
                i.putExtra("label", e.label);
                i.putExtra("uid", e.uid);
                startActivity(i);
            }
        });
        content.addView(mListView, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        // Loading state
        mLoadingBox = new LinearLayout(this);
        mLoadingBox.setOrientation(LinearLayout.VERTICAL);
        mLoadingBox.setGravity(Gravity.CENTER);
        mLoadingBox.setPadding(ui.dp(24), ui.dp(24), ui.dp(24), ui.dp(24));
        mLoadingBox.addView(new ProgressBar(this));
        TextView tvLoad = new TextView(this);
        tvLoad.setText("Loading apps & isolated profiles...");
        tvLoad.setTextColor(ui.textSecondary);
        tvLoad.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        tvLoad.setPadding(0, ui.dp(12), 0, 0);
        mLoadingBox.addView(tvLoad);
        content.addView(mLoadingBox, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        // Empty state
        mEmptyBox = new LinearLayout(this);
        mEmptyBox.setOrientation(LinearLayout.VERTICAL);
        mEmptyBox.setGravity(Gravity.CENTER);
        mEmptyBox.setPadding(ui.dp(32), ui.dp(32), ui.dp(32), ui.dp(32));
        mEmptyBox.setVisibility(View.GONE);

        mEmptyText = new TextView(this);
        mEmptyText.setTextColor(ui.textSecondary);
        mEmptyText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        mEmptyText.setGravity(Gravity.CENTER);
        mEmptyBox.addView(mEmptyText);

        mEmptyAction = ui.makePillButton("Show All Apps", 2);
        LinearLayout.LayoutParams elp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        elp.topMargin = ui.dp(16);
        mEmptyAction.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                mProtectedOnly = false;
                mSearchInput.setText("");
                updateChipStyles();
                applyFilter();
            }
        });
        mEmptyBox.addView(mEmptyAction, elp);
        content.addView(mEmptyBox, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        root.addView(content, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        setContentView(root);
        updateChipStyles();
    }

    @Override
    protected void onResume() {
        super.onResume();
        loadAppsAsync();
    }

    private TextView makeFilterChip(String label) {
        TextView tv = new TextView(this);
        tv.setText(label);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        tv.setTypeface(null, Typeface.BOLD);
        tv.setPadding(ui.dp(16), ui.dp(8), ui.dp(16), ui.dp(8));
        tv.setMinimumHeight(ui.dp(38));
        tv.setGravity(Gravity.CENTER);
        tv.setClickable(true);
        tv.setFocusable(true);
        return tv;
    }

    private void updateChipStyles() {
        styleChip(mChipAll, !mProtectedOnly);
        styleChip(mChipProtected, mProtectedOnly);
    }

    private void styleChip(TextView chip, boolean selected) {
        if (selected) {
            chip.setTextColor(ui.accentSoftText);
            chip.setBackground(ui.roundedSurface(ui.accentSoftBg, 0, 20));
        } else {
            chip.setTextColor(ui.textSecondary);
            chip.setBackground(ui.roundedSurface(ui.cardBg, 0, 20));
        }
    }

    private void loadAppsAsync() {
        mLoadingBox.setVisibility(mAll.isEmpty() ? View.VISIBLE : View.GONE);
        mErrorContainer.setVisibility(View.GONE);
        new Thread(new Runnable() {
            @Override
            public void run() {
                String rawSummary = ProfileBridge.exec(AppProfilesActivity.this, "list-summary");
                final boolean daemonErr = (rawSummary != null && rawSummary.startsWith("ERR:"));
                final String errMsg = daemonErr ? rawSummary.substring(4).trim() : null;
                Map<String, ProfileBridge.AppSummary> summaries = ProfileBridge.parseSummary(rawSummary);

                final List<AppEntry> loaded = new ArrayList<AppEntry>();
                PackageManager pm = getPackageManager();
                List<ApplicationInfo> apps = pm.getInstalledApplications(0);
                int protectedCount = 0;
                for (ApplicationInfo ai : apps) {
                    if ((ai.flags & ApplicationInfo.FLAG_SYSTEM) != 0 && !ai.packageName.equals("com.android.browser")) {
                        continue;
                    }
                    if (ai.packageName.equals(getPackageName())) continue;
                    AppEntry e = new AppEntry();
                    e.pkg = ai.packageName;
                    e.uid = ai.uid;
                    CharSequence lbl = pm.getApplicationLabel(ai);
                    e.label = lbl != null ? lbl.toString() : ai.packageName;
                    try { e.icon = pm.getApplicationIcon(ai); } catch (Throwable ignored) {}
                    ProfileBridge.AppSummary sum = summaries.get(e.pkg);
                    if (sum != null) {
                        e.protectedApp = true;
                        e.activeProfile = sum.activeProfile;
                        e.model = sum.model;
                        e.profileCount = sum.profileCount;
                        protectedCount++;
                    } else {
                        e.protectedApp = false;
                        e.activeProfile = "default";
                        e.model = "Stock";
                        e.profileCount = 1;
                    }
                    loaded.add(e);
                }
                Collections.sort(loaded, new Comparator<AppEntry>() {
                    @Override
                    public int compare(AppEntry a, AppEntry b) {
                        if (a.protectedApp != b.protectedApp) return a.protectedApp ? -1 : 1;
                        return a.label.compareToIgnoreCase(b.label);
                    }
                });

                final int finalProtectedCount = protectedCount;
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        mLoadingBox.setVisibility(View.GONE);
                        mAll.clear();
                        mAll.addAll(loaded);
                        mChipAll.setText("All Apps (" + loaded.size() + ")");
                        mChipProtected.setText("Protected (" + finalProtectedCount + ")");
                        if (daemonErr) {
                            mErrorContainer.removeAllViews();
                            mErrorContainer.addView(ui.makeErrorBanner(errMsg, "Retry", new View.OnClickListener() {
                                @Override public void onClick(View v) { loadAppsAsync(); }
                            }));
                            mErrorContainer.setVisibility(View.VISIBLE);
                        } else {
                            mErrorContainer.setVisibility(View.GONE);
                        }
                        applyFilter();
                    }
                });
            }
        }).start();
    }

    private void applyFilter() {
        mFiltered.clear();
        for (AppEntry e : mAll) {
            if (mProtectedOnly && !e.protectedApp) continue;
            if (mQuery.isEmpty() || e.label.toLowerCase().contains(mQuery) || e.pkg.toLowerCase().contains(mQuery)) {
                mFiltered.add(e);
            }
        }
        mAdapter.notifyDataSetChanged();
        if (mLoadingBox.getVisibility() == View.VISIBLE) {
            mEmptyBox.setVisibility(View.GONE);
        } else if (mFiltered.isEmpty()) {
            mEmptyBox.setVisibility(View.VISIBLE);
            if (!mQuery.isEmpty()) {
                mEmptyText.setText("No apps match \"" + mQuery + "\".");
                mEmptyAction.setText("Clear Search");
                mEmptyAction.setVisibility(View.VISIBLE);
            } else if (mProtectedOnly) {
                mEmptyText.setText("No protected apps yet.\nTap any app in All Apps to set up isolated profiles.");
                mEmptyAction.setText("Show All Apps");
                mEmptyAction.setVisibility(View.VISIBLE);
            } else {
                mEmptyText.setText("No user apps installed.");
                mEmptyAction.setVisibility(View.GONE);
            }
        } else {
            mEmptyBox.setVisibility(View.GONE);
        }
    }

    private class AppAdapter extends BaseAdapter {
        @Override public int getCount() { return mFiltered.size(); }
        @Override public Object getItem(int i) { return mFiltered.get(i); }
        @Override public long getItemId(int i) { return i; }

        @Override
        public View getView(int pos, View convertView, ViewGroup parent) {
            AppEntry e = mFiltered.get(pos);
            LinearLayout row = new LinearLayout(AppProfilesActivity.this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setPadding(ui.dp(20), ui.dp(14), ui.dp(20), ui.dp(14));
            row.setBackgroundColor(ui.bg);

            ImageView iv = new ImageView(AppProfilesActivity.this);
            if (e.icon != null) iv.setImageDrawable(e.icon);
            LinearLayout.LayoutParams ilp = new LinearLayout.LayoutParams(ui.dp(44), ui.dp(44));
            ilp.rightMargin = ui.dp(16);
            row.addView(iv, ilp);

            LinearLayout col = new LinearLayout(AppProfilesActivity.this);
            col.setOrientation(LinearLayout.VERTICAL);

            TextView tvTitle = new TextView(AppProfilesActivity.this);
            tvTitle.setText(e.label);
            tvTitle.setTextColor(ui.textPrimary);
            tvTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
            tvTitle.setTypeface(null, Typeface.BOLD);
            tvTitle.setSingleLine(true);
            tvTitle.setEllipsize(TextUtils.TruncateAt.END);
            col.addView(tvTitle);

            TextView tvSub = new TextView(AppProfilesActivity.this);
            if (e.protectedApp) {
                String profTxt = e.profileCount > 1 ? (" • " + e.profileCount + " profiles") : "";
                tvSub.setText(e.activeProfile + " • " + e.model + profTxt);
                tvSub.setTextColor(ui.accentSoftText);
            } else {
                tvSub.setText(e.pkg);
                tvSub.setTextColor(ui.textSecondary);
            }
            tvSub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
            tvSub.setSingleLine(true);
            tvSub.setEllipsize(TextUtils.TruncateAt.END);
            col.addView(tvSub);

            row.addView(col, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

            if (e.protectedApp) {
                row.addView(ui.makeSoftBadge("ACTIVE", true));
            } else {
                row.addView(ui.makeSoftBadge("STOCK", false));
            }
            return row;
        }
    }
}
