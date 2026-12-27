package com.android.stealthprofiles;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.os.Build;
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
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ProgressBar;
import android.widget.TextView;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileReader;
import java.util.ArrayList;
import java.util.List;
import java.util.Random;

public class DevicePickerActivity extends Activity {
    public static final String EXTRA_CURRENT_PRESET = "current_preset";
    public static final String RESULT_PRESET_KEY = "preset_key";
    public static final String RESULT_LABEL = "preset_label";

    private static final String DB_PATH = "/system/etc/stealth_devices.db";
    private static final String[] BRAND_ORDER = new String[]{
        "All", "Samsung", "Xiaomi", "Google", "OPPO", "vivo", "realme", "OnePlus",
        "Infinix", "TECNO", "ASUS", "HONOR", "HUAWEI", "Motorola", "Sony", "Nokia", "Lenovo", "ZTE", "Advan"
    };

    private static final class DeviceItem {
        int lineNum;
        String brand;
        String marketing;
        String model;
        String device;
        String androidVer;
        boolean matchesHostOs;
        String searchBlob;
    }

    private UiKit ui;
    private String mCurrentPreset = "stock";
    private String mSelectedBrand = "All";
    private String mQuery = "";
    private final List<DeviceItem> mAll = new ArrayList<DeviceItem>();
    private final List<DeviceItem> mFiltered = new ArrayList<DeviceItem>();
    private final List<TextView> mBrandChips = new ArrayList<TextView>();
    private DeviceAdapter mAdapter;

    private TextView mSubtitleCount;
    private EditText mSearchInput;
    private TextView mBtnClear;
    private LinearLayout mLoadingBox;
    private LinearLayout mEmptyBox;
    private TextView mEmptyText;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        ui = new UiKit(this);
        ui.configureWindow(this);
        super.onCreate(savedInstanceState);

        String cp = getIntent().getStringExtra(EXTRA_CURRENT_PRESET);
        if (cp != null) mCurrentPreset = cp;

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(ui.bg);

