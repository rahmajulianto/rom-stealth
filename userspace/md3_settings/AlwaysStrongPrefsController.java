package com.android.settings.stealth;

import android.app.Dialog;
import android.content.ContentResolver;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.os.Handler;
import android.os.Looper;
import android.os.RomStealth;
import android.provider.Settings;
import android.text.Editable;
import android.text.InputType;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import androidx.preference.Preference;
import androidx.preference.PreferenceCategory;
import androidx.preference.PreferenceFragmentCompat;
import androidx.preference.PreferenceScreen;
import androidx.preference.SwitchPreference;

import com.android.internal.util.custom.AlwaysStrongEngine;

import java.io.File;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Comparator;
import java.util.Date;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Native AlwaysStrong Play Integrity panel embedded directly inside Settings -> ROM Stealth.
 * - Matches AlwaysStrong's MD3 UI, UX, icons, bottom nav, and 28dp centered modals 1:1.
 * - Zero legacy AlertDialog; zero separate APK; all switches default to OFF (0) with zero hooks when disabled.
 */
public final class AlwaysStrongPrefsController {
    private static final String KEY_CAT = "stealth_alwaysstrong_category";
    private static final String KEY_ENTRY = "stealth_alwaysstrong_entry";
    private static final String KEY_STAY_AWAKE = "stealth_stay_awake";

    private static final List<String> CORE_PACKAGES = Arrays.asList(
            "com.google.android.gms",
            "com.android.vending",
            "com.google.android.gsf"
    );

    private AlwaysStrongPrefsController() {}

    private static Context getCtx(PreferenceFragmentCompat frag) {
        if (frag == null) return null;
        if (frag.getPreferenceManager() != null && frag.getPreferenceManager().getContext() != null) {
            return frag.getPreferenceManager().getContext();
        }
        return null;
    }

    public static void attach(final PreferenceFragmentCompat frag) {
        if (frag == null) return;
        final Context ctx = getCtx(frag);
        final PreferenceScreen screen = frag.getPreferenceScreen();
        if (ctx == null || screen == null) return;
        if (frag.findPreference(KEY_CAT) != null) return;

        PreferenceCategory cat = new PreferenceCategory(ctx);
        cat.setKey(KEY_CAT);
        cat.setTitle("Play Integrity");
        cat.setOrder(15);
        screen.addPreference(cat);

        Preference entry = new Preference(ctx);
        entry.setKey(KEY_ENTRY);
        entry.setTitle("AlwaysStrong Play Integrity");
        entry.setSummary("Off · Zero hooks active");
        entry.setOnPreferenceClickListener(p -> {
            showMainPanel(frag, 0);
            return true;
        });
        cat.addPreference(entry);

        if (frag.findPreference(KEY_STAY_AWAKE) == null) {
            SwitchPreference stayAwake = new SwitchPreference(ctx);
            stayAwake.setKey(KEY_STAY_AWAKE);
            stayAwake.setTitle("Stay Awake on USB");
            stayAwake.setSummary("Keep screen awake while connected to USB/charging without enabling Developer Options");
            stayAwake.setChecked(Settings.Global.getInt(
                    ctx.getContentResolver(), Settings.Global.STAY_ON_WHILE_PLUGGED_IN, 0) != 0);
            stayAwake.setOnPreferenceChangeListener((pref, newVal) -> {
                boolean on = Boolean.TRUE.equals(newVal);
                Settings.Global.putInt(
                        ctx.getContentResolver(),
                        Settings.Global.STAY_ON_WHILE_PLUGGED_IN,
                        on ? 7 : 0);
                return true;
            });
            PreferenceCategory sysCat = (PreferenceCategory) frag.findPreference("stealth_system_category");
            if (sysCat != null) {
                sysCat.addPreference(stayAwake);
            } else {
                screen.addPreference(stayAwake);
            }
        }
    }

    static String buildEntrySummary(Context ctx) {
        if (ctx == null) return "Off · Zero hooks active";
        ContentResolver cr = ctx.getContentResolver();
        boolean master = AlwaysStrongData.getBool(cr, AlwaysStrongEngine.KEY_ENABLED);
        if (!master) {
            return "Off · Zero hooks active";
        }
        String pifShort = AlwaysStrongData.shortPifLabel(cr);
        String kbShort = AlwaysStrongData.shortKeyboxLabel(cr);
        boolean pifOn = AlwaysStrongData.getBool(cr, AlwaysStrongEngine.KEY_PIF_ENABLED);
        boolean kbOn = AlwaysStrongData.getBool(cr, AlwaysStrongEngine.KEY_KEYBOX_ENABLED);
        String pPart = pifOn ? (pifShort != null ? pifShort : "PIF empty") : "PIF off";
        String kPart = kbOn ? (kbShort != null ? kbShort : "Keybox empty") : "Keybox off";
        AlwaysStrongEngine.RkpInfo rkp = AlwaysStrongData.activeRkpInfo(cr);
        String rPart = rkp.hasManufacturer() ? (" · RKP " + rkp.manufacturer) : "";
        return "Active · " + pPart + " · " + kPart + rPart;
    }

    public static void refresh(final PreferenceFragmentCompat frag) {
        if (frag == null) return;
        final Context ctx = getCtx(frag);
        if (ctx == null) return;
        Preference entry = frag.findPreference(KEY_ENTRY);
        if (entry == null) return;
        entry.setSummary(buildEntrySummary(ctx));
        Preference swPref = frag.findPreference(KEY_STAY_AWAKE);
        if (swPref instanceof SwitchPreference) {
            ((SwitchPreference) swPref).setChecked(Settings.Global.getInt(
                    ctx.getContentResolver(), Settings.Global.STAY_ON_WHILE_PLUGGED_IN, 0) != 0);
        }
    }

    static void openPanel(final PreferenceFragmentCompat frag, final int initialTab,
            final Runnable onClosed) {
        showMainPanel(frag, initialTab, onClosed);
    }

    // ---- Main Full-Screen AlwaysStrong MD3 Panel ----

    private static void showMainPanel(final PreferenceFragmentCompat frag, final int initialTab) {
        showMainPanel(frag, initialTab, null);
    }

    private static void showMainPanel(final PreferenceFragmentCompat frag, final int initialTab,
            final Runnable onClosed) {
        final Context ctx = getCtx(frag);
        if (ctx == null) return;
        final AlwaysStrongMd3.Palette pal = new AlwaysStrongMd3.Palette(AlwaysStrongMd3.resolveDarkMode(ctx));
        final Handler main = new Handler(Looper.getMainLooper());
        final AtomicBoolean busy = new AtomicBoolean(false);
        final int[] activeTab = new int[]{initialTab};

        final Dialog dialog = new Dialog(ctx, pal.dark
                ? android.R.style.Theme_Material_NoActionBar
                : android.R.style.Theme_Material_Light_NoActionBar);
        dialog.setCancelable(true);

        final FrameLayout overlayHost = new FrameLayout(ctx);
        overlayHost.setBackgroundColor(pal.bg);
        overlayHost.setLayoutParams(new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        LinearLayout root = new LinearLayout(ctx);
        root.setOrientation(LinearLayout.VERTICAL);

        // 1. Sticky Top Bar (Back left | collapsing "AlwaysStrong" title | Sync + Theme toggle right)
        LinearLayout topBar = new LinearLayout(ctx);
        topBar.setOrientation(LinearLayout.HORIZONTAL);
        topBar.setGravity(Gravity.CENTER_VERTICAL);
        topBar.setBackgroundColor(pal.bg);
        topBar.setTranslationZ(AlwaysStrongMd3.dpf(ctx, 2));
        topBar.setPadding(AlwaysStrongMd3.dp(ctx, 8), AlwaysStrongMd3.dp(ctx, 6),
                AlwaysStrongMd3.dp(ctx, 10), AlwaysStrongMd3.dp(ctx, 4));

        topBar.addView(AlwaysStrongMd3.makeIconButton(ctx, AlwaysStrongMd3.IC_BACK, pal.ink,
                "Navigate up", pal, v -> dialog.dismiss()));

        final LinearLayout stickyTitleRow = new LinearLayout(ctx);
        stickyTitleRow.setOrientation(LinearLayout.HORIZONTAL);
        stickyTitleRow.setGravity(Gravity.CENTER_VERTICAL);
        stickyTitleRow.setPadding(AlwaysStrongMd3.dp(ctx, 6), 0, AlwaysStrongMd3.dp(ctx, 6), 0);
        stickyTitleRow.setAlpha(0f);

        final TextView stickyTitle = new TextView(ctx);
        stickyTitle.setText("AlwaysStrong");
        stickyTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17.5f);
        stickyTitle.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        stickyTitle.setLetterSpacing(-0.02f);
        stickyTitle.setTextColor(pal.ink);
        stickyTitleRow.addView(stickyTitle);

        ImageView stickyHolly = new ImageView(ctx);
        stickyHolly.setImageDrawable(new AlwaysStrongMd3.GlyphDrawable(
                AlwaysStrongMd3.IC_HOLLY_STAR, pal.goldRim, 1.5f));
        LinearLayout.LayoutParams shLp = new LinearLayout.LayoutParams(
                AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 18));
        shLp.leftMargin = AlwaysStrongMd3.dp(ctx, 6);
        stickyTitleRow.addView(stickyHolly, shLp);

        topBar.addView(stickyTitleRow, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        final Runnable[] syncAllAction = new Runnable[1];
        topBar.addView(AlwaysStrongMd3.makeIconButton(ctx, AlwaysStrongMd3.IC_SYNC, pal.ink,
                "Sync and apply", pal, v -> {
                    if (syncAllAction[0] != null) syncAllAction[0].run();
                }));
        topBar.addView(AlwaysStrongMd3.makeIconButton(ctx,
                pal.dark ? AlwaysStrongMd3.IC_SUN : AlwaysStrongMd3.IC_MOON, pal.ink,
                "Toggle theme", pal, v -> {
                    AlwaysStrongMd3.toggleThemePreference(ctx, pal.dark);
                    int tab = activeTab[0];
                    dialog.dismiss();
                    showMainPanel(frag, tab, onClosed);
                }));
        root.addView(topBar);

        final View topBarLine = new View(ctx);
        topBarLine.setBackgroundColor(pal.goldLine);
        topBarLine.setAlpha(0f);
        root.addView(topBarLine, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, Math.max(1, AlwaysStrongMd3.dp(ctx, 1f))));

        // 2. Scrollable Content Area (Hero + Active Page)
        ScrollView scroll = new ScrollView(ctx);
        scroll.setFillViewport(true);
        scroll.setVerticalScrollBarEnabled(false);
        scroll.setClipToPadding(true);
        scroll.setClipChildren(true);
        final int collapsePx = AlwaysStrongMd3.dp(ctx, 36);
        scroll.getViewTreeObserver().addOnScrollChangedListener(() -> {
            int sy = scroll.getScrollY();
            float a = Math.max(0f, Math.min(1f, (sy - collapsePx * 0.5f) / (collapsePx * 0.8f)));
            stickyTitleRow.setAlpha(a);
            topBarLine.setAlpha(a);
        });

