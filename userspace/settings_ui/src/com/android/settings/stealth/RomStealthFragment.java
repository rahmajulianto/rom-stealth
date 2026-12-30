package com.android.settings.stealth;

import android.app.ActivityManager;
import android.app.AlertDialog;
import android.app.Dialog;
import android.content.pm.IPackageDataObserver;
import android.app.settings.SettingsEnums;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.RomStealth;
import android.os.SELinux;
import android.os.SystemProperties;
import android.provider.Settings;
import android.text.Editable;
import android.text.TextWatcher;
import android.text.InputType;
import android.util.Base64;
import android.util.DisplayMetrics;
import com.android.internal.util.custom.AlwaysStrongEngine;
import android.view.Gravity;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.widget.BaseAdapter;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.ListView;
import android.widget.TextView;
import android.widget.Toast;

import androidx.preference.ListPreference;
import androidx.preference.Preference;
import androidx.preference.SwitchPreference;

import com.android.settings.R;
import com.android.settings.SettingsPreferenceFragment;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class RomStealthFragment extends SettingsPreferenceFragment {
    private static final String KEY_APP_PROFILES = "stealth_open_app_profiles";
    private static final String KEY_HIDE_DEV = "stealth_hide_dev";
    private static final String KEY_HIDE_MOCK_GLOBAL = "stealth_hide_mock_global";
    private static final String KEY_HIDE_MOCK_APPS = "stealth_hide_mock_apps";
    private static final String KEY_HIDE_APPLIST = "stealth_hide_applist";
    private static final String KEY_HIDDEN_PKGS = "stealth_hidden_pkgs";
    private static final String KEY_HIDE_A11Y = "stealth_hide_a11y";
    private static final String KEY_AUTO_ADB = "stealth_auto_adb";
    private static final String KEY_PERF_MODE = "stealth_perf_mode";
    private static final String KEY_STAY_AWAKE = "stealth_stay_awake";
    private static final String KEY_ENGINE_STATUS = "stealth_engine_status";
    private static final String KEY_AS_ENABLED = "stealth_as_enabled";
    private static final String KEY_AS_PIF_ENABLED = "stealth_as_pif_enabled";
    private static final String KEY_AS_SPOOF_PROPS = "stealth_as_spoof_props";
    private static final String KEY_AS_SPOOF_VENDING = "stealth_as_spoof_vending";
    private static final String KEY_AS_KEYBOX_ENABLED = "stealth_as_keybox_enabled";
    private static final String KEY_AS_AUTO_TARGET = "stealth_as_auto_target";
    private static final String KEY_AS_TARGET_APPS = "stealth_as_target_apps";
    private static final String KEY_AS_SPOOF_PROVIDER = "stealth_as_spoof_provider";
    private static final String KEY_AS_FETCH_KEYBOX = "stealth_as_fetch_keybox";
    private static final String KEY_AS_EDIT_KEYBOX = "stealth_as_edit_keybox";
    private static final String KEY_AS_FETCH_PIF = "stealth_as_fetch_pif";
    private static final String KEY_AS_EDIT_PIF = "stealth_as_edit_pif";
    private static final String KEY_AS_RESTART_GMS = "stealth_as_restart_gms";
    private static final String KEY_AS_STATUS = "stealth_as_status";

    private static final class AppEntry {
        final String label;
        final String labelLower;
        final String packageName;
        final String packageLower;
        final Drawable icon;

        AppEntry(String label, String packageName, Drawable icon) {
            this.label = label;
            this.labelLower = label.toLowerCase(Locale.ROOT);
            this.packageName = packageName;
            this.packageLower = packageName.toLowerCase(Locale.ROOT);
            this.icon = icon;
        }
    }

    @Override
    public int getMetricsCategory() {
        return SettingsEnums.SETTINGS_SYSTEM_CATEGORY;
    }

    @Override
    public void onCreate(Bundle icicle) {
        super.onCreate(icicle);
        addPreferencesFromResource(R.xml.rom_stealth_settings);

        Preference profilesPref = findPreference(KEY_APP_PROFILES);
        if (profilesPref != null) {
            profilesPref.setOnPreferenceClickListener(preference -> {
                Context ctx = getPrefContext();
                if (ctx == null) return true;
                try {
                    Intent i = new Intent(Intent.ACTION_MAIN);
                    i.setComponent(new ComponentName("com.android.stealthprofiles",
                            "com.android.stealthprofiles.AppProfilesActivity"));
                    ctx.startActivity(i);
                } catch (Throwable t) {
                    Toast.makeText(ctx, "App Profiles module unavailable", Toast.LENGTH_SHORT).show();
                }
                return true;
            });
        }

        bindPicker(KEY_HIDE_DEV, RomStealth.KEY_HIDE_DEV_APPS,
                getString(R.string.rom_stealth_hide_dev_title),
                getString(R.string.rom_stealth_hide_dev_summary), false);
        bindHideMockSwitch();
        bindPicker(KEY_HIDE_MOCK_APPS, RomStealth.KEY_HIDE_MOCK_APPS,
                getString(R.string.rom_stealth_hide_mock_apps_title),
                getString(R.string.rom_stealth_hide_mock_apps_summary), false);
        bindPicker(KEY_HIDE_APPLIST, RomStealth.KEY_HIDE_APP_LIST_APPS,
                getString(R.string.rom_stealth_hide_applist_title),
                getString(R.string.rom_stealth_hide_applist_summary), false);
        bindPicker(KEY_HIDDEN_PKGS, RomStealth.KEY_HIDDEN_PACKAGES,
                getString(R.string.rom_stealth_hidden_pkgs_title),
                getString(R.string.rom_stealth_hidden_pkgs_summary), true);
        bindPicker(KEY_HIDE_A11Y, RomStealth.KEY_HIDE_A11Y_APPS,
                getString(R.string.rom_stealth_hide_a11y_title),
                getString(R.string.rom_stealth_hide_a11y_summary), false);
        bindAutoAdbSwitch();
        bindPerfModeSelector();
        bindStayAwakeSwitch();
        bindAlwaysStrongControls();

        refreshSummaries();
    }

    @Override
    public void onResume() {
        super.onResume();
        refreshSummaries();
    }

    private void bindHideMockSwitch() {
        SwitchPreference sw = (SwitchPreference) findPreference(KEY_HIDE_MOCK_GLOBAL);
        final Context ctx = getPrefContext();
        if (sw == null || ctx == null) return;
        boolean enabled = Settings.Secure.getInt(
                ctx.getContentResolver(), RomStealth.KEY_HIDE_MOCK_LOCATION, 1) == 1;
        sw.setChecked(enabled);
        sw.setOnPreferenceChangeListener((preference, newValue) -> {
            boolean on = Boolean.TRUE.equals(newValue);
            Settings.Secure.putInt(ctx.getContentResolver(), RomStealth.KEY_HIDE_MOCK_LOCATION, on ? 1 : 0);
            return true;
        });
    }

    private void bindAutoAdbSwitch() {
        SwitchPreference sw = (SwitchPreference) findPreference(KEY_AUTO_ADB);
        final Context ctx = getPrefContext();
        if (sw == null || ctx == null) return;
        boolean enabled = Settings.Secure.getInt(
                ctx.getContentResolver(), RomStealth.KEY_AUTO_ADB, 1) == 1;
        sw.setChecked(enabled);
        sw.setOnPreferenceChangeListener((preference, newValue) -> {
            boolean on = Boolean.TRUE.equals(newValue);
            Settings.Secure.putInt(ctx.getContentResolver(), RomStealth.KEY_AUTO_ADB, on ? 1 : 0);
            if (on) {
                Settings.Global.putInt(ctx.getContentResolver(), Settings.Global.ADB_ENABLED, 1);
            }
            return true;
        });
    }


    private void bindPerfModeSelector() {
        ListPreference lp = (ListPreference) findPreference(KEY_PERF_MODE);
        final Context ctx = getPrefContext();
        if (lp == null || ctx == null) return;
        String mode = Settings.Global.getString(ctx.getContentResolver(), RomStealth.KEY_PERF_MODE);
        if (!RomStealth.PERF_MODE_GARAP.equals(mode)) {
            mode = RomStealth.PERF_MODE_BALANCE;
        }
        lp.setValue(mode);
        updatePerfModeSummary(lp, mode);
        lp.setOnPreferenceChangeListener((preference, newValue) -> {
            String sel = RomStealth.PERF_MODE_GARAP.equals(String.valueOf(newValue))
                    ? RomStealth.PERF_MODE_GARAP
                    : RomStealth.PERF_MODE_BALANCE;
            Settings.Global.putString(ctx.getContentResolver(), RomStealth.KEY_PERF_MODE, sel);
            try {
                SystemProperties.set(RomStealth.PROP_PERF_MODE, sel);
            } catch (Throwable ignored) {
            }
            updatePerfModeSummary(lp, sel);
            return true;
        });
    }

    private void updatePerfModeSummary(ListPreference lp, String mode) {
        if (RomStealth.PERF_MODE_GARAP.equals(mode)) {
            lp.setSummary(R.string.rom_stealth_perf_mode_garap_summary);
        } else {
            lp.setSummary(R.string.rom_stealth_perf_mode_balance_summary);
        }
    }

    private void bindStayAwakeSwitch() {
        SwitchPreference sw = (SwitchPreference) findPreference(KEY_STAY_AWAKE);
        final Context ctx = getPrefContext();
        if (sw == null || ctx == null) return;
        boolean enabled = Settings.Global.getInt(
                ctx.getContentResolver(), Settings.Global.STAY_ON_WHILE_PLUGGED_IN, 0) != 0;
        sw.setChecked(enabled);
        sw.setOnPreferenceChangeListener((preference, newValue) -> {
            boolean on = Boolean.TRUE.equals(newValue);
            Settings.Global.putInt(
                    ctx.getContentResolver(),
                    Settings.Global.STAY_ON_WHILE_PLUGGED_IN,
                    on ? 7 : 0);
            return true;
        });
    }

    private void bindPicker(final String prefKey, final String secureKey,
            final String dialogTitle, final String dialogSubtitle,
            final boolean includeSystemNonCore) {
        Preference pref = findPreference(prefKey);
        if (pref == null) return;
        pref.setOnPreferenceClickListener(preference -> {
            showAppPickerDialog(secureKey, dialogTitle, dialogSubtitle, includeSystemNonCore);
            return true;
        });
    }

    private void showAppPickerDialog(final String secureKey, final String title,
            final String subtitle, final boolean includeSystemNonCore) {
        final Context ctx = getPrefContext();
        if (ctx == null) return;

        final boolean isGlobalKey = AlwaysStrongEngine.KEY_TARGET_APPS.equals(secureKey);
        final Set<String> selected = new HashSet<>(RomStealth.parseSet(
                isGlobalKey
                        ? Settings.Global.getString(ctx.getContentResolver(), secureKey)
                        : Settings.Secure.getString(ctx.getContentResolver(), secureKey)));

        final Dialog dialog = new Dialog(ctx);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
        final View root = LayoutInflater.from(ctx).inflate(
                R.layout.nad_stealth_app_picker_dialog, null);
        dialog.setContentView(root);
        dialog.setCancelable(true);
        dialog.setCanceledOnTouchOutside(true);

        final Window window = dialog.getWindow();
        if (window != null) {
            window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            window.setLayout(ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT);
            WindowManager.LayoutParams lp = window.getAttributes();
            lp.gravity = Gravity.BOTTOM;
            lp.dimAmount = 0.55f;
            window.setAttributes(lp);
            window.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE
                    | WindowManager.LayoutParams.SOFT_INPUT_STATE_HIDDEN);
        }

        final View body = root.findViewById(R.id.stealth_dialog_body);
        final DisplayMetrics dm = ctx.getResources().getDisplayMetrics();
        if (body != null && dm != null && dm.heightPixels > 0) {
            ViewGroup.LayoutParams blp = body.getLayoutParams();
            blp.height = Math.max((int) (260 * dm.density), (int) (dm.heightPixels * 0.52f));
            body.setLayoutParams(blp);
        }

        final TextView titleView = root.findViewById(R.id.stealth_dialog_title);
        final TextView subtitleView = root.findViewById(R.id.stealth_dialog_subtitle);
        final TextView countChip = root.findViewById(R.id.stealth_dialog_count_chip);
        final EditText searchInput = root.findViewById(R.id.stealth_dialog_search);
        final ImageView searchClear = root.findViewById(R.id.stealth_dialog_search_clear);
        final TextView listMeta = root.findViewById(R.id.stealth_dialog_list_meta);
        final TextView clearAllBtn = root.findViewById(R.id.stealth_dialog_clear_all);
        final ListView listView = root.findViewById(R.id.stealth_dialog_list);
        final View loadingView = root.findViewById(R.id.stealth_dialog_loading);
        final View emptyView = root.findViewById(R.id.stealth_dialog_empty);
        final TextView emptyText = root.findViewById(R.id.stealth_dialog_empty_text);
        final TextView cancelBtn = root.findViewById(R.id.stealth_dialog_cancel);
        final TextView saveBtn = root.findViewById(R.id.stealth_dialog_save);

        titleView.setText(title);
        subtitleView.setText(subtitle);

        final List<AppEntry> allEntries = new ArrayList<>();
        final List<AppEntry> filteredEntries = new ArrayList<>();
        final LayoutInflater inflater = LayoutInflater.from(ctx);

        final Runnable updateSelectionChrome = () -> {
            int n = selected.size();
            countChip.setText(n + " selected");
            saveBtn.setText(n > 0 ? ("Save (" + n + ")") : "Save");
            clearAllBtn.setEnabled(n > 0);
            clearAllBtn.setAlpha(n > 0 ? 1.0f : 0.38f);
        };
        updateSelectionChrome.run();

        final BaseAdapter adapter = new BaseAdapter() {
            @Override
            public int getCount() {
                return filteredEntries.size();
            }

            @Override
            public AppEntry getItem(int position) {
                return filteredEntries.get(position);
            }

            @Override
            public long getItemId(int position) {
                return position;
            }

            @Override
            public View getView(int position, View convertView, ViewGroup parent) {
                View row = convertView;
                ViewHolder holder;
                if (row == null) {
                    row = inflater.inflate(R.layout.nad_stealth_app_row, parent, false);
                    holder = new ViewHolder(row);
                    row.setTag(holder);
                } else {
                    holder = (ViewHolder) row.getTag();
                }

                AppEntry entry = filteredEntries.get(position);
                boolean isSelected = selected.contains(entry.packageName);
                holder.icon.setImageDrawable(entry.icon);
                holder.label.setText(entry.label);
                holder.pkg.setText(entry.packageName);
                holder.check.setChecked(isSelected);
                holder.root.setBackgroundResource(isSelected
                        ? R.drawable.nad_stealth_row_selected_bg
                        : R.drawable.nad_stealth_row_bg);
                return row;
            }
        };
        listView.setAdapter(adapter);

        final Runnable applyFilter = () -> {
            String rawQuery = searchInput.getText() != null
                    ? searchInput.getText().toString().trim() : "";
            String q = rawQuery.toLowerCase(Locale.ROOT);
            searchClear.setVisibility(rawQuery.isEmpty() ? View.GONE : View.VISIBLE);

            filteredEntries.clear();
            for (AppEntry e : allEntries) {
                if (q.isEmpty() || e.labelLower.contains(q) || e.packageLower.contains(q)) {
                    filteredEntries.add(e);
                }
            }
            adapter.notifyDataSetChanged();

            if (loadingView.getVisibility() == View.VISIBLE) {
                return;
            }
            if (filteredEntries.isEmpty()) {
                listView.setVisibility(View.GONE);
                emptyView.setVisibility(View.VISIBLE);
                if (allEntries.isEmpty()) {
                    emptyText.setText("No eligible apps installed on this device.");
                    listMeta.setText("0 apps");
                } else {
                    emptyText.setText("No apps matching \"" + rawQuery + "\".");
                    listMeta.setText("0 of " + allEntries.size() + " apps");
                }
            } else {
                emptyView.setVisibility(View.GONE);
                listView.setVisibility(View.VISIBLE);
                if (q.isEmpty()) {
                    listMeta.setText(filteredEntries.size() + " apps");
                } else {
                    listMeta.setText(filteredEntries.size() + " of " + allEntries.size() + " matching");
                }
            }
        };

        listView.setOnItemClickListener((parent, view, position, id) -> {
            if (position < 0 || position >= filteredEntries.size()) return;
            AppEntry entry = filteredEntries.get(position);
            if (selected.contains(entry.packageName)) {
                selected.remove(entry.packageName);
            } else {
                selected.add(entry.packageName);
            }
            updateSelectionChrome.run();
            adapter.notifyDataSetChanged();
        });

        searchInput.addTextChangedListener(new TextWatcher() {
            @Override
            public void beforeTextChanged(CharSequence s, int start, int count, int after) {}

            @Override
            public void onTextChanged(CharSequence s, int start, int before, int count) {
                applyFilter.run();
            }

            @Override
            public void afterTextChanged(Editable s) {}
        });

        searchClear.setOnClickListener(v -> searchInput.setText(""));

        clearAllBtn.setOnClickListener(v -> {
            if (selected.isEmpty()) return;
            selected.clear();
            updateSelectionChrome.run();
            adapter.notifyDataSetChanged();
        });

        cancelBtn.setOnClickListener(v -> dialog.dismiss());

        saveBtn.setOnClickListener(v -> {
            if (isGlobalKey) {
                Settings.Global.putString(ctx.getContentResolver(),
                        secureKey, RomStealth.serializeSet(selected));
            } else {
                Settings.Secure.putString(ctx.getContentResolver(),
                        secureKey, RomStealth.serializeSet(selected));
            }
            refreshSummaries();
            dialog.dismiss();
        });

        final AtomicBoolean dismissed = new AtomicBoolean(false);
        dialog.setOnDismissListener(d -> dismissed.set(true));
        dialog.show();

        final PackageManager pm = ctx.getPackageManager();
        final Handler mainHandler = new Handler(Looper.getMainLooper());
        new Thread(() -> {
            List<ApplicationInfo> installed = pm.getInstalledApplications(0);
            List<AppEntry> loaded = new ArrayList<>();
            for (ApplicationInfo ai : installed) {
                if (dismissed.get()) return;
                if (ai.packageName == null) continue;
                if ("android".equals(ai.packageName) || "com.android.settings".equals(ai.packageName)) {
                    continue;
                }
                boolean isSystem = (ai.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
                if (!isSystem || selected.contains(ai.packageName)
                        || (includeSystemNonCore && ai.uid >= 10000)) {
                    CharSequence labelCs = pm.getApplicationLabel(ai);
                    String label = labelCs != null ? labelCs.toString() : ai.packageName;
                    Drawable icon;
                    try {
                        icon = pm.getApplicationIcon(ai);
                    } catch (Exception e) {
                        icon = pm.getDefaultActivityIcon();
                    }
                    loaded.add(new AppEntry(label, ai.packageName, icon));
                }
            }
            Collections.sort(loaded, (a, b) -> {
                boolean aSel = selected.contains(a.packageName);
                boolean bSel = selected.contains(b.packageName);
                if (aSel != bSel) return aSel ? -1 : 1;
                int cmp = a.label.compareToIgnoreCase(b.label);
                return cmp != 0 ? cmp : a.packageName.compareToIgnoreCase(b.packageName);
            });

            mainHandler.post(() -> {
                if (dismissed.get() || !dialog.isShowing()) return;
                allEntries.clear();
                allEntries.addAll(loaded);
                loadingView.setVisibility(View.GONE);
                applyFilter.run();
            });
        }, "RomStealthAppLoader").start();
    }

    private static final class ViewHolder {
        final View root;
        final ImageView icon;
        final TextView label;
        final TextView pkg;
        final CheckBox check;

        ViewHolder(View v) {
            root = v.findViewById(R.id.stealth_app_row_root);
            icon = v.findViewById(R.id.stealth_app_icon);
            label = v.findViewById(R.id.stealth_app_label);
            pkg = v.findViewById(R.id.stealth_app_pkg);
            check = v.findViewById(R.id.stealth_app_check);
        }
    }

    private void refreshSummaries() {
        final Context ctx = getPrefContext();
        if (ctx == null) return;

        updateCountSummary(KEY_HIDE_DEV, RomStealth.KEY_HIDE_DEV_APPS,
                getString(R.string.rom_stealth_hide_dev_summary));
        updateCountSummary(KEY_HIDE_MOCK_APPS, RomStealth.KEY_HIDE_MOCK_APPS,
                getString(R.string.rom_stealth_hide_mock_apps_summary));
        updateCountSummary(KEY_HIDE_APPLIST, RomStealth.KEY_HIDE_APP_LIST_APPS,
                getString(R.string.rom_stealth_hide_applist_summary));
        updateCountSummary(KEY_HIDDEN_PKGS, RomStealth.KEY_HIDDEN_PACKAGES,
                getString(R.string.rom_stealth_hidden_pkgs_summary));
        updateCountSummary(KEY_HIDE_A11Y, RomStealth.KEY_HIDE_A11Y_APPS,
                getString(R.string.rom_stealth_hide_a11y_summary));

        refreshAlwaysStrongStatus();

        Preference stPref = findPreference(KEY_ENGINE_STATUS);
        if (stPref != null) {
            String se = SELinux.isSELinuxEnforced() ? "Enforcing" : "Permissive";
            String svc = SystemProperties.get("init.svc.sys_cfg_sync", "stopped");
            String krel = System.getProperty("os.version", "unknown");
            stPref.setSummary("Kernel " + krel + " | SELinux " + se + " | Daemon " + svc);
        }
    }

    private void updateCountSummary(String prefKey, String secureKey, String emptySummary) {
        Preference pref = findPreference(prefKey);
        final Context ctx = getPrefContext();
        if (pref == null || ctx == null) return;
        Set<String> set = RomStealth.parseSet(
                Settings.Secure.getString(ctx.getContentResolver(), secureKey));
        if (set.isEmpty()) {
            pref.setSummary(emptySummary);
        } else {
            pref.setSummary(set.size() + " app(s) selected");
        }
    }

    private void bindAlwaysStrongControls() {
        final Context ctx = getPrefContext();
        if (ctx == null) return;

        bindGlobalSwitch(KEY_AS_ENABLED, AlwaysStrongEngine.KEY_ENABLED);
        bindGlobalSwitch(KEY_AS_PIF_ENABLED, AlwaysStrongEngine.KEY_PIF_ENABLED);
        bindGlobalSwitch(KEY_AS_SPOOF_PROPS, AlwaysStrongEngine.KEY_SPOOF_PROPS);
        bindGlobalSwitch(KEY_AS_SPOOF_VENDING, AlwaysStrongEngine.KEY_SPOOF_VENDING);
        bindGlobalSwitch(KEY_AS_KEYBOX_ENABLED, AlwaysStrongEngine.KEY_KEYBOX_ENABLED);
        bindGlobalSwitch(KEY_AS_AUTO_TARGET, AlwaysStrongEngine.KEY_AUTO_TARGET);
        bindGlobalSwitch(KEY_AS_SPOOF_PROVIDER, AlwaysStrongEngine.KEY_SPOOF_PROVIDER);

        bindPicker(KEY_AS_TARGET_APPS, AlwaysStrongEngine.KEY_TARGET_APPS,
                getString(R.string.rom_stealth_as_target_apps_title),
                getString(R.string.rom_stealth_as_target_apps_summary), false);

        Preference fetchKb = findPreference(KEY_AS_FETCH_KEYBOX);
        if (fetchKb != null) {
            fetchKb.setOnPreferenceClickListener(p -> {
                fetchKeyboxAsync();
                return true;
            });
        }

        Preference editKb = findPreference(KEY_AS_EDIT_KEYBOX);
        if (editKb != null) {
            editKb.setOnPreferenceClickListener(p -> {
                showTextConfigDialog(
                        "Manual Keybox XML",
                        "Paste full <AndroidAttestation>...</AndroidAttestation> XML or tap Clear.",
                        AlwaysStrongEngine.KEY_KEYBOX_XML,
                        true);
                return true;
            });
        }

        Preference fetchPif = findPreference(KEY_AS_FETCH_PIF);
        if (fetchPif != null) {
            fetchPif.setOnPreferenceClickListener(p -> {
                fetchLatestPifAsync();
                return true;
            });
        }

        Preference editPif = findPreference(KEY_AS_EDIT_PIF);
        if (editPif != null) {
            editPif.setOnPreferenceClickListener(p -> {
                showTextConfigDialog(
                        "Manual PIF Config",
                        "Paste or edit KEY=VALUE PIF fields (empty = no PIF spoofing).",
                        AlwaysStrongEngine.KEY_PIF_PROP,
                        false);
                return true;
            });
        }

        Preference restartGms = findPreference(KEY_AS_RESTART_GMS);
        if (restartGms != null) {
            restartGms.setOnPreferenceClickListener(p -> {
                restartPlayIntegrityStack();
                return true;
            });
        }
    }

    private void bindGlobalSwitch(String prefKey, final String globalKey) {
        SwitchPreference sw = (SwitchPreference) findPreference(prefKey);
        final Context ctx = getPrefContext();
        if (sw == null || ctx == null) return;
        boolean enabled = Settings.Global.getInt(ctx.getContentResolver(), globalKey, 0) == 1;
        sw.setChecked(enabled);
        sw.setOnPreferenceChangeListener((preference, newValue) -> {
            boolean on = Boolean.TRUE.equals(newValue);
            Settings.Global.putInt(ctx.getContentResolver(), globalKey, on ? 1 : 0);
            refreshAlwaysStrongStatus();
            return true;
        });
    }

    private void showTextConfigDialog(final String title, final String hint,
            final String globalKey, final boolean isKeybox) {
        final Context ctx = getPrefContext();
        if (ctx == null) return;
        String current = Settings.Global.getString(ctx.getContentResolver(), globalKey);
        if (current == null) current = "";

        final EditText input = new EditText(ctx);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        input.setMinLines(8);
        input.setMaxLines(14);
        input.setTextSize(11f);
        input.setText(current);
        input.setHint(hint);

        new AlertDialog.Builder(ctx)
                .setTitle(title)
                .setView(input)
                .setPositiveButton("Save", (d, w) -> {
                    String val = input.getText() != null ? input.getText().toString().trim() : "";
                    if (isKeybox && !val.isEmpty()) {
                        AlwaysStrongEngine.KeyboxBundle parsed = AlwaysStrongEngine.parseKeyboxXml(val);
                        if (parsed.isEmpty()) {
                            Toast.makeText(ctx, "Invalid keybox.xml (no valid EC/RSA key+chain)", Toast.LENGTH_LONG).show();
                            return;
                        }
                    } else if (!isKeybox && !val.isEmpty()) {
                        Map<String, String> pif = AlwaysStrongEngine.parseProp(val);
                        if (!pif.containsKey("FINGERPRINT")) {
                            Toast.makeText(ctx, "Invalid PIF config (FINGERPRINT= missing)", Toast.LENGTH_LONG).show();
                            return;
                        }
                    }
                    Settings.Global.putString(ctx.getContentResolver(), globalKey, val);
                    refreshAlwaysStrongStatus();
                    Toast.makeText(ctx, isKeybox ? "Keybox saved & verified" : "PIF config saved", Toast.LENGTH_SHORT).show();
                })
                .setNeutralButton("Clear", (d, w) -> {
                    Settings.Global.putString(ctx.getContentResolver(), globalKey, "");
                    refreshAlwaysStrongStatus();
                    Toast.makeText(ctx, isKeybox ? "Keybox cleared" : "PIF cleared", Toast.LENGTH_SHORT).show();
                })
                .setNegativeButton("Cancel", null)
                .show();
    }

    private void fetchKeyboxAsync() {
        final Context ctx = getPrefContext();
        if (ctx == null) return;
        Toast.makeText(ctx, "Fetching keybox from evoker.qzz.io...", Toast.LENGTH_SHORT).show();
        final Handler main = new Handler(Looper.getMainLooper());
        new Thread(() -> {
            try {
                String b64 = httpGet("https://evoker.qzz.io/key");
                byte[] decoded = Base64.decode(b64.trim(), Base64.DEFAULT);
                String xml = new String(decoded, StandardCharsets.UTF_8).trim();
                AlwaysStrongEngine.KeyboxBundle bundle = AlwaysStrongEngine.parseKeyboxXml(xml);
                if (bundle.isEmpty()) {
                    throw new IllegalStateException("Keybox crypto validation failed");
                }
                final String info = bundle.summary();
                main.post(() -> {
                    Settings.Global.putString(ctx.getContentResolver(),
                            AlwaysStrongEngine.KEY_KEYBOX_XML, xml);
                    refreshAlwaysStrongStatus();
                    Toast.makeText(ctx, "Keybox loaded: " + info, Toast.LENGTH_LONG).show();
                });
            } catch (Throwable t) {
                main.post(() -> Toast.makeText(ctx,
                        "Keybox fetch failed: " + t.getMessage(), Toast.LENGTH_LONG).show());
            }
        }, "AlwaysStrongKeyboxFetch").start();
    }

    private void fetchLatestPifAsync() {
        final Context ctx = getPrefContext();
        if (ctx == null) return;
        Toast.makeText(ctx, "Fetching bluejay.pif.prop...", Toast.LENGTH_SHORT).show();
        final Handler main = new Handler(Looper.getMainLooper());
        new Thread(() -> {
            String[] urls = new String[]{
                    "https://raw.githubusercontent.com/Vagelis1608/get_the_canary_miner/main/devices/bluejay.pif.prop",
                    "https://cdn.jsdelivr.net/gh/Vagelis1608/get_the_canary_miner@main/devices/bluejay.pif.prop"
            };
            Throwable lastErr = null;
            String body = null;
            for (String u : urls) {
                try {
                    String resp = httpGet(u);
                    if (resp != null && resp.contains("FINGERPRINT=google/")) {
                        body = resp.trim();
                        break;
                    }
                } catch (Throwable t) {
                    lastErr = t;
                }
            }
            if (body == null) {
                final String msg = lastErr != null ? lastErr.getMessage() : "No valid PIF returned";
                main.post(() -> Toast.makeText(ctx, "PIF fetch failed: " + msg, Toast.LENGTH_LONG).show());
                return;
            }
            final String pifText = body;
            Map<String, String> parsed = AlwaysStrongEngine.parseProp(pifText);
            final String label = parsed.getOrDefault("MODEL", "Pixel")
                    + " " + parsed.getOrDefault("ID", "")
                    + " (" + parsed.getOrDefault("SECURITY_PATCH", "") + ")";
            main.post(() -> {
                Settings.Global.putString(ctx.getContentResolver(),
                        AlwaysStrongEngine.KEY_PIF_PROP, pifText);
                refreshAlwaysStrongStatus();
                Toast.makeText(ctx, "PIF updated: " + label, Toast.LENGTH_LONG).show();
            });
        }, "AlwaysStrongPifFetch").start();
    }

    private static String httpGet(String urlStr) throws Exception {
        HttpURLConnection conn = (HttpURLConnection) new URL(urlStr).openConnection();
        conn.setConnectTimeout(12000);
        conn.setReadTimeout(15000);
        conn.setRequestProperty("User-Agent", "AlwaysStrong-Native/2.0");
        int code = conn.getResponseCode();
        if (code < 200 || code >= 300) {
            throw new IllegalStateException("HTTP " + code);
        }
        StringBuilder sb = new StringBuilder();
        try (BufferedReader br = new BufferedReader(
                new InputStreamReader(conn.getInputStream(), StandardCharsets.UTF_8))) {
            String line;
            while ((line = br.readLine()) != null) {
                sb.append(line).append('\n');
            }
        } finally {
            conn.disconnect();
        }
        return sb.toString();
    }

    private void restartPlayIntegrityStack() {
        final Context ctx = getPrefContext();
        if (ctx == null) return;
        try {
            ActivityManager am = (ActivityManager) ctx.getSystemService(Context.ACTIVITY_SERVICE);
            if (am != null) {
                am.clearApplicationUserData("com.android.vending", new IPackageDataObserver.Stub() {
                    @Override
                    public void onRemoveCompleted(String packageName, boolean succeeded) {}
                });
                am.forceStopPackage("com.android.vending");
                am.forceStopPackage("com.google.android.gms");
            }
            Toast.makeText(ctx, "Cleared Play Store data & restarted GMS/Vending", Toast.LENGTH_LONG).show();
        } catch (Throwable t) {
            Toast.makeText(ctx, "Restart failed: " + t.getMessage(), Toast.LENGTH_SHORT).show();
        }
    }

    private void refreshAlwaysStrongStatus() {
        final Context ctx = getPrefContext();
        if (ctx == null) return;

        boolean master = Settings.Global.getInt(ctx.getContentResolver(), AlwaysStrongEngine.KEY_ENABLED, 0) == 1;
        boolean pifOn = Settings.Global.getInt(ctx.getContentResolver(), AlwaysStrongEngine.KEY_PIF_ENABLED, 0) == 1;
        boolean propsOn = Settings.Global.getInt(ctx.getContentResolver(), AlwaysStrongEngine.KEY_SPOOF_PROPS, 0) == 1;
        boolean kbOn = Settings.Global.getInt(ctx.getContentResolver(), AlwaysStrongEngine.KEY_KEYBOX_ENABLED, 0) == 1;
        boolean autoTarget = Settings.Global.getInt(ctx.getContentResolver(), AlwaysStrongEngine.KEY_AUTO_TARGET, 0) == 1;
        boolean spOn = Settings.Global.getInt(ctx.getContentResolver(), AlwaysStrongEngine.KEY_SPOOF_PROVIDER, 0) == 1;

        String[] subKeys = new String[]{
                KEY_AS_PIF_ENABLED, KEY_AS_SPOOF_PROPS, KEY_AS_SPOOF_VENDING,
                KEY_AS_KEYBOX_ENABLED, KEY_AS_AUTO_TARGET, KEY_AS_TARGET_APPS,
                KEY_AS_SPOOF_PROVIDER
        };
        for (String k : subKeys) {
            Preference p = findPreference(k);
            if (p != null) {
                p.setEnabled(master);
            }
        }
        Preference targetPref = findPreference(KEY_AS_TARGET_APPS);
        if (targetPref != null) {
            Set<String> targets = RomStealth.parseSet(
                    Settings.Global.getString(ctx.getContentResolver(), AlwaysStrongEngine.KEY_TARGET_APPS));
            if (autoTarget) {
                targetPref.setSummary("All apps targeted (Auto-Target ON)");
            } else if (targets.isEmpty()) {
                targetPref.setSummary("GMS / Play Store / GSF (tap to add extra apps)");
            } else {
                targetPref.setSummary("GMS / Play Store / GSF + " + targets.size() + " extra app(s)");
            }
        }

        Preference st = findPreference(KEY_AS_STATUS);
        if (st == null) return;

        String kbXml = Settings.Global.getString(ctx.getContentResolver(), AlwaysStrongEngine.KEY_KEYBOX_XML);
        AlwaysStrongEngine.KeyboxBundle kbBundle = AlwaysStrongEngine.parseKeyboxXml(kbXml);
        String kbStatus = kbBundle.summary();

        String pifRaw = Settings.Global.getString(ctx.getContentResolver(), AlwaysStrongEngine.KEY_PIF_PROP);
        String pifStatus;
        if (pifRaw == null || pifRaw.trim().isEmpty()) {
            pifStatus = "Empty";
        } else {
            Map<String, String> pif = AlwaysStrongEngine.parseProp(pifRaw);
            pifStatus = pif.getOrDefault("MODEL", "Custom")
                    + " " + pif.getOrDefault("ID", "?")
                    + " / " + pif.getOrDefault("SECURITY_PATCH", "?");
        }

        if (!master) {
            st.setSummary("DISABLED (Zero hooks) | PIF: " + pifStatus + " | Keybox: " + kbStatus);
        } else {
            st.setSummary("ACTIVE | PIF: " + (pifOn ? (pifStatus + (propsOn ? " +Props" : "")) : "OFF")
                    + " | Keybox: " + (kbOn ? kbStatus : (spOn ? "BasicFallback" : "OFF")));
        }
    }
}