        LinearLayout topBar = ui.makeTopBar(this, "Device Preset", "KuySpoof-FingerOTA database");
        // Random quick-pick pill button on top right
        TextView btnRand = ui.makePillButton("Random", 2);
        btnRand.setMinimumHeight(ui.dp(36));
        btnRand.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        btnRand.setPadding(ui.dp(14), ui.dp(6), ui.dp(14), ui.dp(6));
        btnRand.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { pickRandomDevice(); }
        });
        topBar.addView(btnRand);
        root.addView(topBar);
        root.addView(ui.makeDivider());

        LinearLayout controls = new LinearLayout(this);
        controls.setOrientation(LinearLayout.VERTICAL);
        controls.setPadding(ui.dp(16), ui.dp(12), ui.dp(16), ui.dp(10));

        // Search pill bar
        LinearLayout searchWrap = new LinearLayout(this);
        searchWrap.setOrientation(LinearLayout.HORIZONTAL);
        searchWrap.setGravity(Gravity.CENTER_VERTICAL);
        searchWrap.setBackground(ui.roundedSurface(ui.cardBg, 0, 26));
        searchWrap.setPadding(ui.dp(18), 0, ui.dp(8), 0);

        mSearchInput = new EditText(this);
        mSearchInput.setHint("Search model, brand, or codename...");
        mSearchInput.setHintTextColor(ui.textSecondary);
        mSearchInput.setTextColor(ui.textPrimary);
        mSearchInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        mSearchInput.setSingleLine(true);
        mSearchInput.setBackground(null);
        mSearchInput.setMinimumHeight(ui.dp(46));
        searchWrap.addView(mSearchInput, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        mBtnClear = new TextView(this);
        mBtnClear.setText("Clear");
        mBtnClear.setTextColor(ui.accent);
        mBtnClear.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        mBtnClear.setTypeface(null, Typeface.BOLD);
        mBtnClear.setPadding(ui.dp(10), ui.dp(10), ui.dp(10), ui.dp(10));
        mBtnClear.setVisibility(View.GONE);
        mBtnClear.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { mSearchInput.setText(""); }
        });
        searchWrap.addView(mBtnClear);

        LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        slp.bottomMargin = ui.dp(10);
        controls.addView(searchWrap, slp);

        mSearchInput.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void onTextChanged(CharSequence s, int a, int b, int c) {
                mQuery = s == null ? "" : s.toString().toLowerCase().trim();
                mBtnClear.setVisibility(mQuery.isEmpty() ? View.GONE : View.VISIBLE);
                applyFilter();
            }
            @Override public void afterTextChanged(Editable s) {}
        });

        // Horizontal brand filter chips
        HorizontalScrollView hsv = new HorizontalScrollView(this);
        hsv.setHorizontalScrollBarEnabled(false);
        LinearLayout chipRow = new LinearLayout(this);
        chipRow.setOrientation(LinearLayout.HORIZONTAL);
        for (final String brand : BRAND_ORDER) {
            TextView chip = new TextView(this);
            chip.setText(brand);
            chip.setTag(brand);
            chip.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
            chip.setTypeface(null, Typeface.BOLD);
            chip.setPadding(ui.dp(14), ui.dp(7), ui.dp(14), ui.dp(7));
            chip.setMinimumHeight(ui.dp(36));
            chip.setGravity(Gravity.CENTER);
            chip.setClickable(true);
            chip.setFocusable(true);
            chip.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) {
                    mSelectedBrand = brand;
                    updateBrandChips();
                    applyFilter();
                }
            });
            LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            clp.rightMargin = ui.dp(8);
            chipRow.addView(chip, clp);
            mBrandChips.add(chip);
        }
        hsv.addView(chipRow);
        controls.addView(hsv);

        mSubtitleCount = new TextView(this);
        mSubtitleCount.setText("Loading KuySpoof-FingerOTA database...");
        mSubtitleCount.setTextColor(ui.textSecondary);
        mSubtitleCount.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        mSubtitleCount.setPadding(ui.dp(4), ui.dp(10), ui.dp(4), 0);
        controls.addView(mSubtitleCount);

        root.addView(controls);
        root.addView(ui.makeDivider());

        // List + Loading + Empty frame
        FrameLayout frame = new FrameLayout(this);

        ListView list = new ListView(this);
        list.setDivider(new ColorDrawable(ui.divider));
        list.setDividerHeight(ui.dp(1));
        list.setFastScrollEnabled(true);
        mAdapter = new DeviceAdapter();
        list.setAdapter(mAdapter);
        list.setOnItemClickListener(new AdapterView.OnItemClickListener() {
            @Override
            public void onItemClick(AdapterView<?> parent, View view, int pos, long id) {
                selectDevice(mFiltered.get(pos));
            }
        });
        frame.addView(list, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        mLoadingBox = new LinearLayout(this);
        mLoadingBox.setOrientation(LinearLayout.VERTICAL);
        mLoadingBox.setGravity(Gravity.CENTER);
        mLoadingBox.addView(new ProgressBar(this));
        TextView tvLoad = new TextView(this);
        tvLoad.setText("Loading device list...");
        tvLoad.setTextColor(ui.textSecondary);
        tvLoad.setPadding(0, ui.dp(10), 0, 0);
        mLoadingBox.addView(tvLoad);
        frame.addView(mLoadingBox, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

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
        frame.addView(mEmptyBox, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        root.addView(frame, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        setContentView(root);

        updateBrandChips();
        loadDbAsync();
    }

    private void updateBrandChips() {
        for (TextView chip : mBrandChips) {
            boolean sel = mSelectedBrand.equals(chip.getTag());
            chip.setTextColor(sel ? ui.accentSoftText : ui.textSecondary);
            chip.setBackground(ui.roundedSurface(sel ? ui.accentSoftBg : ui.cardBg, 0, 18));
        }
    }

    private void loadDbAsync() {
        new Thread(new Runnable() {
            @Override
            public void run() {
                final List<DeviceItem> items = new ArrayList<DeviceItem>(9200);
                File f = new File(DB_PATH);
                if (f.exists() && f.canRead()) {
                    try {
                        BufferedReader br = new BufferedReader(new FileReader(f), 32768);
                        try {
                            String line;
                            int idx = 0;
                            while ((line = br.readLine()) != null) {
                                idx++;
                                if (line.isEmpty()) continue;
                                String[] p = line.split("\\|", -1);
                                if (p.length < 4) continue;
                                DeviceItem it = new DeviceItem();
                                it.lineNum = idx;
                                it.brand = p[0];
                                if ("Stock".equals(it.brand)) {
                                    it.marketing = "Stock (" + Build.MODEL + ")";
                                    it.model = Build.MODEL;
                                    it.device = Build.DEVICE;
                                    it.androidVer = Build.VERSION.RELEASE;
                                    it.matchesHostOs = true;
                                } else {
                                    it.marketing = p[1];
                                    it.model = p[2];
                                    it.device = p[3];
                                    String fp = p.length >= 6 ? p[5] : "";
                                    it.androidVer = "";
                                    int c1 = fp.indexOf(':');
                                    if (c1 >= 0) {
                                        int sl = fp.indexOf('/', c1 + 1);
                                        if (sl > c1 + 1) it.androidVer = fp.substring(c1 + 1, sl);
                                    }
                                    String hostMajor = Build.VERSION.RELEASE != null ? Build.VERSION.RELEASE.split("\\.")[0] : "10";
                                    String itemMajor = it.androidVer != null ? it.androidVer.split("\\.")[0] : "";
                                    it.matchesHostOs = hostMajor.equals(itemMajor);
                                }
                                it.searchBlob = (it.brand + " " + it.marketing + " " + it.model + " " + it.device + " android" + it.androidVer).toLowerCase();
                                items.add(it);
                            }
                        } finally {
                            br.close();
                        }
                    } catch (Throwable ignored) {}
                }
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        mLoadingBox.setVisibility(View.GONE);
                        mAll.clear();
                        mAll.addAll(items);
                        applyFilter();
                    }
                });
            }
        }).start();
    }

    private void applyFilter() {
        mFiltered.clear();
        boolean allBrand = "All".equals(mSelectedBrand);
        String[] tokens = mQuery.isEmpty() ? null : mQuery.split("\\s+");

        for (int i = 0; i < mAll.size(); i++) {
            DeviceItem it = mAll.get(i);
            if (!allBrand && !it.brand.equalsIgnoreCase(mSelectedBrand)) {
                // Keep Stock (line 1) visible only under All when not searching
                continue;
            }
            if (tokens != null) {
                boolean match = true;
                for (String tok : tokens) {
                    if (!it.searchBlob.contains(tok)) {
                        match = false;
                        break;
                    }
                }
                if (!match) continue;
            }
            mFiltered.add(it);
        }
        mAdapter.notifyDataSetChanged();
        mSubtitleCount.setText("Showing " + mFiltered.size() + " of " + mAll.size() + " devices");
        if (mLoadingBox.getVisibility() == View.VISIBLE) {
            mEmptyBox.setVisibility(View.GONE);
        } else if (mFiltered.isEmpty()) {
            mEmptyBox.setVisibility(View.VISIBLE);
            mEmptyText.setText(mAll.isEmpty()
                ? "Device database /system/etc/stealth_devices.db not found."
                : ("No devices match \"" + mQuery + "\" in " + mSelectedBrand + "."));
        } else {
            mEmptyBox.setVisibility(View.GONE);
        }
    }

    private void pickRandomDevice() {
        List<DeviceItem> pool = new ArrayList<DeviceItem>();
        for (DeviceItem it : mFiltered) {
            if (!"Stock".equals(it.brand)) pool.add(it);
        }
        if (pool.isEmpty()) return;
        DeviceItem pick = pool.get(new Random().nextInt(pool.size()));
        selectDevice(pick);
    }

    private void selectDevice(DeviceItem it) {
        Intent res = new Intent();
        String key = "Stock".equals(it.brand) ? "stock" : ("db:" + it.lineNum);
        String lbl = "Stock".equals(it.brand) ? ("Stock (" + Build.MODEL + ")") : (it.brand + " " + it.marketing);
        res.putExtra(RESULT_PRESET_KEY, key);
        res.putExtra(RESULT_LABEL, lbl);
        setResult(RESULT_OK, res);
        finish();
    }

    private static final class RowHolder {
        TextView title;
        TextView sub;
        TextView badge;
    }

    private class DeviceAdapter extends BaseAdapter {
        @Override public int getCount() { return mFiltered.size(); }
        @Override public Object getItem(int i) { return mFiltered.get(i); }
        @Override public long getItemId(int i) { return i; }

        @Override
        public View getView(int pos, View convertView, ViewGroup parent) {
            RowHolder h;
            if (convertView == null) {
                LinearLayout row = new LinearLayout(DevicePickerActivity.this);
                row.setOrientation(LinearLayout.HORIZONTAL);
                row.setGravity(Gravity.CENTER_VERTICAL);
                row.setPadding(ui.dp(20), ui.dp(12), ui.dp(20), ui.dp(12));
                row.setBackgroundColor(ui.bg);

                LinearLayout col = new LinearLayout(DevicePickerActivity.this);
                col.setOrientation(LinearLayout.VERTICAL);

                h = new RowHolder();
                h.title = new TextView(DevicePickerActivity.this);
                h.title.setTextColor(ui.textPrimary);
                h.title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
                h.title.setTypeface(null, Typeface.BOLD);
                h.title.setSingleLine(true);
                h.title.setEllipsize(TextUtils.TruncateAt.END);
                col.addView(h.title);

                h.sub = new TextView(DevicePickerActivity.this);
                h.sub.setTextColor(ui.textSecondary);
                h.sub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
                h.sub.setSingleLine(true);
                h.sub.setEllipsize(TextUtils.TruncateAt.END);
                col.addView(h.sub);

                row.addView(col, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

                h.badge = ui.makeSoftBadge("", false);
                LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
                blp.leftMargin = ui.dp(10);
                row.addView(h.badge, blp);

                row.setTag(h);
                convertView = row;
            } else {
                h = (RowHolder) convertView.getTag();
            }

            DeviceItem it = mFiltered.get(pos);
            boolean isCurrent = ("Stock".equals(it.brand) && "stock".equals(mCurrentPreset))
                || ("db:" + it.lineNum).equals(mCurrentPreset);

            h.title.setText(it.marketing);
            String verTag = (it.androidVer != null && !it.androidVer.isEmpty())
                ? (" • Android " + it.androidVer + (it.matchesHostOs ? " (Match)" : " (Mismatch)"))
                : "";
            h.sub.setText(it.brand + " • " + it.model + " • " + it.device + verTag);
            if (isCurrent) {
                h.badge.setText("CURRENT");
                h.badge.setTextColor(ui.accentSoftText);
                h.badge.setBackground(ui.roundedSurface(ui.accentSoftBg, 0, 14));
            } else if (it.matchesHostOs) {
                h.badge.setText("A" + (it.androidVer != null ? it.androidVer.split("\\.")[0] : ""));
                h.badge.setTextColor(ui.accentSoftText);
                h.badge.setBackground(ui.roundedSurface(ui.accentSoftBg, 0, 14));
            } else {
                h.badge.setText("A" + (it.androidVer != null && !it.androidVer.isEmpty() ? it.androidVer.split("\\.")[0] : "?"));
                h.badge.setTextColor(ui.neutralPillText);
                h.badge.setBackground(ui.roundedSurface(ui.neutralPillBg, 0, 14));
            }
            return convertView;
        }
    }
}