        LinearLayout scrollContent = new LinearLayout(ctx);
        scrollContent.setOrientation(LinearLayout.VERTICAL);
        scrollContent.setPadding(AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 2),
                AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 28));

        // Hero Title ("AlwaysStrong" 29sp bold + Nusantara v38 holly emblem + live subtitle)
        LinearLayout hero = new LinearLayout(ctx);
        hero.setOrientation(LinearLayout.VERTICAL);
        hero.setPadding(AlwaysStrongMd3.dp(ctx, 8), AlwaysStrongMd3.dp(ctx, 4),
                AlwaysStrongMd3.dp(ctx, 8), AlwaysStrongMd3.dp(ctx, 14));

        LinearLayout heroTitleRow = new LinearLayout(ctx);
        heroTitleRow.setOrientation(LinearLayout.HORIZONTAL);
        heroTitleRow.setGravity(Gravity.CENTER_VERTICAL);

        TextView heroTitle = new TextView(ctx);
        heroTitle.setText("AlwaysStrong");
        heroTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 29);
        heroTitle.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        heroTitle.setLetterSpacing(-0.03f);
        heroTitle.setTextColor(pal.ink);
        heroTitleRow.addView(heroTitle);

        ImageView heroHolly = new ImageView(ctx);
        heroHolly.setImageDrawable(new AlwaysStrongMd3.GlyphDrawable(
                AlwaysStrongMd3.IC_HOLLY_STAR, pal.goldRim, 1.5f));
        LinearLayout.LayoutParams hhLp = new LinearLayout.LayoutParams(
                AlwaysStrongMd3.dp(ctx, 24), AlwaysStrongMd3.dp(ctx, 24));
        hhLp.leftMargin = AlwaysStrongMd3.dp(ctx, 8);
        heroTitleRow.addView(heroHolly, hhLp);
        hero.addView(heroTitleRow);

        final TextView heroSub = new TextView(ctx);
        heroSub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
        heroSub.setTextColor(pal.sub);
        heroSub.setPadding(0, AlwaysStrongMd3.dp(ctx, 4), 0, 0);
        hero.addView(heroSub);
        scrollContent.addView(hero);

        final Runnable[] refreshPanelRef = new Runnable[1];

        // ============================================================
        // TAB 1: CONFIGURATION (Exact AlwaysStrong layout)
        // ============================================================
        final LinearLayout pgConfig = new LinearLayout(ctx);
        pgConfig.setOrientation(LinearLayout.VERTICAL);

        // 1A. Keybox Status Hero Card (key tile + name + badges + 3 verdict check circles)
        LinearLayout statusCard = AlwaysStrongMd3.makeCard(ctx, pal);
        LinearLayout statusRow = new LinearLayout(ctx);
        statusRow.setOrientation(LinearLayout.HORIZONTAL);
        statusRow.setGravity(Gravity.CENTER_VERTICAL);
        statusRow.setPadding(AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 15),
                AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 15));

        final FrameLayout statusKeyTile = AlwaysStrongMd3.makeSoftIconTile(
                ctx, AlwaysStrongMd3.IC_KEY, pal.goodSoft, pal.good, 36);
        LinearLayout.LayoutParams skLp = (LinearLayout.LayoutParams) statusKeyTile.getLayoutParams();
        skLp.rightMargin = AlwaysStrongMd3.dp(ctx, 12);
        statusRow.addView(statusKeyTile);

        LinearLayout statusTextCol = new LinearLayout(ctx);
        statusTextCol.setOrientation(LinearLayout.VERTICAL);
        final TextView statusTitle = new TextView(ctx);
        statusTitle.setText("Keybox status");
        statusTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        statusTitle.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        statusTitle.setTextColor(pal.ink);
        statusTextCol.addView(statusTitle);

        final TextView statusName = new TextView(ctx);
        statusName.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        statusName.setTextColor(pal.sub);
        statusName.setPadding(0, AlwaysStrongMd3.dp(ctx, 2), 0, 0);
        statusTextCol.addView(statusName);

        statusRow.addView(statusTextCol, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        // 3 integrity readiness circles (Basic · Device · Strong)
        LinearLayout checksRow = new LinearLayout(ctx);
        checksRow.setOrientation(LinearLayout.HORIZONTAL);
        checksRow.setGravity(Gravity.CENTER_VERTICAL);
        final AlwaysStrongMd3.GlyphDrawable[] checkDrawables = new AlwaysStrongMd3.GlyphDrawable[3];
        for (int i = 0; i < 3; i++) {
            ImageView civ = new ImageView(ctx);
            checkDrawables[i] = new AlwaysStrongMd3.GlyphDrawable(
                    AlwaysStrongMd3.IC_CHECK_CIRCLE, pal.track, 2.0f);
            civ.setImageDrawable(checkDrawables[i]);
            LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(
                    AlwaysStrongMd3.dp(ctx, 26), AlwaysStrongMd3.dp(ctx, 26));
            if (i > 0) clp.leftMargin = AlwaysStrongMd3.dp(ctx, 6);
            checksRow.addView(civ, clp);
        }
        statusRow.addView(checksRow);
        statusCard.addView(statusRow);

        // Live sync / operation progress banner inside status card (R-27 loading/error/success)
        final TextView liveFeedback = new TextView(ctx);
        liveFeedback.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        liveFeedback.setTextColor(pal.sub);
        liveFeedback.setPadding(AlwaysStrongMd3.dp(ctx, 18), 0,
                AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 13));
        liveFeedback.setVisibility(View.GONE);
        statusCard.addView(liveFeedback);
        pgConfig.addView(statusCard);

        // 1B. Section: Engine (Master Switch: zero hooks when OFF, instant toggle without reboot)
        pgConfig.addView(AlwaysStrongMd3.makeSectionLabel(ctx, "Engine", pal, false));
        LinearLayout engineCard = AlwaysStrongMd3.makeCard(ctx, pal);
        final TextView[] masterSubRef = new TextView[1];
        final AlwaysStrongMd3.Md3Switch[] masterSwRef = new AlwaysStrongMd3.Md3Switch[1];
        engineCard.addView(makeSwitchRow(ctx, pal, AlwaysStrongMd3.IC_PULSE, AlwaysStrongMd3.TILE_PINE,
                "AlwaysStrong engine", "Off · Zero hooks active", masterSubRef, masterSwRef,
                (sw, on) -> {
                    AlwaysStrongData.setBool(ctx.getContentResolver(), AlwaysStrongEngine.KEY_ENABLED, on);
                    refresh(frag);
                    if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                    AlwaysStrongMd3.showFloatingToast(overlayHost,
                            on ? "Engine enabled" : "Engine disabled (stock behavior)", pal);
                }));
        pgConfig.addView(engineCard);

        // 1C. Section: Automatic (Fingerprint, Keybox, Sync & Apply)
        pgConfig.addView(AlwaysStrongMd3.makeSectionLabel(ctx, "Automatic", pal, false));
        LinearLayout autoCard = AlwaysStrongMd3.makeCard(ctx, pal);

        final TextView[] fpSubRef = new TextView[1];
        final AlwaysStrongMd3.Md3Switch[] fpSwRef = new AlwaysStrongMd3.Md3Switch[1];
        LinearLayout fpRow = makeSwitchRow(ctx, pal, AlwaysStrongMd3.IC_FINGERPRINT, AlwaysStrongMd3.TILE_SPRUCE,
                "Fingerprint", "Automatic Pixel refresh", fpSubRef, fpSwRef,
                (sw, on) -> {
                    ContentResolver cr = ctx.getContentResolver();
                    AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_PIF_ENABLED, on);
                    if (on) {
                        AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_ENABLED, true);
                        AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_SPOOF_PROPS, true);
                        AlwaysStrongData.setBool(cr, AlwaysStrongData.KEY_CUSTOM_PIF, false);
                        if (AlwaysStrongData.shortPifLabel(cr) == null) {
                            runFetchSinglePif(ctx, main, pal, busy, overlayHost, liveFeedback,
                                    "bluejay", false, () -> {
                                        refresh(frag);
                                        if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                                    });
                        }
                    }
                    refresh(frag);
                    if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                });
        autoCard.addView(fpRow);
        autoCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 66, 0));

        final TextView[] kbAutoSubRef = new TextView[1];
        final AlwaysStrongMd3.Md3Switch[] kbAutoSwRef = new AlwaysStrongMd3.Md3Switch[1];
        final LinearLayout kbAutoRow = makeSwitchRow(ctx, pal, AlwaysStrongMd3.IC_KEY, AlwaysStrongMd3.TILE_GOLD,
                "Keybox", "Auto fetch · evoker.qzz.io", kbAutoSubRef, kbAutoSwRef,
                (sw, on) -> {
                    ContentResolver cr = ctx.getContentResolver();
                    AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_KEYBOX_ENABLED, on);
                    if (on) {
                        AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_ENABLED, true);
                        if (AlwaysStrongData.shortKeyboxLabel(cr) == null
                                && !AlwaysStrongData.getBool(cr, AlwaysStrongData.KEY_CUSTOM_KEYBOX)) {
                            runFetchDefaultKeybox(ctx, main, pal, busy, overlayHost, liveFeedback, () -> {
                                refresh(frag);
                                if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                            });
                        }
                    }
                    refresh(frag);
                    if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                });
        autoCard.addView(kbAutoRow);
        autoCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 66, 0));

        final TextView[] syncBtnRef = new TextView[1];
        autoCard.addView(makeActionPillRow(ctx, pal, AlwaysStrongMd3.IC_SYNC, AlwaysStrongMd3.TILE_CRIMSON,
                "Sync & Apply", "Fetch latest PIF + keybox & restart GMS", "Run", true, syncBtnRef, () -> {
                    if (syncAllAction[0] != null) syncAllAction[0].run();
                }));
        pgConfig.addView(autoCard);

        // 1D. Section: Keybox (Custom keybox switch + Select keybox file row with trash icon)
        pgConfig.addView(AlwaysStrongMd3.makeSectionLabel(ctx, "Keybox", pal, false));
        LinearLayout kbCard = AlwaysStrongMd3.makeCard(ctx, pal);

        final TextView[] ckSwSubRef = new TextView[1];
        final AlwaysStrongMd3.Md3Switch[] ckSwRef = new AlwaysStrongMd3.Md3Switch[1];
        final LinearLayout ckPickRow;
        final View ckDivider = AlwaysStrongMd3.makeDivider(ctx, pal, 66, 0);

        LinearLayout ckToggleRow = makeSwitchRow(ctx, pal, AlwaysStrongMd3.IC_KEY, AlwaysStrongMd3.TILE_GOLD,
                "Custom keybox", "Use your own, auto-fetch off", ckSwSubRef, ckSwRef,
                (sw, on) -> {
                    AlwaysStrongData.setBool(ctx.getContentResolver(), AlwaysStrongData.KEY_CUSTOM_KEYBOX, on);
                    refresh(frag);
                    if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                });
        kbCard.addView(ckToggleRow);
        kbCard.addView(ckDivider);

        final TextView[] ckFileTitleRef = new TextView[1];
        final TextView[] ckFileSubRef = new TextView[1];
        final View[] ckDelBtnRef = new View[1];
        ckPickRow = makeNavTileRow(ctx, pal, AlwaysStrongMd3.IC_FOLDER, AlwaysStrongMd3.TILE_GOLD,
                "Select keybox file", "Local .xml, Evoker keys, or paste",
                ckFileTitleRef, ckFileSubRef, ckDelBtnRef,
                () -> {
                    ContentResolver cr = ctx.getContentResolver();
                    Settings.Global.putString(cr, AlwaysStrongEngine.KEY_KEYBOX_XML, "");
                    Settings.Global.putString(cr, AlwaysStrongData.KEY_KEYBOX_NAME, "");
                    AlwaysStrongData.setBool(cr, AlwaysStrongData.KEY_CUSTOM_KEYBOX, false);
                    AlwaysStrongMd3.showFloatingToast(overlayHost, "Saved keybox removed", pal);
                    refresh(frag);
                    if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                },
                () -> showCustomKeyboxSourceModal(ctx, main, pal, busy, overlayHost, liveFeedback, () -> {
                    refresh(frag);
                    if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                }));
        kbCard.addView(ckPickRow);
        pgConfig.addView(kbCard);

        // 1E. Section: Settings (Target apps, Restart GMS, Collect diagnostics)
        pgConfig.addView(AlwaysStrongMd3.makeSectionLabel(ctx, "Settings", pal, false));
        LinearLayout setCard = AlwaysStrongMd3.makeCard(ctx, pal);
        final TextView[] targetSubRef = new TextView[1];
        setCard.addView(makeNavTileRow(ctx, pal, AlwaysStrongMd3.IC_APPS, AlwaysStrongMd3.TILE_BERRY,
                "Target apps", "GMS, Play Store, GSF", null, targetSubRef, null, null,
                () -> showMd3TargetAppsModal(ctx, pal, overlayHost, () -> {
                    refresh(frag);
                    if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                })));
        setCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 66, 0));
        setCard.addView(makeNavTileRow(ctx, pal, AlwaysStrongMd3.IC_RESTART, AlwaysStrongMd3.TILE_COCOA,
                "Restart Play Store & GMS", "Clear Play Store data & reload hooks", null, null, null, null,
                () -> {
                    AlwaysStrongData.restartPlayIntegrityStack(ctx, true);
                    AlwaysStrongMd3.showFloatingToast(overlayHost,
                            "Cleared Play Store data & restarted GMS", pal);
                }));
        setCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 66, 0));
        setCard.addView(makeNavTileRow(ctx, pal, AlwaysStrongMd3.IC_LOG, AlwaysStrongMd3.TILE_COCOA,
                "Collect logs", "Save diagnostic report to Download", null, null, null, null,
                () -> {
                    try {
                        String path = AlwaysStrongData.exportDiagnostics(ctx);
                        AlwaysStrongMd3.showFloatingToast(overlayHost, "Saved " + new File(path).getName(), pal);
                    } catch (Throwable t) {
                        AlwaysStrongMd3.showFloatingToast(overlayHost,
                                "Log export failed: " + t.getMessage(), pal);
                    }
                }));
        pgConfig.addView(setCard);

        TextView footNote = new TextView(ctx);
        footNote.setText("AlwaysStrong Native · Nusantara Christmas Edition");
        footNote.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        footNote.setTextColor(pal.sub);
        footNote.setGravity(Gravity.CENTER);
        footNote.setPadding(0, AlwaysStrongMd3.dp(ctx, 18), 0, AlwaysStrongMd3.dp(ctx, 6));
        pgConfig.addView(footNote);

        // ============================================================
        // TAB 2: ADVANCED (Exact AlwaysStrong Advanced layout)
        // ============================================================
        final LinearLayout pgAdv = new LinearLayout(ctx);
        pgAdv.setOrientation(LinearLayout.VERTICAL);
        pgAdv.setVisibility(View.GONE);

        TextView advNote = new TextView(ctx);
        advNote.setText("For edge cases, the defaults are what pass STRONG. Leave them unless an app needs it.");
        advNote.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        advNote.setTextColor(pal.sub);
        advNote.setPadding(AlwaysStrongMd3.dp(ctx, 8), 0, AlwaysStrongMd3.dp(ctx, 8), AlwaysStrongMd3.dp(ctx, 6));
        pgAdv.addView(advNote);

        // 2A. Fingerprint source (Import fingerprint + Beta fingerprints inline accordion)
        pgAdv.addView(AlwaysStrongMd3.makeSectionLabel(ctx, "Fingerprint source", pal, false));
        LinearLayout fpSrcCard = AlwaysStrongMd3.makeCard(ctx, pal);

        final TextView[] impTitleRef = new TextView[1];
        final TextView[] impSubRef = new TextView[1];
        final View[] impDelRef = new View[1];
        fpSrcCard.addView(makeNavTileRow(ctx, pal, AlwaysStrongMd3.IC_DOWNLOAD, AlwaysStrongMd3.TILE_SPRUCE,
                "Import fingerprint", "Load a pif.json or pif.prop file",
                impTitleRef, impSubRef, impDelRef,
                () -> {
                    ContentResolver cr = ctx.getContentResolver();
                    Settings.Global.putString(cr, AlwaysStrongEngine.KEY_PIF_PROP, "");
                    Settings.Global.putString(cr, AlwaysStrongData.KEY_PIF_NAME, "");
                    AlwaysStrongData.setBool(cr, AlwaysStrongData.KEY_CUSTOM_PIF, false);
                    AlwaysStrongMd3.showFloatingToast(overlayHost, "Saved fingerprint removed", pal);
                    refresh(frag);
                    if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                },
                () -> showImportPifSourceModal(ctx, main, pal, busy, overlayHost, liveFeedback, () -> {
                    refresh(frag);
                    if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                })));
        fpSrcCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 66, 0));

        // Beta fingerprints accordion header + expandable list
        final LinearLayout betaListContainer = new LinearLayout(ctx);
        betaListContainer.setOrientation(LinearLayout.VERTICAL);
        betaListContainer.setVisibility(View.GONE);
        final boolean[] betaExpanded = new boolean[]{false};
        final boolean[] betaLoaded = new boolean[]{false};
        final List<String> betaCodesCache = new ArrayList<>();
        final ImageView[] betaChevRef = new ImageView[1];

        final Runnable renderBetaRows = () -> {
            betaListContainer.removeAllViews();
            String activeCode = AlwaysStrongData.activeBetaCodename(ctx.getContentResolver());
            for (final String code : betaCodesCache) {
                betaListContainer.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 66, 0));
                String model = AlwaysStrongData.BETA_MODELS.getOrDefault(code, code);
                boolean isSel = code.equalsIgnoreCase(activeCode);
                boolean isRec = AlwaysStrongData.BETA_RECOMMENDED.contains(code);

                LinearLayout brow = new LinearLayout(ctx);
                brow.setOrientation(LinearLayout.HORIZONTAL);
                brow.setGravity(Gravity.CENTER_VERTICAL);
                brow.setMinimumHeight(AlwaysStrongMd3.dp(ctx, 54));
                brow.setPadding(AlwaysStrongMd3.dp(ctx, 66), AlwaysStrongMd3.dp(ctx, 10),
                        AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 10));
                brow.setFocusable(true);
                brow.setClickable(true);
                brow.setBackground(AlwaysStrongMd3.pressableBackground(
                        Color.TRANSPARENT, pal.press, pal.accent, AlwaysStrongMd3.dp(ctx, 2), 0));

                LinearLayout bcol = new LinearLayout(ctx);
                bcol.setOrientation(LinearLayout.VERTICAL);
                TextView bm = new TextView(ctx);
                bm.setText(model);
                bm.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.5f);
                bm.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
                bm.setTextColor(isSel ? pal.accent : pal.ink);
                bcol.addView(bm);

                TextView bc = new TextView(ctx);
                bc.setText(code);
                bc.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);
                bc.setTextColor(pal.sub);
                bcol.addView(bc);
                brow.addView(bcol, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

                if (isRec) {
                    TextView recBadge = AlwaysStrongMd3.makeBadge(ctx, "REC", pal.goodSoft, pal.good);
                    LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(
                            ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
                    blp.rightMargin = AlwaysStrongMd3.dp(ctx, 10);
                    brow.addView(recBadge, blp);
                }

                if (isSel) {
                    ImageView ck = new ImageView(ctx);
                    ck.setImageDrawable(new AlwaysStrongMd3.GlyphDrawable(
                            AlwaysStrongMd3.IC_CHECK, pal.accent, 2.2f));
                    brow.addView(ck, new LinearLayout.LayoutParams(
                            AlwaysStrongMd3.dp(ctx, 20), AlwaysStrongMd3.dp(ctx, 20)));
                }

                brow.setOnClickListener(v -> runFetchSinglePif(ctx, main, pal, busy,
                        overlayHost, liveFeedback, code, true, () -> {
                            refresh(frag);
                            if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                        }));
                betaListContainer.addView(brow);
            }
        };

        LinearLayout betaHeadRow = new LinearLayout(ctx);
        betaHeadRow.setOrientation(LinearLayout.HORIZONTAL);
        betaHeadRow.setGravity(Gravity.CENTER_VERTICAL);
        betaHeadRow.setMinimumHeight(AlwaysStrongMd3.dp(ctx, 62));
        betaHeadRow.setPadding(AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 12),
                AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 12));
        betaHeadRow.setFocusable(true);
        betaHeadRow.setClickable(true);
        betaHeadRow.setBackground(AlwaysStrongMd3.pressableBackground(
                Color.TRANSPARENT, pal.press, pal.accent, AlwaysStrongMd3.dp(ctx, 2), 0));

        FrameLayout betaTile = AlwaysStrongMd3.makeIconTile(ctx, AlwaysStrongMd3.IC_STAR, AlwaysStrongMd3.TILE_BERRY);
        ((LinearLayout.LayoutParams) betaTile.getLayoutParams()).rightMargin = AlwaysStrongMd3.dp(ctx, 14);
        betaHeadRow.addView(betaTile);

        LinearLayout betaCol = new LinearLayout(ctx);
        betaCol.setOrientation(LinearLayout.VERTICAL);
        TextView bt = new TextView(ctx);
        bt.setText("Beta fingerprints");
        bt.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        bt.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        bt.setTextColor(pal.ink);
        betaCol.addView(bt);
        TextView bs = new TextView(ctx);
        bs.setText("Recommended: bluejay, cubs, tangorpro");
        bs.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        bs.setTextColor(pal.sub);
        betaCol.addView(bs);
        betaHeadRow.addView(betaCol, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        ImageView bChev = new ImageView(ctx);
        bChev.setImageDrawable(new AlwaysStrongMd3.GlyphDrawable(
                AlwaysStrongMd3.IC_CHEV_DOWN, pal.faint, 2.0f));
        betaChevRef[0] = bChev;
        betaHeadRow.addView(bChev, new LinearLayout.LayoutParams(
                AlwaysStrongMd3.dp(ctx, 20), AlwaysStrongMd3.dp(ctx, 20)));

        betaHeadRow.setOnClickListener(v -> {
            betaExpanded[0] = !betaExpanded[0];
            betaListContainer.setVisibility(betaExpanded[0] ? View.VISIBLE : View.GONE);
            betaChevRef[0].animate().rotation(betaExpanded[0] ? 180f : 0f).setDuration(200).start();
            if (betaExpanded[0] && !betaLoaded[0]) {
                betaLoaded[0] = true;
                betaListContainer.removeAllViews();
                TextView loading = new TextView(ctx);
                loading.setText("Loading Pixel Canary models...");
                loading.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
                loading.setTextColor(pal.sub);
                loading.setGravity(Gravity.CENTER);
                loading.setPadding(0, AlwaysStrongMd3.dp(ctx, 18), 0, AlwaysStrongMd3.dp(ctx, 18));
                betaListContainer.addView(loading);
                new Thread(() -> {
                    List<String> codes = AlwaysStrongData.fetchBetaDeviceList();
                    main.post(() -> {
                        betaCodesCache.clear();
                        betaCodesCache.addAll(codes);
                        renderBetaRows.run();
                    });
                }, "AlwaysStrongBetaList").start();
            }
        });
        fpSrcCard.addView(betaHeadRow);
        fpSrcCard.addView(betaListContainer);
        pgAdv.addView(fpSrcCard);

        // 2B. Section: Spoof variables (Exact AlwaysStrong single-line monospace rows)
        pgAdv.addView(AlwaysStrongMd3.makeSectionLabel(ctx, "Spoof variables", pal, false));
        LinearLayout spoofCard = AlwaysStrongMd3.makeCard(ctx, pal);
        final List<AlwaysStrongMd3.Md3Switch> spoofSwitches = new ArrayList<>();
        final List<View> spoofRows = new ArrayList<>();
        final String[] spoofKeys = new String[]{
                AlwaysStrongEngine.KEY_PIF_ENABLED,
                AlwaysStrongEngine.KEY_SPOOF_PROPS,
                AlwaysStrongEngine.KEY_SPOOF_PROVIDER,
                AlwaysStrongEngine.KEY_SPOOF_VENDING,
                "always_strong_spoof_signature",
                "always_strong_spoof_vending_sdk"
        };
        final String[] spoofLabels = new String[]{
                "spoofBuild",
                "spoofProps",
                "spoofProvider",
                "spoofVendingFinger",
                "spoofSignature",
                "spoofVendingSdk"
        };
        for (int i = 0; i < spoofKeys.length; i++) {
            final String key = spoofKeys[i];
            LinearLayout row = makeCodeFlagRow(ctx, pal, spoofLabels[i], null, spoofSwitches,
                    (sw, on) -> {
                        AlwaysStrongData.setBool(ctx.getContentResolver(), key, on);
                        refresh(frag);
                        if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                    });
            spoofRows.add(row);
            spoofCard.addView(row);
            if (i < spoofKeys.length - 1) {
                spoofCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 18, 18));
            }
        }
        pgAdv.addView(spoofCard);

        // 2C. Section: ROM (Block ROM spoof, Clean ROM traces, Hide ROM identity - exact AlwaysStrong parity)
        pgAdv.addView(AlwaysStrongMd3.makeSectionLabel(ctx, "ROM", pal, false));
        LinearLayout romCard = AlwaysStrongMd3.makeCard(ctx, pal);
        final AlwaysStrongMd3.Md3Switch[] blockRomSwRef = new AlwaysStrongMd3.Md3Switch[1];
        final AlwaysStrongMd3.Md3Switch[] cleanTracesSwRef = new AlwaysStrongMd3.Md3Switch[1];
        final AlwaysStrongMd3.Md3Switch[] hideRomIdSwRef = new AlwaysStrongMd3.Md3Switch[1];
        final LinearLayout blockRomRow = makeSwitchRow(ctx, pal, AlwaysStrongMd3.IC_SHIELD_OFF,
                AlwaysStrongMd3.TILE_CRIMSON, "Block ROM spoof",
                "Disable PixelProps / pihooks engines", null, blockRomSwRef,
                (sw, on) -> {
                    AlwaysStrongData.setBool(ctx.getContentResolver(),
                            AlwaysStrongEngine.KEY_BLOCK_ROM_SPOOF, on);
                    refresh(frag);
                    if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                });
        romCard.addView(blockRomRow);
        romCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 66, 0));
        final LinearLayout cleanTracesRow = makeSwitchRow(ctx, pal, AlwaysStrongMd3.IC_BROOM,
                AlwaysStrongMd3.TILE_PINE, "Clean ROM traces",
                "Fewer traces: plain build name, tidy props", null, cleanTracesSwRef,
                (sw, on) -> {
                    AlwaysStrongData.setBool(ctx.getContentResolver(),
                            AlwaysStrongEngine.KEY_CLEAN_ROM_TRACES, on);
                    refresh(frag);
                    if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                });
        romCard.addView(cleanTracesRow);
        romCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 66, 0));
        final LinearLayout hideRomIdRow = makeSwitchRow(ctx, pal, AlwaysStrongMd3.IC_EYE_OFF,
                AlwaysStrongMd3.TILE_GOLD, "Hide ROM identity",
                "Also hides ROM version & custom build props", null, hideRomIdSwRef,
                (sw, on) -> {
                    AlwaysStrongData.setBool(ctx.getContentResolver(),
                            AlwaysStrongEngine.KEY_HIDE_ROM_IDENTITY, on);
                    refresh(frag);
                    if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                });
        romCard.addView(hideRomIdRow);
        pgAdv.addView(romCard);

        // 2D. Section: Targeting
        pgAdv.addView(AlwaysStrongMd3.makeSectionLabel(ctx, "Targeting", pal, false));
        LinearLayout targetAdvCard = AlwaysStrongMd3.makeCard(ctx, pal);
        final AlwaysStrongMd3.Md3Switch[] autoTargetSwRef = new AlwaysStrongMd3.Md3Switch[1];
        final LinearLayout autoTargetRow = makeSwitchRow(ctx, pal, AlwaysStrongMd3.IC_TARGET,
                AlwaysStrongMd3.TILE_BERRY, "Auto targeting",
                "Apply keybox attestation to all installed apps", null, autoTargetSwRef,
                (sw, on) -> {
                    AlwaysStrongData.setBool(ctx.getContentResolver(), AlwaysStrongEngine.KEY_AUTO_TARGET, on);
                    refresh(frag);
                    if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                });
        targetAdvCard.addView(autoTargetRow);
        pgAdv.addView(targetAdvCard);

        // 2E. Section: Manufacturer Matcher (Integrated RKP-Mfr-Auto-Match, exact AlwaysStrong parity)
        pgAdv.addView(AlwaysStrongMd3.makeSectionLabel(ctx, "Manufacturer Matcher", pal, false));
        LinearLayout mmCard = AlwaysStrongMd3.makeCard(ctx, pal);
        final TextView[] mmSubRef = new TextView[1];
        final AlwaysStrongMd3.Md3Switch[] mmSwRef = new AlwaysStrongMd3.Md3Switch[1];
        final LinearLayout mmRow = makeSwitchRow(ctx, pal, AlwaysStrongMd3.IC_MFR_MATCH,
                AlwaysStrongMd3.TILE_SPRUCE, "Match manufacturer",
                "Report your OEM as the keybox brand", mmSubRef, mmSwRef,
                (sw, on) -> {
                    ContentResolver cr = ctx.getContentResolver();
                    AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_RKP_MFR_ENABLED, on);
                    if (AlwaysStrongData.getBool(cr, AlwaysStrongEngine.KEY_RKP_MFR_RECYCLE)) {
                        AlwaysStrongData.restartPlayIntegrityStack(ctx, false);
                    }
                    refresh(frag);
                    if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                });
        // Tap row opens MD3 Manufacturer Matcher detail modal; switch toggles directly
        mmRow.setOnClickListener(v -> showMd3ManufacturerMatcherModal(ctx, pal, overlayHost, () -> {
            refresh(frag);
            if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
        }));
        mmCard.addView(mmRow);
        pgAdv.addView(mmCard);

        // 2D. Section: Reset
        pgAdv.addView(AlwaysStrongMd3.makeSectionLabel(ctx, "Reset", pal, false));
        LinearLayout resetCard = AlwaysStrongMd3.makeCard(ctx, pal);
        TextView[] resetTitleRef = new TextView[1];
        resetCard.addView(makeNavTileRow(ctx, pal, AlwaysStrongMd3.IC_RESET, AlwaysStrongMd3.TILE_CRIMSON,
                "Reset to defaults", "Clear saved PIF, keybox, target apps & turn hooks off",
                resetTitleRef, null, null, null,
                () -> showMd3ResetModal(ctx, pal, overlayHost, () -> {
                    refresh(frag);
                    if (refreshPanelRef[0] != null) refreshPanelRef[0].run();
                })));
        if (resetTitleRef[0] != null) resetTitleRef[0].setTextColor(pal.danger);
        pgAdv.addView(resetCard);

        scrollContent.addView(pgConfig);
        scrollContent.addView(pgAdv);
        scroll.addView(scrollContent);
        root.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        // 3. Bottom Navigation Bar (Configuration | Advanced, Christmas MD3 pill indicator)
        View navBorder = new View(ctx);
        navBorder.setBackgroundColor(pal.goldLine);
        root.addView(navBorder, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, Math.max(1, AlwaysStrongMd3.dp(ctx, 1f))));

        LinearLayout bottomNav = new LinearLayout(ctx);
        bottomNav.setOrientation(LinearLayout.HORIZONTAL);
        bottomNav.setBackgroundColor(pal.nav);
        bottomNav.setTranslationZ(AlwaysStrongMd3.dpf(ctx, 2));
        bottomNav.setPadding(AlwaysStrongMd3.dp(ctx, 20), AlwaysStrongMd3.dp(ctx, 8),
                AlwaysStrongMd3.dp(ctx, 20), AlwaysStrongMd3.dp(ctx, 10));

        final NavTabViews tabConfig = makeBottomNavTab(ctx, pal, AlwaysStrongMd3.IC_TAB_CONFIG, "Configuration");
        final NavTabViews tabAdv = makeBottomNavTab(ctx, pal, AlwaysStrongMd3.IC_TAB_ADV, "Advanced");
        bottomNav.addView(tabConfig.root, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        bottomNav.addView(tabAdv.root, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        root.addView(bottomNav);

        // Refresh Panel State
        final Runnable refreshPanel = () -> {
            ContentResolver cr = ctx.getContentResolver();
            boolean master = AlwaysStrongData.getBool(cr, AlwaysStrongEngine.KEY_ENABLED);
            boolean pifOn = AlwaysStrongData.getBool(cr, AlwaysStrongEngine.KEY_PIF_ENABLED);
            boolean kbOn = AlwaysStrongData.getBool(cr, AlwaysStrongEngine.KEY_KEYBOX_ENABLED);
            boolean customKb = AlwaysStrongData.getBool(cr, AlwaysStrongData.KEY_CUSTOM_KEYBOX);
            boolean customPif = AlwaysStrongData.getBool(cr, AlwaysStrongData.KEY_CUSTOM_PIF);
            boolean autoTarget = AlwaysStrongData.getBool(cr, AlwaysStrongEngine.KEY_AUTO_TARGET);

            String pifFull = AlwaysStrongData.detailedPifLabel(cr);
            String pifModel = AlwaysStrongData.activePifModel(cr);
            String kbFull = AlwaysStrongData.detailedKeyboxLabel(cr);
            String kbName = AlwaysStrongData.getStr(cr, AlwaysStrongData.KEY_KEYBOX_NAME);
            String pifName = AlwaysStrongData.getStr(cr, AlwaysStrongData.KEY_PIF_NAME);

            if (activeTab[0] == 1) {
                heroSub.setText("Edge cases, defaults already pass");
            } else if (!master) {
                heroSub.setText("Engine off · Zero hooks active");
            } else if (pifModel != null && pifOn) {
                heroSub.setText("Spoofing " + pifModel);
            } else if (kbFull != null && kbOn) {
                heroSub.setText("Attestation active · PIF off");
            } else {
                heroSub.setText("Engine on · Load PIF & keybox");
            }

            // Status Card + 3 readiness circles
            boolean pifReady = master && pifOn && pifFull != null;
            boolean kbReady = master && kbOn && kbFull != null;
            int statusTileBg = (!master) ? pal.field : (kbReady ? pal.goodSoft : pal.amberSoft);
            int statusTileFg = (!master) ? pal.sub : (kbReady ? pal.good : pal.amber);
            statusKeyTile.setBackground(AlwaysStrongMd3.roundedRect(
                    statusTileBg, 0, 0, AlwaysStrongMd3.dpf(ctx, 12)));
            if (statusKeyTile.getChildCount() > 0 && statusKeyTile.getChildAt(0) instanceof ImageView) {
                ((ImageView) statusKeyTile.getChildAt(0)).setImageDrawable(
                        new AlwaysStrongMd3.GlyphDrawable(AlwaysStrongMd3.IC_KEY, statusTileFg, 1.9f));
            }
            if (!master) {
                statusTitle.setText("Keybox status");
                statusName.setText("Disabled · Zero hooks active");
            } else if (kbFull != null) {
                statusTitle.setText("Keybox status");
                String label = !kbName.isEmpty() ? kbName.replaceAll("(?i)\\.xml$", "") : "evokerrkey";
                AlwaysStrongEngine.RkpInfo rkp = AlwaysStrongData.activeRkpInfo(cr);
                String rkpTag = rkp.hasManufacturer() ? (" · RKP " + rkp.manufacturer) : "";
                statusName.setText(label + rkpTag + " · " + kbFull);
            } else {
                statusTitle.setText("Keybox status");
                statusName.setText("Not loaded · Tap Sync & Apply or import");
            }
            // Circle 0: Basic (PIF ready), Circle 1: Device (PIF+Keybox), Circle 2: Strong (PIF+Keybox)
            checkDrawables[0].setCheckColors(pifReady ? pal.checkGreen : pal.track,
                    pifReady ? pal.checkMark : pal.sub);
            checkDrawables[1].setCheckColors((pifReady && kbReady) ? pal.checkGreen : pal.track,
                    (pifReady && kbReady) ? pal.checkMark : pal.sub);
            checkDrawables[2].setCheckColors((pifReady && kbReady) ? pal.checkGreen : pal.track,
                    (pifReady && kbReady) ? pal.checkMark : pal.sub);

            // Engine switch
            if (masterSwRef[0] != null) masterSwRef[0].setCheckedSilent(master);
            if (masterSubRef[0] != null) {
                masterSubRef[0].setText(master
                        ? "Active · Native hooks enabled (toggle off anytime)"
                        : "Off · Zero hooks active (stock device)");
            }

            // Automatic rows
            if (fpSwRef[0] != null) {
                fpSwRef[0].setCheckedSilent(pifOn);
                fpSwRef[0].setEnabled(master || !pifOn);
            }
            if (fpSubRef[0] != null) {
                fpSubRef[0].setText(pifFull != null ? pifFull : "Automatic Pixel 6a Canary refresh");
            }
            if (kbAutoSwRef[0] != null) {
                kbAutoSwRef[0].setCheckedSilent(kbOn && !customKb);
                kbAutoSwRef[0].setEnabled(!customKb);
                kbAutoRow.setAlpha(customKb ? 0.5f : 1.0f);
            }
            if (kbAutoSubRef[0] != null) {
                kbAutoSubRef[0].setText(customKb
                        ? "Paused while Custom keybox is active"
                        : (kbFull != null ? ("Auto fetch · " + kbFull) : "Auto fetch · evoker.qzz.io"));
            }

            // Custom Keybox card
            if (ckSwRef[0] != null) ckSwRef[0].setCheckedSilent(customKb);
            if (ckFileTitleRef[0] != null && ckFileSubRef[0] != null) {
                if (kbFull != null && !kbName.isEmpty()) {
                    ckFileTitleRef[0].setText(kbName.replaceAll("(?i)\\.xml$", ""));
                    ckFileSubRef[0].setText(kbFull + " · Tap to change");
                } else if (kbFull != null) {
                    ckFileTitleRef[0].setText("Select keybox file");
                    ckFileSubRef[0].setText("Loaded: " + kbFull + " · Import local or Evoker");
                } else {
                    ckFileTitleRef[0].setText("Select keybox file");
                    ckFileSubRef[0].setText("Local .xml, Evoker keys, or paste");
                }
            }
            if (ckDelBtnRef[0] != null) {
                ckDelBtnRef[0].setVisibility(kbFull != null ? View.VISIBLE : View.GONE);
            }

            // Target apps summary
            if (targetSubRef[0] != null) {
                Set<String> extra = RomStealth.parseSet(
                        AlwaysStrongData.getStr(cr, AlwaysStrongEngine.KEY_TARGET_APPS));
                if (autoTarget) {
                    targetSubRef[0].setText("All installed apps (autoTarget on)");
                } else if (extra.isEmpty()) {
                    targetSubRef[0].setText("GMS, Play Store, GSF");
                } else {
                    targetSubRef[0].setText("GMS, Play Store, GSF + " + extra.size() + " extra");
                }
            }

            // Advanced: Import fingerprint row
            if (impTitleRef[0] != null && impSubRef[0] != null) {
                if (customPif && pifFull != null) {
                    impTitleRef[0].setText(!pifName.isEmpty() ? pifName : "Custom fingerprint");
                    impSubRef[0].setText(pifFull);
                } else if (pifFull != null) {
                    impTitleRef[0].setText("Import fingerprint");
                    impSubRef[0].setText("Active: " + pifFull + " · Tap to import file");
                } else {
                    impTitleRef[0].setText("Import fingerprint");
                    impSubRef[0].setText("Load a pif.json or pif.prop file");
                }
            }
            if (impDelRef[0] != null) {
                impDelRef[0].setVisibility(pifFull != null ? View.VISIBLE : View.GONE);
            }
            if (betaExpanded[0] && !betaCodesCache.isEmpty()) {
                renderBetaRows.run();
            }

            // Advanced: Spoof variables, ROM, & autoTarget
            for (int i = 0; i < spoofSwitches.size(); i++) {
                AlwaysStrongMd3.Md3Switch sw = spoofSwitches.get(i);
                sw.setCheckedSilent(AlwaysStrongData.getBool(cr, spoofKeys[i]));
                sw.setEnabled(master);
                spoofRows.get(i).setAlpha(master ? 1.0f : 0.48f);
            }
            if (blockRomSwRef[0] != null) {
                blockRomSwRef[0].setCheckedSilent(AlwaysStrongData.getBool(cr, AlwaysStrongEngine.KEY_BLOCK_ROM_SPOOF));
                blockRomSwRef[0].setEnabled(master);
                blockRomRow.setAlpha(master ? 1.0f : 0.48f);
            }
            if (cleanTracesSwRef[0] != null) {
                cleanTracesSwRef[0].setCheckedSilent(AlwaysStrongData.getBool(cr, AlwaysStrongEngine.KEY_CLEAN_ROM_TRACES));
                cleanTracesSwRef[0].setEnabled(master);
                cleanTracesRow.setAlpha(master ? 1.0f : 0.48f);
            }
            if (hideRomIdSwRef[0] != null) {
                hideRomIdSwRef[0].setCheckedSilent(AlwaysStrongData.getBool(cr, AlwaysStrongEngine.KEY_HIDE_ROM_IDENTITY));
                hideRomIdSwRef[0].setEnabled(master);
                hideRomIdRow.setAlpha(master ? 1.0f : 0.48f);
            }
            if (autoTargetSwRef[0] != null) {
                autoTargetSwRef[0].setCheckedSilent(autoTarget);
                autoTargetSwRef[0].setEnabled(master);
                autoTargetRow.setAlpha(master ? 1.0f : 0.48f);
            }
            if (mmSwRef[0] != null && mmSubRef[0] != null) {
                boolean mmOn = AlwaysStrongData.getBool(cr, AlwaysStrongEngine.KEY_RKP_MFR_ENABLED);
                mmSwRef[0].setCheckedSilent(mmOn);
                mmSwRef[0].setEnabled(master);
                mmRow.setAlpha(master ? 1.0f : 0.48f);
                AlwaysStrongEngine.RkpInfo rkp = AlwaysStrongData.activeRkpInfo(cr);
                String eff = AlwaysStrongEngine.resolveEffectiveRkpManufacturer(cr);
                String manual = AlwaysStrongEngine.sanitizeManufacturer(
                        AlwaysStrongData.getStr(cr, AlwaysStrongEngine.KEY_RKP_MFR_MANUAL));
                if (!mmOn) {
                    mmSubRef[0].setText("Off · Real OEM (" + android.os.Build.MANUFACTURER + ") · Tap to configure");
                } else if (!eff.isEmpty()) {
                    String src = !manual.isEmpty() ? "forced"
                            : (rkp.verifiedBootState.isEmpty() ? "from RKP keybox" : ("RKP · VB " + rkp.verifiedBootState));
                    mmSubRef[0].setText("Reporting " + eff + " (" + src + ") · Tap to configure");
                } else {
                    mmSubRef[0].setText("No RKP brand in keybox · Tap to set manually");
                }
            }
        };
        refreshPanelRef[0] = refreshPanel;

        // Wire Sync & Apply action
        syncAllAction[0] = () -> {
            if (!busy.compareAndSet(false, true)) return;
            if (syncBtnRef[0] != null) {
                syncBtnRef[0].setText("Syncing...");
                syncBtnRef[0].setAlpha(0.65f);
            }
            liveFeedback.setVisibility(View.VISIBLE);
            liveFeedback.setTextColor(pal.sub);
            liveFeedback.setText("Step 1/3: Fetching Pixel 6a Canary PIF...");
            final boolean keepCustomKb = AlwaysStrongData.getBool(
                    ctx.getContentResolver(), AlwaysStrongData.KEY_CUSTOM_KEYBOX);
            new Thread(() -> {
                try {
                    String pifText = AlwaysStrongData.fetchCanaryPif("bluejay");
                    String kbXml = null;
                    AlwaysStrongEngine.KeyboxBundle kb = null;
                    if (!keepCustomKb) {
                        main.post(() -> liveFeedback.setText("Step 2/3: Fetching & verifying keybox.xml..."));
                        kbXml = AlwaysStrongData.fetchDefaultKeybox();
                        kb = AlwaysStrongEngine.parseKeyboxXml(kbXml);
                    }
                    final String finalKbXml = kbXml;
                    final String kbSum = kb != null ? kb.summary()
                            : AlwaysStrongData.detailedKeyboxLabel(ctx.getContentResolver());
                    main.post(() -> {
                        ContentResolver cr = ctx.getContentResolver();
                        Settings.Global.putString(cr, AlwaysStrongEngine.KEY_PIF_PROP, pifText);
                        Settings.Global.putString(cr, AlwaysStrongData.KEY_PIF_NAME, "bluejay.pif.prop");
                        AlwaysStrongData.setBool(cr, AlwaysStrongData.KEY_CUSTOM_PIF, false);
                        if (finalKbXml != null) {
                            Settings.Global.putString(cr, AlwaysStrongEngine.KEY_KEYBOX_XML, finalKbXml);
                            Settings.Global.putString(cr, AlwaysStrongData.KEY_KEYBOX_NAME, "evokerrkey.xml");
                        }
                        AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_ENABLED, true);
                        AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_PIF_ENABLED, true);
                        AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_SPOOF_PROPS, true);
                        AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_KEYBOX_ENABLED, true);
                        AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_BLOCK_ROM_SPOOF, true);
                        AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_CLEAN_ROM_TRACES, true);
                        AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_RKP_MFR_ENABLED, true);
                        AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_RKP_MFR_RECYCLE, true);
                        liveFeedback.setText("Step 3/3: Restarting GMS & Play Store...");
                        AlwaysStrongData.restartPlayIntegrityStack(ctx, false);
                        liveFeedback.setTextColor(pal.good);
                        liveFeedback.setText("Synced PIF + " + (kbSum != null ? kbSum : "custom keybox")
                                + " and restarted GMS.");
                        if (syncBtnRef[0] != null) {
                            syncBtnRef[0].setText("Run");
                            syncBtnRef[0].setAlpha(1.0f);
                        }
                        busy.set(false);
                        refresh(frag);
                        refreshPanel.run();
                        AlwaysStrongMd3.showFloatingToast(overlayHost, "Sync & Apply complete", pal);
                    });
                } catch (Throwable t) {
                    final String err = t.getMessage() != null ? t.getMessage() : t.getClass().getSimpleName();
                    main.post(() -> {
                        liveFeedback.setTextColor(pal.amber);
                        liveFeedback.setText("Sync failed: " + err + ". Check network or import manually.");
                        if (syncBtnRef[0] != null) {
                            syncBtnRef[0].setText("Run");
                            syncBtnRef[0].setAlpha(1.0f);
                        }
                        busy.set(false);
                    });
                }
            }, "AlwaysStrongSyncAll").start();
        };

        // Tab Switching
        final Runnable applyTab = () -> {
            boolean isCfg = activeTab[0] == 0;
            pgConfig.setVisibility(isCfg ? View.VISIBLE : View.GONE);
            pgAdv.setVisibility(isCfg ? View.GONE : View.VISIBLE);
            styleBottomNavTab(tabConfig, isCfg, pal, ctx);
            styleBottomNavTab(tabAdv, !isCfg, pal, ctx);
            scroll.scrollTo(0, 0);
            refreshPanel.run();
        };
        tabConfig.root.setOnClickListener(v -> { activeTab[0] = 0; applyTab.run(); });
        tabAdv.root.setOnClickListener(v -> { activeTab[0] = 1; applyTab.run(); });
        applyTab.run();

        overlayHost.addView(root, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        overlayHost.setFitsSystemWindows(true);
        dialog.setContentView(overlayHost);
        dialog.setOnDismissListener(d -> {
            refresh(frag);
            if (onClosed != null) onClosed.run();
        });

        Window w = dialog.getWindow();
        if (w != null) {
            w.setBackgroundDrawable(new ColorDrawable(pal.bg));
            w.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
            w.clearFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            AlwaysStrongMd3.styleSystemBars(w, pal);
        }
        dialog.show();
    }

    // ---- Background Single Fetchers ----

    private static void runFetchSinglePif(final Context ctx, final Handler main,
            final AlwaysStrongMd3.Palette pal, final AtomicBoolean busy,
            final FrameLayout overlayHost, final TextView feedbackTv,
            final String codename, final boolean markCustom, final Runnable onDone) {
        if (!busy.compareAndSet(false, true)) {
            AlwaysStrongMd3.showFloatingToast(overlayHost, "Another operation is running", pal);
            return;
        }
        String model = AlwaysStrongData.BETA_MODELS.getOrDefault(codename, codename);
        AlwaysStrongMd3.showFloatingToast(overlayHost, "Applying " + model + "...", pal);
        feedbackTv.setVisibility(View.VISIBLE);
        feedbackTv.setTextColor(pal.sub);
        feedbackTv.setText("Fetching " + codename + ".pif.prop...");
        new Thread(() -> {
            try {
                String pifText = AlwaysStrongData.fetchCanaryPif(codename);
                main.post(() -> {
                    ContentResolver cr = ctx.getContentResolver();
                    Settings.Global.putString(cr, AlwaysStrongEngine.KEY_PIF_PROP, pifText);
                    Settings.Global.putString(cr, AlwaysStrongData.KEY_PIF_NAME, codename + ".pif.prop");
                    AlwaysStrongData.setBool(cr, AlwaysStrongData.KEY_CUSTOM_PIF, markCustom);
                    AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_ENABLED, true);
                    AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_PIF_ENABLED, true);
                    AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_SPOOF_PROPS, true);
                    AlwaysStrongData.restartPlayIntegrityStack(ctx, false);
                    feedbackTv.setTextColor(pal.good);
                    feedbackTv.setText("Applied " + model + " (" + codename + ") and restarted GMS.");
                    busy.set(false);
                    onDone.run();
                    AlwaysStrongMd3.showFloatingToast(overlayHost, "Applied " + model, pal);
                });
            } catch (Throwable t) {
                main.post(() -> {
                    feedbackTv.setTextColor(pal.amber);
                    feedbackTv.setText("PIF fetch failed: " + t.getMessage());
                    busy.set(false);
                    AlwaysStrongMd3.showFloatingToast(overlayHost, "Failed: " + t.getMessage(), pal);
                });
            }
        }, "AlwaysStrongPifSingle").start();
    }

    private static void runFetchDefaultKeybox(final Context ctx, final Handler main,
            final AlwaysStrongMd3.Palette pal, final AtomicBoolean busy,
            final FrameLayout overlayHost, final TextView feedbackTv, final Runnable onDone) {
        if (!busy.compareAndSet(false, true)) return;
        feedbackTv.setVisibility(View.VISIBLE);
        feedbackTv.setTextColor(pal.sub);
        feedbackTv.setText("Fetching & validating keybox from evoker.qzz.io...");
        new Thread(() -> {
            try {
                String xml = AlwaysStrongData.fetchDefaultKeybox();
                AlwaysStrongEngine.KeyboxBundle kb = AlwaysStrongEngine.parseKeyboxXml(xml);
                main.post(() -> {
                    ContentResolver cr = ctx.getContentResolver();
                    Settings.Global.putString(cr, AlwaysStrongEngine.KEY_KEYBOX_XML, xml);
                    Settings.Global.putString(cr, AlwaysStrongData.KEY_KEYBOX_NAME, "evokerrkey.xml");
                    AlwaysStrongData.setBool(cr, AlwaysStrongData.KEY_CUSTOM_KEYBOX, false);
                    AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_ENABLED, true);
                    AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_KEYBOX_ENABLED, true);
                    AlwaysStrongData.restartPlayIntegrityStack(ctx, false);
                    feedbackTv.setTextColor(pal.good);
                    feedbackTv.setText("Loaded " + kb.summary() + " and restarted GMS.");
                    busy.set(false);
                    onDone.run();
                    AlwaysStrongMd3.showFloatingToast(overlayHost, "Keybox loaded", pal);
                });
            } catch (Throwable t) {
                main.post(() -> {
                    feedbackTv.setTextColor(pal.amber);
                    feedbackTv.setText("Keybox fetch failed: " + t.getMessage());
                    busy.set(false);
                    AlwaysStrongMd3.showFloatingToast(overlayHost, "Keybox failed: " + t.getMessage(), pal);
                });
            }
        }, "AlwaysStrongKbFetch").start();
    }

    // ============================================================
    // MD3 MODAL 1: Custom Keybox Source (Local / Evoker keys / Paste)
    // ============================================================

    private static void showCustomKeyboxSourceModal(final Context ctx, final Handler main,
            final AlwaysStrongMd3.Palette pal, final AtomicBoolean busy,
            final FrameLayout overlayHost, final TextView feedbackTv, final Runnable onUpdated) {
        LinearLayout body = new LinearLayout(ctx);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 4),
                AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 20));

        LinearLayout card = AlwaysStrongMd3.makeCard(ctx, pal);
        final Dialog[] dlgRef = new Dialog[1];

        card.addView(makeNavTileRow(ctx, pal, AlwaysStrongMd3.IC_FOLDER, AlwaysStrongMd3.TILE_SPRUCE,
                "Local", "Import a keybox.xml file from phone storage", null, null, null, null, () -> {
                    if (dlgRef[0] != null) dlgRef[0].dismiss();
                    showMd3FilePickerModal(ctx, pal, overlayHost, true, file -> {
                        try {
                            String xml = AlwaysStrongData.readFileText(file, 512 * 1024).trim();
                            AlwaysStrongEngine.KeyboxBundle kb = AlwaysStrongEngine.parseKeyboxXml(xml);
                            if (kb.isEmpty()) {
                                AlwaysStrongMd3.showFloatingToast(overlayHost, "Not a valid keybox.xml", pal);
                                return;
                            }
                            ContentResolver cr = ctx.getContentResolver();
                            Settings.Global.putString(cr, AlwaysStrongEngine.KEY_KEYBOX_XML, xml);
                            Settings.Global.putString(cr, AlwaysStrongData.KEY_KEYBOX_NAME, file.getName());
                            AlwaysStrongData.setBool(cr, AlwaysStrongData.KEY_CUSTOM_KEYBOX, true);
                            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_ENABLED, true);
                            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_KEYBOX_ENABLED, true);
                            AlwaysStrongData.restartPlayIntegrityStack(ctx, false);
                            feedbackTv.setVisibility(View.VISIBLE);
                            feedbackTv.setTextColor(pal.good);
                            feedbackTv.setText("Imported " + file.getName() + " (" + kb.summary() + ").");
                            onUpdated.run();
                            AlwaysStrongMd3.showFloatingToast(overlayHost, "Imported " + file.getName(), pal);
                        } catch (Throwable t) {
                            AlwaysStrongMd3.showFloatingToast(overlayHost, "Import failed: " + t.getMessage(), pal);
                        }
                    });
                }));
        card.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 66, 0));

        card.addView(makeNavTileRow(ctx, pal, AlwaysStrongMd3.IC_KEY, AlwaysStrongMd3.TILE_GOLD,
                "Evoker keys", "Browse & verify keys from evoker.qzz.io", null, null, null, null, () -> {
                    if (dlgRef[0] != null) dlgRef[0].dismiss();
                    showMd3EvokerKeysModal(ctx, main, pal, busy, overlayHost, feedbackTv, onUpdated);
                }));
        card.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 66, 0));

        card.addView(makeNavTileRow(ctx, pal, AlwaysStrongMd3.IC_EDIT, AlwaysStrongMd3.TILE_COCOA,
                "Paste / edit XML", "Paste or inspect raw <AndroidAttestation> XML", null, null, null, null, () -> {
                    if (dlgRef[0] != null) dlgRef[0].dismiss();
                    showMd3TextEditorModal(ctx, pal, overlayHost, "Manual Keybox XML",
                            "Paste full <AndroidAttestation>...</AndroidAttestation> XML.",
                            AlwaysStrongEngine.KEY_KEYBOX_XML, true, onUpdated);
                }));

        body.addView(card);
        dlgRef[0] = AlwaysStrongMd3.createMd3Dialog(ctx, pal, "Custom keybox", null, null, body, false);
        dlgRef[0].show();
    }

    // ============================================================
    // MD3 MODAL 2: Evoker Keys Picker (evoker.qzz.io/keys.json)
    // ============================================================

    private static void showMd3EvokerKeysModal(final Context ctx, final Handler main,
            final AlwaysStrongMd3.Palette pal, final AtomicBoolean busy,
            final FrameLayout overlayHost, final TextView feedbackTv, final Runnable onUpdated) {
        LinearLayout body = new LinearLayout(ctx);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(AlwaysStrongMd3.dp(ctx, 18), 0,
                AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 18));

        TextView desc = new TextView(ctx);
        desc.setText("Keys from evoker.qzz.io. Picking one verifies its size & SHA-256 before installing.");
        desc.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        desc.setTextColor(pal.sub);
        desc.setPadding(AlwaysStrongMd3.dp(ctx, 4), 0, AlwaysStrongMd3.dp(ctx, 4), AlwaysStrongMd3.dp(ctx, 8));
        body.addView(desc);

        // Show every key switch row
        final boolean[] showAll = new boolean[]{false};
        final String[] sortMode = new String[]{"exp"};
        final List<AlwaysStrongData.EvokerKeyEntry> entries = new ArrayList<>();
        final String[] lastConfirmSha = new String[]{""};
        final Runnable[] renderRef = new Runnable[1];

        LinearLayout allRow = new LinearLayout(ctx);
        allRow.setOrientation(LinearLayout.HORIZONTAL);
        allRow.setGravity(Gravity.CENTER_VERTICAL);
        allRow.setPadding(AlwaysStrongMd3.dp(ctx, 4), AlwaysStrongMd3.dp(ctx, 8),
                AlwaysStrongMd3.dp(ctx, 4), AlwaysStrongMd3.dp(ctx, 8));
        LinearLayout allCol = new LinearLayout(ctx);
        allCol.setOrientation(LinearLayout.VERTICAL);
        TextView at = new TextView(ctx);
        at.setText("Show every key");
        at.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.5f);
        at.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        at.setTextColor(pal.ink);
        allCol.addView(at);
        TextView as = new TextView(ctx);
        as.setText("Revoked, expired and banned ones too");
        as.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        as.setTextColor(pal.sub);
        allCol.addView(as);
        allRow.addView(allCol, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        AlwaysStrongMd3.Md3Switch allSw = new AlwaysStrongMd3.Md3Switch(ctx, pal);
        allSw.setOnCheckedListener((sw, on) -> {
            showAll[0] = on;
            if (renderRef[0] != null) renderRef[0].run();
        });
        allRow.addView(allSw);
        body.addView(allRow);

        // Sort pills row (Expiry | Name)
        LinearLayout sortRow = new LinearLayout(ctx);
        sortRow.setOrientation(LinearLayout.HORIZONTAL);
        sortRow.setGravity(Gravity.CENTER_VERTICAL);
        sortRow.setPadding(AlwaysStrongMd3.dp(ctx, 4), AlwaysStrongMd3.dp(ctx, 4),
                AlwaysStrongMd3.dp(ctx, 4), AlwaysStrongMd3.dp(ctx, 12));
        TextView sortLbl = new TextView(ctx);
        sortLbl.setText("Sort by");
        sortLbl.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        sortLbl.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        sortLbl.setTextColor(pal.ink);
        sortRow.addView(sortLbl, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        final TextView[] sortBtns = new TextView[2];
        final Runnable updateSortPills = () -> {
            boolean exp = "exp".equals(sortMode[0]);
            sortBtns[0].setTextColor(exp ? pal.onAccent : pal.accentOnSoft);
            sortBtns[0].setBackground(AlwaysStrongMd3.pressableBackground(
                    exp ? pal.accentSolid : pal.accentSoft, pal.press, pal.ink, AlwaysStrongMd3.dp(ctx, 2),
                    AlwaysStrongMd3.dpf(ctx, 999)));
            sortBtns[1].setTextColor(!exp ? pal.onAccent : pal.accentOnSoft);
            sortBtns[1].setBackground(AlwaysStrongMd3.pressableBackground(
                    !exp ? pal.accentSolid : pal.accentSoft, pal.press, pal.ink, AlwaysStrongMd3.dp(ctx, 2),
                    AlwaysStrongMd3.dpf(ctx, 999)));
        };
        sortBtns[0] = AlwaysStrongMd3.makePillButton(ctx, "Expiry", true, false, pal, v -> {
            sortMode[0] = "exp";
            updateSortPills.run();
            if (renderRef[0] != null) renderRef[0].run();
        });
        sortBtns[1] = AlwaysStrongMd3.makePillButton(ctx, "Name", false, false, pal, v -> {
            sortMode[0] = "name";
            updateSortPills.run();
            if (renderRef[0] != null) renderRef[0].run();
        });
        LinearLayout.LayoutParams p1 = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        p1.rightMargin = AlwaysStrongMd3.dp(ctx, 8);
        sortRow.addView(sortBtns[0], p1);
        sortRow.addView(sortBtns[1]);
        body.addView(sortRow);

        ScrollView listScroll = new ScrollView(ctx);
        final LinearLayout listHost = new LinearLayout(ctx);
        listHost.setOrientation(LinearLayout.VERTICAL);
        listScroll.addView(listHost);
        body.addView(listScroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        final Dialog dialog = AlwaysStrongMd3.createMd3Dialog(ctx, pal, "Evoker keys", null, null, body, true);

        final TextView loadTv = new TextView(ctx);
        loadTv.setText("Loading keys from evoker.qzz.io...");
        loadTv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
        loadTv.setTextColor(pal.sub);
        loadTv.setGravity(Gravity.CENTER);
        loadTv.setPadding(0, AlwaysStrongMd3.dp(ctx, 32), 0, AlwaysStrongMd3.dp(ctx, 32));
        listHost.addView(loadTv);

        renderRef[0] = () -> {
            listHost.removeAllViews();
            String currentSha = AlwaysStrongData.currentKeyboxSha256(ctx.getContentResolver());
            List<AlwaysStrongData.EvokerKeyEntry> filtered = new ArrayList<>();
            for (AlwaysStrongData.EvokerKeyEntry e : entries) {
                if (showAll[0] || e.isUsable()) filtered.add(e);
            }
            Collections.sort(filtered, (a, b) -> {
                int ua = a.isUsable() ? 0 : 1;
                int ub = b.isUsable() ? 0 : 1;
                if (ua != ub) return Integer.compare(ua, ub);
                if ("exp".equals(sortMode[0])) {
                    int cmp = b.expiresAt.compareTo(a.expiresAt);
                    if (cmp != 0) return cmp;
                }
                return a.filename.compareToIgnoreCase(b.filename);
            });
            if (filtered.isEmpty()) {
                TextView emp = new TextView(ctx);
                emp.setText("No usable keys right now. Toggle 'Show every key' to inspect archived entries.");
                emp.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
                emp.setTextColor(pal.sub);
                emp.setGravity(Gravity.CENTER);
                emp.setPadding(AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 28),
                        AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 28));
                listHost.addView(emp);
                return;
            }
            LinearLayout card = AlwaysStrongMd3.makeCard(ctx, pal);
            for (int i = 0; i < filtered.size(); i++) {
                final AlwaysStrongData.EvokerKeyEntry e = filtered.get(i);
                boolean isSel = !currentSha.isEmpty() && currentSha.equalsIgnoreCase(e.sha256Xml);
                LinearLayout row = new LinearLayout(ctx);
                row.setOrientation(LinearLayout.HORIZONTAL);
                row.setGravity(Gravity.CENTER_VERTICAL);
                row.setMinimumHeight(AlwaysStrongMd3.dp(ctx, 60));
                row.setPadding(AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 10),
                        AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 10));
                row.setFocusable(true);
                row.setClickable(true);
                row.setBackground(AlwaysStrongMd3.pressableBackground(
                        Color.TRANSPARENT, pal.press, pal.accent, AlwaysStrongMd3.dp(ctx, 2), 0));

                FrameLayout av = AlwaysStrongMd3.makeSoftIconTile(ctx, AlwaysStrongMd3.IC_KEY,
                        e.isUsable() ? pal.goodSoft : pal.field,
                        e.isUsable() ? pal.good : pal.sub, 36);
                ((LinearLayout.LayoutParams) av.getLayoutParams()).rightMargin = AlwaysStrongMd3.dp(ctx, 12);
                row.addView(av);

                LinearLayout col = new LinearLayout(ctx);
                col.setOrientation(LinearLayout.VERTICAL);
                String mfr = e.manufacturer.isEmpty() ? "no RKP brand" : e.manufacturer;
                TextView nt = new TextView(ctx);
                nt.setText(e.displayName() + " · " + mfr);
                nt.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
                nt.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
                nt.setTextColor(pal.ink);
                nt.setSingleLine(true);
                nt.setEllipsize(TextUtils.TruncateAt.END);
                col.addView(nt);

                String exp = e.expiresAt.length() >= 10 ? e.expiresAt.substring(0, 10) : e.expiresAt;
                String stLabel = e.status.isEmpty() ? "unknown" : e.status;
                if (e.crlRevoked) stLabel += " (revoked)";
                TextView st = new TextView(ctx);
                st.setText(stLabel + (exp.isEmpty() ? "" : (" · exp " + exp)));
                st.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
                st.setTextColor(e.isUsable() ? pal.good : pal.amber);
                col.addView(st);
                row.addView(col, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

                AlwaysStrongMd3.Md3CheckCircle cb = new AlwaysStrongMd3.Md3CheckCircle(ctx, pal);
                cb.setChecked(isSel);
                row.addView(cb);

                row.setOnClickListener(v -> {
                    if (!e.isUsable() && !e.sha256Xml.equals(lastConfirmSha[0])) {
                        lastConfirmSha[0] = e.sha256Xml;
                        AlwaysStrongMd3.showFloatingToast(overlayHost,
                                "Revoked or expired, tap again to install anyway", pal);
                        return;
                    }
                    if (!busy.compareAndSet(false, true)) return;
                    AlwaysStrongMd3.showFloatingToast(overlayHost,
                            "Downloading & verifying " + e.displayName() + "...", pal);
                    new Thread(() -> {
                        try {
                            String xml = AlwaysStrongData.downloadAndVerifyEvokerKey(e);
                            AlwaysStrongEngine.KeyboxBundle kb = AlwaysStrongEngine.parseKeyboxXml(xml);
                            main.post(() -> {
                                ContentResolver cr = ctx.getContentResolver();
                                Settings.Global.putString(cr, AlwaysStrongEngine.KEY_KEYBOX_XML, xml);
                                Settings.Global.putString(cr, AlwaysStrongData.KEY_KEYBOX_NAME, e.filename);
                                AlwaysStrongData.setBool(cr, AlwaysStrongData.KEY_CUSTOM_KEYBOX, true);
                                AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_ENABLED, true);
                                AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_KEYBOX_ENABLED, true);
                                AlwaysStrongData.restartPlayIntegrityStack(ctx, false);
                                feedbackTv.setVisibility(View.VISIBLE);
                                feedbackTv.setTextColor(pal.good);
                                feedbackTv.setText("Installed " + e.displayName() + " (" + kb.summary() + ").");
                                busy.set(false);
                                onUpdated.run();
                                dialog.dismiss();
                                AlwaysStrongMd3.showFloatingToast(overlayHost,
                                        "Installed " + e.displayName(), pal);
                            });
                        } catch (Throwable t) {
                            main.post(() -> {
                                busy.set(false);
                                AlwaysStrongMd3.showFloatingToast(overlayHost,
                                        "Failed: " + t.getMessage(), pal);
                            });
                        }
                    }, "AlwaysStrongEkInstall").start();
                });

                card.addView(row);
                if (i < filtered.size() - 1) {
                    card.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 62, 0));
                }
            }
            listHost.addView(card);
        };

        dialog.show();
        new Thread(() -> {
            try {
                List<AlwaysStrongData.EvokerKeyEntry> fetched = AlwaysStrongData.fetchEvokerKeysIndex();
                main.post(() -> {
                    entries.clear();
                    entries.addAll(fetched);
                    renderRef[0].run();
                });
            } catch (Throwable t) {
                main.post(() -> {
                    listHost.removeAllViews();
                    TextView err = new TextView(ctx);
                    err.setText("Could not reach evoker.qzz.io (" + t.getMessage() + "). Check network or import locally.");
                    err.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
                    err.setTextColor(pal.amber);
                    err.setGravity(Gravity.CENTER);
                    err.setPadding(AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 28),
                            AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 28));
                    listHost.addView(err);
                });
            }
        }, "AlwaysStrongEkIndex").start();
    }

    // ============================================================
    // MD3 MODAL 3: Import Fingerprint Source (Local / Paste)
    // ============================================================

    private static void showImportPifSourceModal(final Context ctx, final Handler main,
            final AlwaysStrongMd3.Palette pal, final AtomicBoolean busy,
            final FrameLayout overlayHost, final TextView feedbackTv, final Runnable onUpdated) {
        LinearLayout body = new LinearLayout(ctx);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 4),
                AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 20));

        LinearLayout card = AlwaysStrongMd3.makeCard(ctx, pal);
        final Dialog[] dlgRef = new Dialog[1];

        card.addView(makeNavTileRow(ctx, pal, AlwaysStrongMd3.IC_FOLDER, AlwaysStrongMd3.TILE_SPRUCE,
                "Local file", "Pick pif.json or pif.prop from phone storage", null, null, null, null, () -> {
                    if (dlgRef[0] != null) dlgRef[0].dismiss();
                    showMd3FilePickerModal(ctx, pal, overlayHost, false, file -> {
                        try {
                            String raw = AlwaysStrongData.readFileText(file, 256 * 1024);
                            String normalized = AlwaysStrongData.normalizePifInput(raw);
                            ContentResolver cr = ctx.getContentResolver();
                            Settings.Global.putString(cr, AlwaysStrongEngine.KEY_PIF_PROP, normalized);
                            Settings.Global.putString(cr, AlwaysStrongData.KEY_PIF_NAME, file.getName());
                            AlwaysStrongData.setBool(cr, AlwaysStrongData.KEY_CUSTOM_PIF, true);
                            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_ENABLED, true);
                            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_PIF_ENABLED, true);
                            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_SPOOF_PROPS, true);
                            AlwaysStrongData.restartPlayIntegrityStack(ctx, false);
                            feedbackTv.setVisibility(View.VISIBLE);
                            feedbackTv.setTextColor(pal.good);
                            feedbackTv.setText("Imported " + file.getName() + " (" + AlwaysStrongData.detailedPifLabel(cr) + ").");
                            onUpdated.run();
                            AlwaysStrongMd3.showFloatingToast(overlayHost, "Imported " + file.getName(), pal);
                        } catch (Throwable t) {
                            AlwaysStrongMd3.showFloatingToast(overlayHost, "Invalid PIF: " + t.getMessage(), pal);
                        }
                    });
                }));
        card.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 66, 0));

        card.addView(makeNavTileRow(ctx, pal, AlwaysStrongMd3.IC_EDIT, AlwaysStrongMd3.TILE_CRIMSON,
                "Paste / edit manually", "Supports pif.json and KEY=VALUE lines", null, null, null, null, () -> {
                    if (dlgRef[0] != null) dlgRef[0].dismiss();
                    showMd3TextEditorModal(ctx, pal, overlayHost, "Manual Fingerprint (PIF)",
                            "Paste pif.json or KEY=VALUE lines (FINGERPRINT=...).",
                            AlwaysStrongEngine.KEY_PIF_PROP, false, onUpdated);
                }));

        body.addView(card);
        dlgRef[0] = AlwaysStrongMd3.createMd3Dialog(ctx, pal, "Import fingerprint", null, null, body, false);
        dlgRef[0].show();
    }

    // ============================================================
    // MD3 MODAL 4: Native File Picker (Exact AlwaysStrong fmModal)
    // ============================================================

    interface FileCallback {
        void onSelected(File file);
    }

    private static void showMd3FilePickerModal(final Context ctx, final AlwaysStrongMd3.Palette pal,
            final FrameLayout overlayHost, final boolean isKeyboxMode, final FileCallback onSelected) {
        final File[] curDir = new File[]{new File("/storage/emulated/0/Download")};
        if (!curDir[0].isDirectory() || !curDir[0].canRead()) {
            curDir[0] = new File("/storage/emulated/0");
        }
        final boolean[] filterExt = new boolean[]{true};
        final int[] sortKey = new int[]{0}; // 0=name, 1=date, 2=size
        final boolean[] sortAsc = new boolean[]{true};

        LinearLayout body = new LinearLayout(ctx);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(AlwaysStrongMd3.dp(ctx, 18), 0,
                AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 18));

        // Breadcrumb bar
        HorizontalScrollView crumbScroll = new HorizontalScrollView(ctx);
        crumbScroll.setHorizontalScrollBarEnabled(false);
        final LinearLayout crumbRow = new LinearLayout(ctx);
        crumbRow.setOrientation(LinearLayout.HORIZONTAL);
        crumbRow.setPadding(AlwaysStrongMd3.dp(ctx, 2), AlwaysStrongMd3.dp(ctx, 2),
                AlwaysStrongMd3.dp(ctx, 2), AlwaysStrongMd3.dp(ctx, 8));
        crumbScroll.addView(crumbRow);
        body.addView(crumbScroll);

        // Quick shortcut pills (Internal storage, Download, Documents)
        HorizontalScrollView shortScroll = new HorizontalScrollView(ctx);
        shortScroll.setHorizontalScrollBarEnabled(false);
        final LinearLayout shortRow = new LinearLayout(ctx);
        shortRow.setOrientation(LinearLayout.HORIZONTAL);
        shortRow.setPadding(AlwaysStrongMd3.dp(ctx, 2), 0,
                AlwaysStrongMd3.dp(ctx, 2), AlwaysStrongMd3.dp(ctx, 10));
        shortScroll.addView(shortRow);
        body.addView(shortScroll);

        ScrollView listScroll = new ScrollView(ctx);
        final LinearLayout listHost = new LinearLayout(ctx);
        listHost.setOrientation(LinearLayout.VERTICAL);
        listScroll.addView(listHost);
        body.addView(listScroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        final Runnable[] renderDirRef = new Runnable[1];
        final Dialog[] dlgRef = new Dialog[1];

        View upBtn = AlwaysStrongMd3.makeIconButton(ctx, AlwaysStrongMd3.IC_UP, pal.ink, "Up folder", pal, v -> {
            File p = curDir[0].getParentFile();
            if (p != null && p.canRead()) {
                curDir[0] = p;
                renderDirRef[0].run();
            }
        });

        final FrameLayout filterBtn = AlwaysStrongMd3.makeIconButton(ctx, AlwaysStrongMd3.IC_FILTER,
                pal.accent, "Toggle extension filter", pal, null);
        final FrameLayout sortBtn = AlwaysStrongMd3.makeIconButton(ctx, AlwaysStrongMd3.IC_SORT,
                pal.ink, "Cycle sort mode", pal, v -> {
                    sortKey[0] = (sortKey[0] + 1) % 3;
                    sortAsc[0] = (sortKey[0] == 0);
                    String[] names = new String[]{"Sorted by Name", "Sorted by Date", "Sorted by Size"};
                    AlwaysStrongMd3.showFloatingToast(overlayHost, names[sortKey[0]], pal);
                    renderDirRef[0].run();
                });
        filterBtn.setOnClickListener(v -> {
            filterExt[0] = !filterExt[0];
            if (filterBtn.getChildCount() > 0 && filterBtn.getChildAt(0) instanceof ImageView) {
                ((ImageView) filterBtn.getChildAt(0)).setImageDrawable(
                        new AlwaysStrongMd3.GlyphDrawable(AlwaysStrongMd3.IC_FILTER,
                                filterExt[0] ? pal.accent : pal.sub, 1.85f));
            }
            AlwaysStrongMd3.showFloatingToast(overlayHost,
                    filterExt[0]
                            ? (isKeyboxMode ? "Filter: .xml only" : "Filter: .json / .prop / .txt")
                            : "Showing all files", pal);
            renderDirRef[0].run();
        });

        final SimpleDateFormat dateFmt = new SimpleDateFormat("yyyy-MM-dd", Locale.US);

        renderDirRef[0] = () -> {
            // Breadcrumbs
            crumbRow.removeAllViews();
            String abs = curDir[0].getAbsolutePath();
            String[] segs = abs.split("/");
            StringBuilder acc = new StringBuilder();
            for (int i = 0; i < segs.length; i++) {
                if (segs[i].isEmpty()) continue;
                acc.append('/').append(segs[i]);
                final File target = new File(acc.toString());
                if (crumbRow.getChildCount() > 0) {
                    TextView sep = new TextView(ctx);
                    sep.setText(" › ");
                    sep.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
                    sep.setTextColor(pal.faint);
                    crumbRow.addView(sep);
                }
                TextView segTv = new TextView(ctx);
                segTv.setText(segs[i]);
                segTv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
                segTv.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
                segTv.setTextColor(pal.sub);
                segTv.setOnClickListener(v -> {
                    if (target.canRead()) {
                        curDir[0] = target;
                        renderDirRef[0].run();
                    }
                });
                crumbRow.addView(segTv);
            }

            // Quick shortcuts
            shortRow.removeAllViews();
            String[][] shorts = new String[][]{
                    {"Internal storage", "/storage/emulated/0"},
                    {"Download", "/storage/emulated/0/Download"},
                    {"Documents", "/storage/emulated/0/Documents"}
            };
            for (final String[] sh : shorts) {
                File sf = new File(sh[1]);
                if (!sf.isDirectory() || sh[1].equals(abs)) continue;
                TextView chip = new TextView(ctx);
                chip.setText(sh[0]);
                chip.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
                chip.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
                chip.setTextColor(pal.ink);
                chip.setPadding(AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 6),
                        AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 6));
                chip.setBackground(AlwaysStrongMd3.roundedRect(pal.field, pal.line,
                        Math.max(1, AlwaysStrongMd3.dp(ctx, 0.8f)), AlwaysStrongMd3.dpf(ctx, 18)));
                chip.setOnClickListener(v -> {
                    curDir[0] = sf;
                    renderDirRef[0].run();
                });
                LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
                clp.rightMargin = AlwaysStrongMd3.dp(ctx, 8);
                shortRow.addView(chip, clp);
            }

            // Directory contents
            listHost.removeAllViews();
            File[] rawFiles = curDir[0].listFiles();
            if (rawFiles == null) {
                TextView err = new TextView(ctx);
                err.setText("Cannot read folder " + abs + ". Switch to Download or use Paste manually.");
                err.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
                err.setTextColor(pal.amber);
                err.setGravity(Gravity.CENTER);
                err.setPadding(AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 28),
                        AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 28));
                listHost.addView(err);
                return;
            }

            List<File> dirs = new ArrayList<>();
            List<File> files = new ArrayList<>();
            for (File f : rawFiles) {
                if (f.getName().startsWith(".")) continue;
                if (f.isDirectory()) {
                    dirs.add(f);
                } else if (f.isFile()) {
                    if (!filterExt[0] || matchesExt(f.getName(), isKeyboxMode)) {
                        files.add(f);
                    }
                }
            }
            Comparator<File> cmp = (a, b) -> {
                int r;
                if (sortKey[0] == 1) r = Long.compare(a.lastModified(), b.lastModified());
                else if (sortKey[0] == 2) r = Long.compare(a.length(), b.length());
                else r = a.getName().compareToIgnoreCase(b.getName());
                if (r == 0) r = a.getName().compareToIgnoreCase(b.getName());
                return sortAsc[0] ? r : -r;
            };
            Collections.sort(dirs, cmp);
            Collections.sort(files, cmp);

            List<File> combined = new ArrayList<>(dirs.size() + files.size());
            combined.addAll(dirs);
            combined.addAll(files);

            if (combined.isEmpty()) {
                TextView emp = new TextView(ctx);
                emp.setText(filterExt[0]
                        ? ("No matching " + (isKeyboxMode ? ".xml" : ".json/.prop")
                        + " files here. Tap the filter icon above to show all files.")
                        : "Empty folder");
                emp.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
                emp.setTextColor(pal.sub);
                emp.setGravity(Gravity.CENTER);
                emp.setPadding(AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 28),
                        AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 28));
                listHost.addView(emp);
                return;
            }

            LinearLayout card = AlwaysStrongMd3.makeCard(ctx, pal);
            for (int i = 0; i < combined.size(); i++) {
                final File item = combined.get(i);
                LinearLayout row = new LinearLayout(ctx);
                row.setOrientation(LinearLayout.HORIZONTAL);
                row.setGravity(Gravity.CENTER_VERTICAL);
                row.setMinimumHeight(AlwaysStrongMd3.dp(ctx, 56));
                row.setPadding(AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 10),
                        AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 10));
                row.setFocusable(true);
                row.setClickable(true);
                row.setBackground(AlwaysStrongMd3.pressableBackground(
                        Color.TRANSPARENT, pal.press, pal.accent, AlwaysStrongMd3.dp(ctx, 2), 0));

                FrameLayout av = AlwaysStrongMd3.makeSoftIconTile(ctx,
                        item.isDirectory() ? AlwaysStrongMd3.IC_FOLDER : AlwaysStrongMd3.IC_FILE,
                        pal.field, item.isDirectory() ? pal.accent : pal.sub, 36);
                ((LinearLayout.LayoutParams) av.getLayoutParams()).rightMargin = AlwaysStrongMd3.dp(ctx, 12);
                row.addView(av);

                LinearLayout col = new LinearLayout(ctx);
                col.setOrientation(LinearLayout.VERTICAL);
                TextView nm = new TextView(ctx);
                nm.setText(item.getName());
                nm.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.5f);
                nm.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
                nm.setTextColor(pal.ink);
                nm.setSingleLine(true);
                nm.setEllipsize(TextUtils.TruncateAt.END);
                col.addView(nm);

                String meta = item.isDirectory()
                        ? dateFmt.format(new Date(item.lastModified()))
                        : (formatSize(item.length()) + " · " + dateFmt.format(new Date(item.lastModified())));
                TextView sub = new TextView(ctx);
                sub.setText(meta);
                sub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);
                sub.setTextColor(pal.sub);
                col.addView(sub);
                row.addView(col, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

                row.setOnClickListener(v -> {
                    if (item.isDirectory()) {
                        curDir[0] = item;
                        renderDirRef[0].run();
                    } else {
                        if (dlgRef[0] != null) dlgRef[0].dismiss();
                        onSelected.onSelected(item);
                    }
                });
                card.addView(row);
                if (i < combined.size() - 1) {
                    card.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 62, 0));
                }
            }
            listHost.addView(card);
        };

        dlgRef[0] = AlwaysStrongMd3.createMd3Dialog(ctx, pal,
                isKeyboxMode ? "Select keybox" : "Select fingerprint",
                upBtn, new View[]{sortBtn, filterBtn}, body, true);
        renderDirRef[0].run();
        dlgRef[0].show();
    }

    private static boolean matchesExt(String name, boolean keyboxMode) {
        String low = name.toLowerCase(Locale.US);
        if (keyboxMode) return low.endsWith(".xml");
        return low.endsWith(".json") || low.endsWith(".prop") || low.endsWith(".txt");
    }

    private static String formatSize(long n) {
        if (n < 1024) return n + " B";
        if (n < 1048576) return Math.round(n / 1024.0) + " KB";
        return String.format(Locale.US, "%.1f MB", n / 1048576.0);
    }

    // ============================================================
    // MD3 MODAL 5: Manual PIF / Keybox Text Editor
    // ============================================================

    private static void showMd3TextEditorModal(final Context ctx, final AlwaysStrongMd3.Palette pal,
            final FrameLayout overlayHost, final String title, final String hint,
            final String globalKey, final boolean isKeybox, final Runnable onUpdated) {
        LinearLayout body = new LinearLayout(ctx);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 4),
                AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 18));

        TextView desc = new TextView(ctx);
        desc.setText(hint);
        desc.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        desc.setTextColor(pal.sub);
        desc.setPadding(AlwaysStrongMd3.dp(ctx, 2), 0, AlwaysStrongMd3.dp(ctx, 2), AlwaysStrongMd3.dp(ctx, 10));
        body.addView(desc);

        final EditText input = new EditText(ctx);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        input.setTypeface(Typeface.MONOSPACE);
        input.setMinLines(8);
        input.setMaxLines(14);
        input.setGravity(Gravity.TOP | Gravity.START);
        input.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);
        input.setTextColor(pal.ink);
        input.setHintTextColor(pal.faint);
        input.setHint(isKeybox ? "<AndroidAttestation>..." : "FINGERPRINT=google/...");
        input.setText(AlwaysStrongData.getStr(ctx.getContentResolver(), globalKey));
        input.setPadding(AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 12),
                AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 12));
        input.setBackground(AlwaysStrongMd3.roundedRect(pal.field, pal.line,
                Math.max(1, AlwaysStrongMd3.dp(ctx, 0.8f)), AlwaysStrongMd3.dpf(ctx, 16)));
        body.addView(input, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        final Dialog[] dlgRef = new Dialog[1];
        LinearLayout btnRow = new LinearLayout(ctx);
        btnRow.setOrientation(LinearLayout.HORIZONTAL);
        btnRow.setGravity(Gravity.END);
        btnRow.setPadding(0, AlwaysStrongMd3.dp(ctx, 16), 0, 0);

        TextView clearBtn = AlwaysStrongMd3.makePillButton(ctx, "Clear", false, false, pal, v -> {
            Settings.Global.putString(ctx.getContentResolver(), globalKey, "");
            if (isKeybox) Settings.Global.putString(ctx.getContentResolver(), AlwaysStrongData.KEY_KEYBOX_NAME, "");
            else Settings.Global.putString(ctx.getContentResolver(), AlwaysStrongData.KEY_PIF_NAME, "");
            onUpdated.run();
            if (dlgRef[0] != null) dlgRef[0].dismiss();
            AlwaysStrongMd3.showFloatingToast(overlayHost, isKeybox ? "Keybox cleared" : "PIF cleared", pal);
        });
        TextView cancelBtn = AlwaysStrongMd3.makePillButton(ctx, "Cancel", false, false, pal, v -> {
            if (dlgRef[0] != null) dlgRef[0].dismiss();
        });
        TextView saveBtn = AlwaysStrongMd3.makePillButton(ctx, "Save", true, false, pal, v -> {
            String raw = input.getText() != null ? input.getText().toString().trim() : "";
            ContentResolver cr = ctx.getContentResolver();
            if (raw.isEmpty()) {
                Settings.Global.putString(cr, globalKey, "");
                onUpdated.run();
                if (dlgRef[0] != null) dlgRef[0].dismiss();
                AlwaysStrongMd3.showFloatingToast(overlayHost, "Cleared", pal);
                return;
            }
            if (isKeybox) {
                AlwaysStrongEngine.KeyboxBundle kb = AlwaysStrongEngine.parseKeyboxXml(raw);
                if (kb.isEmpty()) {
                    AlwaysStrongMd3.showFloatingToast(overlayHost, "Invalid keybox.xml", pal);
                    return;
                }
                Settings.Global.putString(cr, globalKey, raw);
                Settings.Global.putString(cr, AlwaysStrongData.KEY_KEYBOX_NAME, "custom_keybox.xml");
                AlwaysStrongData.setBool(cr, AlwaysStrongData.KEY_CUSTOM_KEYBOX, true);
                AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_ENABLED, true);
                AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_KEYBOX_ENABLED, true);
            } else {
                try {
                    String norm = AlwaysStrongData.normalizePifInput(raw);
                    Settings.Global.putString(cr, globalKey, norm);
                    Settings.Global.putString(cr, AlwaysStrongData.KEY_PIF_NAME, "custom.pif.prop");
                    AlwaysStrongData.setBool(cr, AlwaysStrongData.KEY_CUSTOM_PIF, true);
                    AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_ENABLED, true);
                    AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_PIF_ENABLED, true);
                    AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_SPOOF_PROPS, true);
                } catch (Throwable t) {
                    AlwaysStrongMd3.showFloatingToast(overlayHost, "Invalid PIF: " + t.getMessage(), pal);
                    return;
                }
            }
            AlwaysStrongData.restartPlayIntegrityStack(ctx, false);
            onUpdated.run();
            if (dlgRef[0] != null) dlgRef[0].dismiss();
            AlwaysStrongMd3.showFloatingToast(overlayHost,
                    isKeybox ? "Keybox verified & saved" : "PIF saved & applied", pal);
        });

        LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        sp.rightMargin = AlwaysStrongMd3.dp(ctx, 8);
        btnRow.addView(clearBtn, sp);
        LinearLayout.LayoutParams sp2 = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        sp2.rightMargin = AlwaysStrongMd3.dp(ctx, 8);
        btnRow.addView(cancelBtn, sp2);
        btnRow.addView(saveBtn);
        body.addView(btnRow);

        dlgRef[0] = AlwaysStrongMd3.createMd3Dialog(ctx, pal, title, null, null, body, false);
        dlgRef[0].show();
    }

    // ============================================================
    // MD3 MODAL 6: Target Apps Picker (Exact AlwaysStrong appsModal + 3-dot menu + Add package)
    // ============================================================

    private static final class AppRowData {
        final String label;
        final String pkg;
        final Drawable icon;
        final boolean core;

        AppRowData(String label, String pkg, Drawable icon, boolean core) {
            this.label = label;
            this.pkg = pkg;
            this.icon = icon;
            this.core = core;
        }
    }

    private static void showMd3TargetAppsModal(final Context ctx, final AlwaysStrongMd3.Palette pal,
            final FrameLayout overlayHost, final Runnable onUpdated) {
        final PackageManager pm = ctx.getPackageManager();
        final Set<String> selected = new HashSet<>(RomStealth.parseSet(
                AlwaysStrongData.getStr(ctx.getContentResolver(), AlwaysStrongEngine.KEY_TARGET_APPS)));
        final List<AppRowData> allApps = new ArrayList<>();

        // Core Google Play Integrity packages
        for (String cp : CORE_PACKAGES) {
            try {
                ApplicationInfo ai = pm.getApplicationInfo(cp, 0);
                allApps.add(new AppRowData(pm.getApplicationLabel(ai).toString(), cp,
                        pm.getApplicationIcon(ai), true));
            } catch (Throwable ignored) {
                allApps.add(new AppRowData(cp, cp, null, true));
            }
        }

        // Installed user apps + any extra manually added packages
        List<ApplicationInfo> installed = pm.getInstalledApplications(0);
        Set<String> seen = new HashSet<>(CORE_PACKAGES);
        List<AppRowData> userList = new ArrayList<>();
        for (ApplicationInfo ai : installed) {
            if (seen.contains(ai.packageName)) continue;
            boolean isUser = (ai.flags & ApplicationInfo.FLAG_SYSTEM) == 0;
            if (isUser || selected.contains(ai.packageName)) {
                seen.add(ai.packageName);
                userList.add(new AppRowData(pm.getApplicationLabel(ai).toString(),
                        ai.packageName, pm.getApplicationIcon(ai), false));
            }
        }
        for (String extraPkg : selected) {
            if (!seen.contains(extraPkg)) {
                seen.add(extraPkg);
                userList.add(new AppRowData(extraPkg, extraPkg, null, false));
            }
        }
        Collections.sort(userList, (a, b) -> a.label.compareToIgnoreCase(b.label));
        allApps.addAll(userList);

        LinearLayout body = new LinearLayout(ctx);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(AlwaysStrongMd3.dp(ctx, 18), 0,
                AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 18));

        // MD3 Search pill
        LinearLayout searchPill = new LinearLayout(ctx);
        searchPill.setOrientation(LinearLayout.HORIZONTAL);
        searchPill.setGravity(Gravity.CENTER_VERTICAL);
        searchPill.setPadding(AlwaysStrongMd3.dp(ctx, 14), 0, AlwaysStrongMd3.dp(ctx, 14), 0);
        searchPill.setBackground(AlwaysStrongMd3.roundedRect(pal.field, pal.line,
                Math.max(1, AlwaysStrongMd3.dp(ctx, 1f)), AlwaysStrongMd3.dpf(ctx, 15)));
        ImageView sIcon = new ImageView(ctx);
        sIcon.setImageDrawable(new AlwaysStrongMd3.GlyphDrawable(AlwaysStrongMd3.IC_SEARCH, pal.faint, 2.0f));
        LinearLayout.LayoutParams silp = new LinearLayout.LayoutParams(
                AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 18));
        silp.rightMargin = AlwaysStrongMd3.dp(ctx, 10);
        searchPill.addView(sIcon, silp);

        final EditText searchInput = new EditText(ctx);
        searchInput.setHint("Search apps");
        searchInput.setHintTextColor(pal.faint);
        searchInput.setTextColor(pal.ink);
        searchInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.5f);
        searchInput.setBackground(null);
        searchInput.setSingleLine(true);
        searchPill.addView(searchInput, new LinearLayout.LayoutParams(
                0, AlwaysStrongMd3.dp(ctx, 44), 1f));
        LinearLayout.LayoutParams splp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, AlwaysStrongMd3.dp(ctx, 44));
        splp.bottomMargin = AlwaysStrongMd3.dp(ctx, 12);
        body.addView(searchPill, splp);

        // Overflow menu bar (hidden until 3-dot tapped)
        final LinearLayout overflowMenu = AlwaysStrongMd3.makeCard(ctx, pal);
        overflowMenu.setVisibility(View.GONE);
        LinearLayout.LayoutParams oml = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        oml.bottomMargin = AlwaysStrongMd3.dp(ctx, 10);
        body.addView(overflowMenu, oml);

        ScrollView listScroll = new ScrollView(ctx);
        final LinearLayout listHost = new LinearLayout(ctx);
        listHost.setOrientation(LinearLayout.VERTICAL);
        listScroll.addView(listHost);
        body.addView(listScroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        final Runnable persist = () -> {
            Settings.Global.putString(ctx.getContentResolver(),
                    AlwaysStrongEngine.KEY_TARGET_APPS, RomStealth.serializeSet(selected));
            onUpdated.run();
        };

        final Runnable[] renderRef = new Runnable[1];
        renderRef[0] = () -> {
            listHost.removeAllViews();
            String q = searchInput.getText() != null
                    ? searchInput.getText().toString().trim().toLowerCase(Locale.ROOT) : "";
            List<AppRowData> visible = new ArrayList<>();
            for (AppRowData a : allApps) {
                if (q.isEmpty() || a.label.toLowerCase(Locale.ROOT).contains(q)
                        || a.pkg.toLowerCase(Locale.ROOT).contains(q)) {
                    visible.add(a);
                }
            }
            if (visible.isEmpty()) {
                TextView emp = new TextView(ctx);
                emp.setText("No matching apps found. Use the 3-dot menu to add a package manually.");
                emp.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
                emp.setTextColor(pal.sub);
                emp.setGravity(Gravity.CENTER);
                emp.setPadding(AlwaysStrongMd3.dp(ctx, 12), AlwaysStrongMd3.dp(ctx, 28),
                        AlwaysStrongMd3.dp(ctx, 12), AlwaysStrongMd3.dp(ctx, 28));
                listHost.addView(emp);
                return;
            }
            LinearLayout card = AlwaysStrongMd3.makeCard(ctx, pal);
            for (int i = 0; i < visible.size(); i++) {
                final AppRowData app = visible.get(i);
                LinearLayout row = new LinearLayout(ctx);
                row.setOrientation(LinearLayout.HORIZONTAL);
                row.setGravity(Gravity.CENTER_VERTICAL);
                row.setMinimumHeight(AlwaysStrongMd3.dp(ctx, 58));
                row.setPadding(AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 10),
                        AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 10));
                row.setFocusable(true);
                row.setClickable(true);
                row.setBackground(AlwaysStrongMd3.pressableBackground(
                        Color.TRANSPARENT, pal.press, pal.accent, AlwaysStrongMd3.dp(ctx, 2), 0));

                FrameLayout av = new FrameLayout(ctx);
                av.setBackground(AlwaysStrongMd3.roundedRect(pal.field, 0, 0, AlwaysStrongMd3.dpf(ctx, 11)));
                av.setClipToOutline(true);
                LinearLayout.LayoutParams avlp = new LinearLayout.LayoutParams(
                        AlwaysStrongMd3.dp(ctx, 36), AlwaysStrongMd3.dp(ctx, 36));
                avlp.rightMargin = AlwaysStrongMd3.dp(ctx, 12);
                if (app.icon != null) {
                    ImageView iv = new ImageView(ctx);
                    iv.setScaleType(ImageView.ScaleType.CENTER_CROP);
                    iv.setImageDrawable(app.icon);
                    av.addView(iv, new FrameLayout.LayoutParams(
                            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
                } else {
                    TextView init = new TextView(ctx);
                    init.setText(app.label.isEmpty() ? "?" : app.label.substring(0, 1).toUpperCase(Locale.US));
                    init.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
                    init.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
                    init.setTextColor(pal.sub);
                    init.setGravity(Gravity.CENTER);
                    av.addView(init, new FrameLayout.LayoutParams(
                            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
                }
                row.addView(av, avlp);

                LinearLayout col = new LinearLayout(ctx);
                col.setOrientation(LinearLayout.VERTICAL);
                TextView nt = new TextView(ctx);
                nt.setText(app.label);
                nt.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.5f);
                nt.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
                nt.setTextColor(pal.ink);
                nt.setSingleLine(true);
                nt.setEllipsize(TextUtils.TruncateAt.END);
                col.addView(nt);

                TextView pt = new TextView(ctx);
                pt.setText(app.core ? (app.pkg + " · core") : app.pkg);
                pt.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);
                pt.setTextColor(pal.sub);
                pt.setSingleLine(true);
                pt.setEllipsize(TextUtils.TruncateAt.END);
                col.addView(pt);
                row.addView(col, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

                final AlwaysStrongMd3.Md3CheckCircle cb = new AlwaysStrongMd3.Md3CheckCircle(ctx, pal);
                if (app.core) {
                    cb.setActiveColor(pal.good);
                    cb.setChecked(true);
                } else {
                    cb.setChecked(selected.contains(app.pkg));
                }
                row.addView(cb);

                row.setOnClickListener(v -> {
                    if (app.core) {
                        AlwaysStrongMd3.showFloatingToast(overlayHost,
                                "Core Google Play package is always covered when Keybox is on", pal);
                        return;
                    }
                    if (selected.contains(app.pkg)) selected.remove(app.pkg);
                    else selected.add(app.pkg);
                    cb.setChecked(selected.contains(app.pkg));
                    persist.run();
                });

                card.addView(row);
                if (i < visible.size() - 1) {
                    card.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 62, 0));
                }
            }
            listHost.addView(card);
        };

        // Populate 3-dot overflow menu items (Select all / Clear extra / Add package)
        overflowMenu.addView(makeMenuActionRow(ctx, pal, AlwaysStrongMd3.IC_CHECK, "Select all user apps", () -> {
            for (AppRowData a : allApps) {
                if (!a.core) selected.add(a.pkg);
            }
            overflowMenu.setVisibility(View.GONE);
            persist.run();
            renderRef[0].run();
            AlwaysStrongMd3.showFloatingToast(overlayHost, "Selected all user apps", pal);
        }));
        overflowMenu.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 46, 0));
        overflowMenu.addView(makeMenuActionRow(ctx, pal, AlwaysStrongMd3.IC_CLOSE, "Clear extra targets", () -> {
            selected.clear();
            overflowMenu.setVisibility(View.GONE);
            persist.run();
            renderRef[0].run();
            AlwaysStrongMd3.showFloatingToast(overlayHost, "Cleared extra target apps", pal);
        }));
        overflowMenu.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 46, 0));
        overflowMenu.addView(makeMenuActionRow(ctx, pal, AlwaysStrongMd3.IC_PLUS, "Add package", () -> {
            overflowMenu.setVisibility(View.GONE);
            showMd3AddPackageModal(ctx, pal, overlayHost, pkg -> {
                selected.add(pkg);
                boolean exists = false;
                for (AppRowData a : allApps) {
                    if (pkg.equals(a.pkg)) { exists = true; break; }
                }
                if (!exists) allApps.add(new AppRowData(pkg, pkg, null, false));
                persist.run();
                renderRef[0].run();
                AlwaysStrongMd3.showFloatingToast(overlayHost, "Added " + pkg, pal);
            });
        }));

        searchInput.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                renderRef[0].run();
            }
            @Override public void afterTextChanged(Editable s) {}
        });

        View kebabBtn = AlwaysStrongMd3.makeIconButton(ctx, AlwaysStrongMd3.IC_MORE, pal.ink, "More options", pal, v ->
                overflowMenu.setVisibility(overflowMenu.getVisibility() == View.VISIBLE ? View.GONE : View.VISIBLE));

        Dialog d = AlwaysStrongMd3.createMd3Dialog(ctx, pal, "Target apps", null,
                new View[]{kebabBtn}, body, true);
        renderRef[0].run();
        d.show();
    }

    interface StringCallback {
        void onResult(String value);
    }

    private static void showMd3AddPackageModal(final Context ctx, final AlwaysStrongMd3.Palette pal,
            final FrameLayout overlayHost, final StringCallback onAdd) {
        LinearLayout body = new LinearLayout(ctx);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 2),
                AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 18));

        TextView desc = new TextView(ctx);
        desc.setText("Add a package that isn't listed, by its application ID.");
        desc.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        desc.setTextColor(pal.sub);
        desc.setPadding(AlwaysStrongMd3.dp(ctx, 2), 0, AlwaysStrongMd3.dp(ctx, 2), AlwaysStrongMd3.dp(ctx, 12));
        body.addView(desc);

        final EditText pkgInput = new EditText(ctx);
        pkgInput.setHint("com.example.app");
        pkgInput.setHintTextColor(pal.faint);
        pkgInput.setTextColor(pal.ink);
        pkgInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.5f);
        pkgInput.setSingleLine(true);
        pkgInput.setPadding(AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 10),
                AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 10));
        pkgInput.setBackground(AlwaysStrongMd3.roundedRect(pal.field, pal.line,
                Math.max(1, AlwaysStrongMd3.dp(ctx, 1f)), AlwaysStrongMd3.dpf(ctx, 15)));
        body.addView(pkgInput, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, AlwaysStrongMd3.dp(ctx, 46)));

        final Dialog[] dlgRef = new Dialog[1];
        LinearLayout btnRow = new LinearLayout(ctx);
        btnRow.setOrientation(LinearLayout.HORIZONTAL);
        btnRow.setGravity(Gravity.END);
        btnRow.setPadding(0, AlwaysStrongMd3.dp(ctx, 16), 0, 0);

        TextView cancelBtn = AlwaysStrongMd3.makePillButton(ctx, "Cancel", false, false, pal, v -> {
            if (dlgRef[0] != null) dlgRef[0].dismiss();
        });
        TextView addBtn = AlwaysStrongMd3.makePillButton(ctx, "Add", true, false, pal, v -> {
            String pkg = pkgInput.getText() != null ? pkgInput.getText().toString().trim() : "";
            if (!pkg.matches("^[A-Za-z][A-Za-z0-9_]*(\\.[A-Za-z0-9_]+)+$")) {
                AlwaysStrongMd3.showFloatingToast(overlayHost, "Enter a valid package name", pal);
                return;
            }
            if (dlgRef[0] != null) dlgRef[0].dismiss();
            onAdd.onResult(pkg);
        });
        LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        sp.rightMargin = AlwaysStrongMd3.dp(ctx, 8);
        btnRow.addView(cancelBtn, sp);
        btnRow.addView(addBtn);
        body.addView(btnRow);

        dlgRef[0] = AlwaysStrongMd3.createMd3Dialog(ctx, pal, "Add package", null, null, body, false);
        dlgRef[0].show();
    }

    // ============================================================
    // MD3 MODAL 7: Reset Confirmation
    // ============================================================

    private static void showMd3ResetModal(final Context ctx, final AlwaysStrongMd3.Palette pal,
            final FrameLayout overlayHost, final Runnable onDone) {
        LinearLayout body = new LinearLayout(ctx);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(AlwaysStrongMd3.dp(ctx, 22), AlwaysStrongMd3.dp(ctx, 2),
                AlwaysStrongMd3.dp(ctx, 22), AlwaysStrongMd3.dp(ctx, 18));

        TextView desc = new TextView(ctx);
        desc.setText("This clears saved keybox.xml, PIF fingerprint, target apps, and turns all AlwaysStrong switches off (stock behavior with zero hooks).");
        desc.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
        desc.setTextColor(pal.sub);
        body.addView(desc);

        final Dialog[] dlgRef = new Dialog[1];
        LinearLayout btnRow = new LinearLayout(ctx);
        btnRow.setOrientation(LinearLayout.HORIZONTAL);
        btnRow.setGravity(Gravity.END);
        btnRow.setPadding(0, AlwaysStrongMd3.dp(ctx, 18), 0, 0);

        TextView cancelBtn = AlwaysStrongMd3.makePillButton(ctx, "Cancel", false, false, pal, v -> {
            if (dlgRef[0] != null) dlgRef[0].dismiss();
        });
        TextView resetBtn = AlwaysStrongMd3.makePillButton(ctx, "Reset", true, true, pal, v -> {
            ContentResolver cr = ctx.getContentResolver();
            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_ENABLED, false);
            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_PIF_ENABLED, false);
            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_SPOOF_PROPS, false);
            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_SPOOF_VENDING, false);
            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_KEYBOX_ENABLED, false);
            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_AUTO_TARGET, false);
            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_SPOOF_PROVIDER, false);
            AlwaysStrongData.setBool(cr, "always_strong_spoof_signature", false);
            AlwaysStrongData.setBool(cr, "always_strong_spoof_vending_sdk", false);
            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_BLOCK_ROM_SPOOF, false);
            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_CLEAN_ROM_TRACES, false);
            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_HIDE_ROM_IDENTITY, false);
            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_RKP_MFR_ENABLED, false);
            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_RKP_MFR_RECYCLE, false);
            Settings.Global.putString(cr, AlwaysStrongEngine.KEY_RKP_MFR_MANUAL, "");
            AlwaysStrongData.setBool(cr, AlwaysStrongData.KEY_CUSTOM_KEYBOX, false);
            AlwaysStrongData.setBool(cr, AlwaysStrongData.KEY_CUSTOM_PIF, false);
            Settings.Global.putString(cr, AlwaysStrongEngine.KEY_PIF_PROP, "");
            Settings.Global.putString(cr, AlwaysStrongEngine.KEY_KEYBOX_XML, "");
            Settings.Global.putString(cr, AlwaysStrongEngine.KEY_TARGET_APPS, "");
            Settings.Global.putString(cr, AlwaysStrongData.KEY_KEYBOX_NAME, "");
            Settings.Global.putString(cr, AlwaysStrongData.KEY_PIF_NAME, "");
            onDone.run();
            if (dlgRef[0] != null) dlgRef[0].dismiss();
            AlwaysStrongMd3.showFloatingToast(overlayHost, "AlwaysStrong reset to clean stock state", pal);
        });
        LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        sp.rightMargin = AlwaysStrongMd3.dp(ctx, 8);
        btnRow.addView(cancelBtn, sp);
        btnRow.addView(resetBtn);
        body.addView(btnRow);

        dlgRef[0] = AlwaysStrongMd3.createMd3Dialog(ctx, pal, "Reset to defaults", null, null, body, false);
        dlgRef[0].show();
    }

    // ============================================================
    // MD3 MODAL 8: Manufacturer Matcher (Exact AlwaysStrong mmModal)
    // ============================================================

    private static void showMd3ManufacturerMatcherModal(final Context ctx,
            final AlwaysStrongMd3.Palette pal, final FrameLayout overlayHost, final Runnable onUpdated) {
        final ContentResolver cr = ctx.getContentResolver();
        LinearLayout body = new LinearLayout(ctx);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(AlwaysStrongMd3.dp(ctx, 20), 0,
                AlwaysStrongMd3.dp(ctx, 20), AlwaysStrongMd3.dp(ctx, 18));

        TextView desc = new TextView(ctx);
        desc.setText("Native RKP Manufacturer Auto-Match (OID 1.3.6.1.4.1.11129.2.1.30). Matches Java Build and native libc manufacturer per-process for detectors and Google Play without touching Camera, Verifiers, or Root managers.");
        desc.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        desc.setTextColor(pal.sub);
        desc.setPadding(AlwaysStrongMd3.dp(ctx, 2), 0, AlwaysStrongMd3.dp(ctx, 2), AlwaysStrongMd3.dp(ctx, 12));
        body.addView(desc);

        final TextView nowSub = new TextView(ctx);
        final EditText manualInput = new EditText(ctx);
        final AlwaysStrongMd3.Md3Switch matchSw = new AlwaysStrongMd3.Md3Switch(ctx, pal);
        final AlwaysStrongMd3.Md3Switch recycleSw = new AlwaysStrongMd3.Md3Switch(ctx, pal);

        final AlwaysStrongEngine.RkpInfo rkp = AlwaysStrongData.activeRkpInfo(cr);
        final Runnable updateNowText = () -> {
            if (!matchSw.isChecked()) {
                nowSub.setText("Matching is off, reporting real OEM (" + android.os.Build.MANUFACTURER + ")");
                return;
            }
            String man = AlwaysStrongEngine.sanitizeManufacturer(
                    manualInput.getText() != null ? manualInput.getText().toString() : "");
            String eff = !man.isEmpty() ? man : rkp.manufacturer;
            if (eff.isEmpty()) {
                nowSub.setText("No RKP keybox brand detected, nothing to match");
            } else {
                String src = !man.isEmpty() ? "forced"
                        : (rkp.verifiedBootState.isEmpty() ? "from the keybox" : ("from the keybox · VB " + rkp.verifiedBootState));
                nowSub.setText(eff + " · " + src);
            }
        };

        LinearLayout mmCard = AlwaysStrongMd3.makeCard(ctx, pal);
        // Row 1: Matching toggle
        LinearLayout r1 = new LinearLayout(ctx);
        r1.setOrientation(LinearLayout.HORIZONTAL);
        r1.setGravity(Gravity.CENTER_VERTICAL);
        r1.setPadding(AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 12),
                AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 12));
        LinearLayout r1c = new LinearLayout(ctx);
        r1c.setOrientation(LinearLayout.VERTICAL);
        TextView r1t = new TextView(ctx);
        r1t.setText("Matching");
        r1t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        r1t.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        r1t.setTextColor(pal.ink);
        r1c.addView(r1t);
        TextView r1s = new TextView(ctx);
        r1s.setText("Off puts your real manufacturer back");
        r1s.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        r1s.setTextColor(pal.sub);
        r1c.addView(r1s);
        r1.addView(r1c, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        matchSw.setCheckedSilent(AlwaysStrongData.getBool(cr, AlwaysStrongEngine.KEY_RKP_MFR_ENABLED));
        matchSw.setOnCheckedListener((sw, on) -> updateNowText.run());
        r1.addView(matchSw);
        mmCard.addView(r1);
        mmCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 16, 16));

        // Row 2: Manufacturer override input
        LinearLayout r2 = new LinearLayout(ctx);
        r2.setOrientation(LinearLayout.HORIZONTAL);
        r2.setGravity(Gravity.CENTER_VERTICAL);
        r2.setPadding(AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 12),
                AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 12));
        LinearLayout r2c = new LinearLayout(ctx);
        r2c.setOrientation(LinearLayout.VERTICAL);
        TextView r2t = new TextView(ctx);
        r2t.setText("Manufacturer");
        r2t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        r2t.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        r2t.setTextColor(pal.ink);
        r2c.addView(r2t);
        TextView r2s = new TextView(ctx);
        r2s.setText("Empty follows the keybox");
        r2s.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        r2s.setTextColor(pal.sub);
        r2c.addView(r2s);
        r2.addView(r2c, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        manualInput.setHint("keybox");
        manualInput.setHintTextColor(pal.faint);
        manualInput.setTextColor(pal.ink);
        manualInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        manualInput.setGravity(Gravity.CENTER);
        manualInput.setSingleLine(true);
        manualInput.setText(AlwaysStrongData.getStr(cr, AlwaysStrongEngine.KEY_RKP_MFR_MANUAL));
        manualInput.setPadding(AlwaysStrongMd3.dp(ctx, 10), AlwaysStrongMd3.dp(ctx, 8),
                AlwaysStrongMd3.dp(ctx, 10), AlwaysStrongMd3.dp(ctx, 8));
        manualInput.setBackground(AlwaysStrongMd3.roundedRect(pal.field, pal.line,
                Math.max(1, AlwaysStrongMd3.dp(ctx, 1f)), AlwaysStrongMd3.dpf(ctx, 12)));
        manualInput.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) { updateNowText.run(); }
            @Override public void afterTextChanged(Editable s) {}
        });
        r2.addView(manualInput, new LinearLayout.LayoutParams(
                AlwaysStrongMd3.dp(ctx, 128), AlwaysStrongMd3.dp(ctx, 42)));
        mmCard.addView(r2);
        mmCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 16, 16));

        // Row 3: Now reporting live readout
        LinearLayout r3 = new LinearLayout(ctx);
        r3.setOrientation(LinearLayout.VERTICAL);
        r3.setPadding(AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 12),
                AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 12));
        TextView r3t = new TextView(ctx);
        r3t.setText("Now reporting");
        r3t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        r3t.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        r3t.setTextColor(pal.ink);
        r3.addView(r3t);
        nowSub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        nowSub.setTextColor(pal.good);
        nowSub.setPadding(0, AlwaysStrongMd3.dp(ctx, 2), 0, 0);
        r3.addView(nowSub);
        mmCard.addView(r3);
        mmCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 16, 16));

        // Row 4: Restart detector apps toggle
        LinearLayout r4 = new LinearLayout(ctx);
        r4.setOrientation(LinearLayout.HORIZONTAL);
        r4.setGravity(Gravity.CENTER_VERTICAL);
        r4.setPadding(AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 12),
                AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 12));
        LinearLayout r4c = new LinearLayout(ctx);
        r4c.setOrientation(LinearLayout.VERTICAL);
        TextView r4t = new TextView(ctx);
        r4t.setText("Restart detector apps");
        r4t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        r4t.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        r4t.setTextColor(pal.ink);
        r4c.addView(r4t);
        TextView r4s = new TextView(ctx);
        r4s.setText("Cold-start detectors & Play stack when changed");
        r4s.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        r4s.setTextColor(pal.sub);
        r4c.addView(r4s);
        r4.addView(r4c, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        recycleSw.setCheckedSilent(AlwaysStrongData.getBool(cr, AlwaysStrongEngine.KEY_RKP_MFR_RECYCLE));
        r4.addView(recycleSw);
        mmCard.addView(r4);
        body.addView(mmCard);

        updateNowText.run();

        final Dialog[] dlgRef = new Dialog[1];
        LinearLayout btnRow = new LinearLayout(ctx);
        btnRow.setOrientation(LinearLayout.HORIZONTAL);
        btnRow.setGravity(Gravity.END);
        btnRow.setPadding(0, AlwaysStrongMd3.dp(ctx, 14), 0, 0);
        TextView doneBtn = AlwaysStrongMd3.makePillButton(ctx, "Done", true, false, pal, v -> {
            String cleanMan = AlwaysStrongEngine.sanitizeManufacturer(
                    manualInput.getText() != null ? manualInput.getText().toString() : "");
            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_RKP_MFR_ENABLED, matchSw.isChecked());
            AlwaysStrongData.setBool(cr, AlwaysStrongEngine.KEY_RKP_MFR_RECYCLE, recycleSw.isChecked());
            Settings.Global.putString(cr, AlwaysStrongEngine.KEY_RKP_MFR_MANUAL, cleanMan);
            if (recycleSw.isChecked()) {
                AlwaysStrongData.restartPlayIntegrityStack(ctx, false);
            }
            onUpdated.run();
            if (dlgRef[0] != null) dlgRef[0].dismiss();
            AlwaysStrongMd3.showFloatingToast(overlayHost, "Manufacturer Matcher saved", pal);
        });
        btnRow.addView(doneBtn);
        body.addView(btnRow);

        dlgRef[0] = AlwaysStrongMd3.createMd3Dialog(ctx, pal, "Manufacturer Matcher", null, null, body, false);
        dlgRef[0].show();
    }

    // ---- Shared Row Builders ----

    private static LinearLayout makeSwitchRow(Context ctx, AlwaysStrongMd3.Palette pal,
            int iconId, int[] gradColors, String title, String subtitle,
            TextView[] subOut, AlwaysStrongMd3.Md3Switch[] swOut,
            AlwaysStrongMd3.Md3Switch.OnCheckedListener listener) {
        LinearLayout row = new LinearLayout(ctx);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinimumHeight(AlwaysStrongMd3.dp(ctx, 60));
        row.setPadding(AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 10),
                AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 10));
        row.setFocusable(true);
        row.setClickable(true);
        row.setBackground(AlwaysStrongMd3.pressableBackground(
                Color.TRANSPARENT, pal.press, pal.accent, AlwaysStrongMd3.dp(ctx, 2), 0));

        FrameLayout tile = AlwaysStrongMd3.makeIconTile(ctx, iconId, gradColors);
        ((LinearLayout.LayoutParams) tile.getLayoutParams()).rightMargin = AlwaysStrongMd3.dp(ctx, 14);
        row.addView(tile);

        LinearLayout col = new LinearLayout(ctx);
        col.setOrientation(LinearLayout.VERTICAL);
        TextView t = new TextView(ctx);
        t.setText(title);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        t.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        t.setTextColor(pal.ink);
        col.addView(t);

        TextView s = new TextView(ctx);
        s.setText(subtitle);
        s.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        s.setTextColor(pal.sub);
        s.setPadding(0, AlwaysStrongMd3.dp(ctx, 2), AlwaysStrongMd3.dp(ctx, 10), 0);
        col.addView(s);
        if (subOut != null) subOut[0] = s;
        row.addView(col, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        final AlwaysStrongMd3.Md3Switch sw = new AlwaysStrongMd3.Md3Switch(ctx, pal);
        sw.setContentDescription(title);
        sw.setOnCheckedListener(listener);
        if (swOut != null) swOut[0] = sw;
        row.addView(sw);
        row.setOnClickListener(v -> {
            if (sw.isEnabled()) sw.toggle();
        });
        return row;
    }

    private static LinearLayout makeActionPillRow(Context ctx, AlwaysStrongMd3.Palette pal,
            int iconId, int[] gradColors, String title, String subtitle, String btnLabel,
            boolean solid, TextView[] btnOut, final Runnable onClick) {
        LinearLayout row = new LinearLayout(ctx);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinimumHeight(AlwaysStrongMd3.dp(ctx, 60));
        row.setPadding(AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 10),
                AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 10));
        row.setFocusable(true);
        row.setClickable(true);
        row.setBackground(AlwaysStrongMd3.pressableBackground(
                Color.TRANSPARENT, pal.press, pal.accent, AlwaysStrongMd3.dp(ctx, 2), 0));

        FrameLayout tile = AlwaysStrongMd3.makeIconTile(ctx, iconId, gradColors);
        ((LinearLayout.LayoutParams) tile.getLayoutParams()).rightMargin = AlwaysStrongMd3.dp(ctx, 14);
        row.addView(tile);

        LinearLayout col = new LinearLayout(ctx);
        col.setOrientation(LinearLayout.VERTICAL);
        TextView t = new TextView(ctx);
        t.setText(title);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        t.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        t.setTextColor(pal.ink);
        col.addView(t);

        TextView s = new TextView(ctx);
        s.setText(subtitle);
        s.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        s.setTextColor(pal.sub);
        s.setPadding(0, AlwaysStrongMd3.dp(ctx, 2), AlwaysStrongMd3.dp(ctx, 10), 0);
        col.addView(s);
        row.addView(col, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView pill = AlwaysStrongMd3.makePillButton(ctx, btnLabel, solid, false, pal, v -> onClick.run());
        if (btnOut != null) btnOut[0] = pill;
        row.addView(pill);
        row.setOnClickListener(v -> onClick.run());
        return row;
    }

    private static LinearLayout makeNavTileRow(Context ctx, AlwaysStrongMd3.Palette pal,
            int iconId, int[] gradColors, String title, String subtitle,
            TextView[] titleOut, TextView[] subOut, View[] delBtnOut,
            final Runnable onDelete, final Runnable onClick) {
        LinearLayout row = new LinearLayout(ctx);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinimumHeight(AlwaysStrongMd3.dp(ctx, 60));
        row.setPadding(AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 11),
                AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 11));
        row.setFocusable(true);
        row.setClickable(true);
        row.setBackground(AlwaysStrongMd3.pressableBackground(
                Color.TRANSPARENT, pal.press, pal.accent, AlwaysStrongMd3.dp(ctx, 2), 0));

        FrameLayout tile = AlwaysStrongMd3.makeIconTile(ctx, iconId, gradColors);
        ((LinearLayout.LayoutParams) tile.getLayoutParams()).rightMargin = AlwaysStrongMd3.dp(ctx, 14);
        row.addView(tile);

        LinearLayout col = new LinearLayout(ctx);
        col.setOrientation(LinearLayout.VERTICAL);
        TextView t = new TextView(ctx);
        t.setText(title);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        t.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        t.setTextColor(pal.ink);
        t.setMaxLines(2);
        t.setEllipsize(TextUtils.TruncateAt.END);
        col.addView(t);
        if (titleOut != null) titleOut[0] = t;

        if (subtitle != null) {
            TextView s = new TextView(ctx);
            s.setText(subtitle);
            s.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
            s.setTextColor(pal.sub);
            s.setPadding(0, AlwaysStrongMd3.dp(ctx, 2), AlwaysStrongMd3.dp(ctx, 8), 0);
            col.addView(s);
            if (subOut != null) subOut[0] = s;
        }
        row.addView(col, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        if (onDelete != null) {
            View del = AlwaysStrongMd3.makeIconButton(ctx, AlwaysStrongMd3.IC_TRASH, pal.faint,
                    "Remove " + title, pal, v -> onDelete.run());
            del.setVisibility(View.GONE);
            if (delBtnOut != null) delBtnOut[0] = del;
            row.addView(del);
        }

        ImageView chev = new ImageView(ctx);
        chev.setImageDrawable(new AlwaysStrongMd3.GlyphDrawable(
                AlwaysStrongMd3.IC_CHEV_RIGHT, pal.faint, 2.0f));
        row.addView(chev, new LinearLayout.LayoutParams(
                AlwaysStrongMd3.dp(ctx, 20), AlwaysStrongMd3.dp(ctx, 20)));

        row.setOnClickListener(v -> onClick.run());
        return row;
    }

    private static LinearLayout makeCodeFlagRow(Context ctx, AlwaysStrongMd3.Palette pal,
            String codeName, String subtitle, List<AlwaysStrongMd3.Md3Switch> list,
            AlwaysStrongMd3.Md3Switch.OnCheckedListener listener) {
        LinearLayout row = new LinearLayout(ctx);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinimumHeight(AlwaysStrongMd3.dp(ctx, 56));
        row.setPadding(AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 10),
                AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 10));
        row.setFocusable(true);
        row.setClickable(true);
        row.setBackground(AlwaysStrongMd3.pressableBackground(
                Color.TRANSPARENT, pal.press, pal.accent, AlwaysStrongMd3.dp(ctx, 2), 0));

        LinearLayout col = new LinearLayout(ctx);
        col.setOrientation(LinearLayout.VERTICAL);
        TextView t = new TextView(ctx);
        t.setText(codeName);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.5f);
        t.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        t.setTextColor(pal.ink);
        col.addView(t);

        if (subtitle != null && !subtitle.isEmpty()) {
            TextView s = new TextView(ctx);
            s.setText(subtitle);
            s.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
            s.setTextColor(pal.sub);
            s.setPadding(0, AlwaysStrongMd3.dp(ctx, 2), AlwaysStrongMd3.dp(ctx, 10), 0);
            col.addView(s);
        }
        row.addView(col, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        final AlwaysStrongMd3.Md3Switch sw = new AlwaysStrongMd3.Md3Switch(ctx, pal);
        sw.setContentDescription(codeName);
        sw.setOnCheckedListener(listener);
        list.add(sw);
        row.addView(sw);
        row.setOnClickListener(v -> {
            if (sw.isEnabled()) sw.toggle();
        });
        return row;
    }

    private static LinearLayout makeMenuActionRow(Context ctx, AlwaysStrongMd3.Palette pal,
            int iconId, String label, final Runnable onClick) {
        LinearLayout row = new LinearLayout(ctx);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinimumHeight(AlwaysStrongMd3.dp(ctx, 46));
        row.setPadding(AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 10),
                AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 10));
        row.setFocusable(true);
        row.setClickable(true);
        row.setBackground(AlwaysStrongMd3.pressableBackground(
                Color.TRANSPARENT, pal.press, pal.accent, AlwaysStrongMd3.dp(ctx, 2), 0));

        ImageView iv = new ImageView(ctx);
        iv.setImageDrawable(new AlwaysStrongMd3.GlyphDrawable(iconId, pal.sub, 1.85f));
        LinearLayout.LayoutParams ilp = new LinearLayout.LayoutParams(
                AlwaysStrongMd3.dp(ctx, 19), AlwaysStrongMd3.dp(ctx, 19));
        ilp.rightMargin = AlwaysStrongMd3.dp(ctx, 12);
        row.addView(iv, ilp);

        TextView tv = new TextView(ctx);
        tv.setText(label);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.5f);
        tv.setTextColor(pal.ink);
        row.addView(tv);
        row.setOnClickListener(v -> onClick.run());
        return row;
    }

    private static final class NavTabViews {
        final LinearLayout root;
        final FrameLayout pill;
        final AlwaysStrongMd3.GlyphDrawable icon;
        final TextView label;

        NavTabViews(LinearLayout root, FrameLayout pill, AlwaysStrongMd3.GlyphDrawable icon, TextView label) {
            this.root = root;
            this.pill = pill;
            this.icon = icon;
            this.label = label;
        }
    }

    private static NavTabViews makeBottomNavTab(Context ctx, AlwaysStrongMd3.Palette pal,
            int iconId, String labelText) {
        LinearLayout root = new LinearLayout(ctx);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER);
        root.setPadding(0, AlwaysStrongMd3.dp(ctx, 2), 0, AlwaysStrongMd3.dp(ctx, 2));
        root.setFocusable(true);
        root.setClickable(true);

        FrameLayout pill = new FrameLayout(ctx);
        AlwaysStrongMd3.GlyphDrawable gd = new AlwaysStrongMd3.GlyphDrawable(iconId, pal.sub, 1.9f);
        ImageView iv = new ImageView(ctx);
        iv.setImageDrawable(gd);
        int icPx = AlwaysStrongMd3.dp(ctx, 22);
        pill.addView(iv, new FrameLayout.LayoutParams(icPx, icPx, Gravity.CENTER));
        LinearLayout.LayoutParams pillLp = new LinearLayout.LayoutParams(
                AlwaysStrongMd3.dp(ctx, 60), AlwaysStrongMd3.dp(ctx, 30));
        pillLp.gravity = Gravity.CENTER_HORIZONTAL;
        root.addView(pill, pillLp);

        TextView lb = new TextView(ctx);
        lb.setText(labelText);
        lb.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);
        lb.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        lb.setTextColor(pal.sub);
        lb.setGravity(Gravity.CENTER);
        lb.setPadding(0, AlwaysStrongMd3.dp(ctx, 3), 0, 0);
        LinearLayout.LayoutParams lbLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lbLp.gravity = Gravity.CENTER_HORIZONTAL;
        root.addView(lb, lbLp);
        return new NavTabViews(root, pill, gd, lb);
    }

    private static void styleBottomNavTab(NavTabViews tab, boolean active,
            AlwaysStrongMd3.Palette pal, Context ctx) {
        if (active) {
            tab.pill.setBackground(AlwaysStrongMd3.roundedRect(
                    pal.accentSoft, 0, 0, AlwaysStrongMd3.dpf(ctx, 999)));
            tab.icon.setTintColor(pal.accentOnSoft);
            tab.label.setTextColor(pal.accentOnSoft);
        } else {
            tab.pill.setBackground(null);
            tab.icon.setTintColor(pal.sub);
            tab.label.setTextColor(pal.sub);
        }
    }
}
