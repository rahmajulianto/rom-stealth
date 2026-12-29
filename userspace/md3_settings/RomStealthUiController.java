package com.android.settings.stealth;

import android.app.ActionBar;
import android.app.Activity;
import android.app.Dialog;
import android.content.ComponentName;
import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.os.Handler;
import android.os.Looper;
import android.os.RomStealth;
import android.os.SELinux;
import android.os.SystemProperties;
import android.provider.Settings;
import android.text.Editable;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.BaseAdapter;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ScrollView;
import android.widget.TextView;

import androidx.preference.PreferenceFragmentCompat;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.WeakHashMap;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Unified Christmas MD3 UI controller for ROM Stealth inside Settings.apk.
 * - Shares AlwaysStrongMd3's exact Nusantara v38 Christmas palette, gold-rimmed icon tiles,
 *   crimson-gold-pine switches, 24dp grouped cards, and 28dp golden-bordered modals.
 * - Wraps super.onCreateView() safely so PreferenceFragmentCompat lifecycle remains intact.
 */
public final class RomStealthUiController {
    private static final WeakHashMap<PreferenceFragmentCompat, Runnable> REFRESHERS =
            new WeakHashMap<>();

    private RomStealthUiController() {}

    public static View wrapView(final PreferenceFragmentCompat frag, final View superView) {
        if (frag == null || superView == null) return superView;
        final Context ctx = superView.getContext();
        final FrameLayout wrapper = new FrameLayout(ctx);
        wrapper.setLayoutParams(new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        superView.setVisibility(View.GONE);
        wrapper.addView(superView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        final FrameLayout host = new FrameLayout(ctx);
        wrapper.addView(host, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        mountUi(frag, host);
        return wrapper;
    }

    public static void refresh(final PreferenceFragmentCompat frag) {
        if (frag == null) return;
        Runnable r = REFRESHERS.get(frag);
        if (r != null) r.run();
    }

    public static void onDestroyView(final PreferenceFragmentCompat frag) {
        if (frag == null) return;
        REFRESHERS.remove(frag);
        try {
            Activity act = frag.getActivity();
            if (act != null) {
                ActionBar ab = act.getActionBar();
                if (ab != null) ab.show();
                int hdrId = act.getResources().getIdentifier(
                        "nad58_header_wrap", "id", act.getPackageName());
                if (hdrId != 0) {
                    View hdr = act.findViewById(hdrId);
                    if (hdr != null) hdr.setVisibility(View.VISIBLE);
                }
            }
        } catch (Throwable ignored) {}
    }

    private static void mountUi(final PreferenceFragmentCompat frag, final FrameLayout overlayHost) {
        final Context ctx = overlayHost.getContext();
        final AlwaysStrongMd3.Palette pal =
                new AlwaysStrongMd3.Palette(AlwaysStrongMd3.resolveDarkMode(ctx));

        try {
            Activity act = frag.getActivity();
            if (act != null) {
                try {
                    if (act.getWindow() != null) {
                        act.getWindow().setBackgroundDrawable(new ColorDrawable(pal.bg));
                        act.getWindow().setStatusBarColor(pal.bg);
                        act.getWindow().setNavigationBarColor(pal.bg);
                    }
                } catch (Throwable ignored) {}
                ActionBar ab = act.getActionBar();
                if (ab != null) ab.hide();
                int hdrId = act.getResources().getIdentifier(
                        "nad58_header_wrap", "id", act.getPackageName());
                if (hdrId != 0) {
                    View hdr = act.findViewById(hdrId);
                    if (hdr != null) hdr.setVisibility(View.GONE);
                }
                int cfId = act.getResources().getIdentifier(
                        "content_frame", "id", act.getPackageName());
                if (cfId != 0) {
                    View cf = act.findViewById(cfId);
                    if (cf != null) {
                        cf.setBackgroundColor(pal.bg);
                        cf.setPadding(0, 0, 0, 0);
                    }
                }
                int cpId = act.getResources().getIdentifier(
                        "content_parent", "id", act.getPackageName());
                if (cpId != 0) {
                    View cp = act.findViewById(cpId);
                    if (cp != null) cp.setBackgroundColor(pal.bg);
                }
                AlwaysStrongMd3.styleSystemBars(act.getWindow(), pal);
            }
        } catch (Throwable ignored) {}

        overlayHost.removeAllViews();
        overlayHost.setBackgroundColor(pal.bg);
        overlayHost.setFitsSystemWindows(false);

        LinearLayout root = new LinearLayout(ctx);
        root.setOrientation(LinearLayout.VERTICAL);

        // 1. Sticky Christmas Top Bar (matching AlwaysStrong 1:1)
        LinearLayout topBar = new LinearLayout(ctx);
        topBar.setOrientation(LinearLayout.HORIZONTAL);
        topBar.setGravity(Gravity.CENTER_VERTICAL);
        topBar.setBackgroundColor(pal.bg);
        topBar.setTranslationZ(AlwaysStrongMd3.dpf(ctx, 2));
        topBar.setPadding(AlwaysStrongMd3.dp(ctx, 8), AlwaysStrongMd3.dp(ctx, 6),
                AlwaysStrongMd3.dp(ctx, 10), AlwaysStrongMd3.dp(ctx, 4));

        topBar.addView(AlwaysStrongMd3.makeIconButton(ctx, AlwaysStrongMd3.IC_BACK, pal.ink,
                "Navigate up", pal, v -> {
                    Activity act = frag.getActivity();
                    if (act != null) act.onBackPressed();
                }));

        final LinearLayout stickyTitleRow = new LinearLayout(ctx);
        stickyTitleRow.setOrientation(LinearLayout.HORIZONTAL);
        stickyTitleRow.setGravity(Gravity.CENTER_VERTICAL);
        stickyTitleRow.setPadding(AlwaysStrongMd3.dp(ctx, 6), 0, AlwaysStrongMd3.dp(ctx, 6), 0);
        stickyTitleRow.setAlpha(0f);

        TextView stickyTitle = new TextView(ctx);
        stickyTitle.setText("ROM Stealth");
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

        final Runnable[] refreshRef = new Runnable[1];
        topBar.addView(AlwaysStrongMd3.makeIconButton(ctx, AlwaysStrongMd3.IC_SYNC, pal.ink,
                "Refresh stealth status", pal, v -> {
                    if (refreshRef[0] != null) refreshRef[0].run();
                    AlwaysStrongMd3.showFloatingToast(overlayHost, "Stealth status refreshed", pal);
                }));
        topBar.addView(AlwaysStrongMd3.makeIconButton(ctx,
                pal.dark ? AlwaysStrongMd3.IC_SUN : AlwaysStrongMd3.IC_MOON, pal.ink,
                "Toggle theme", pal, v -> {
                    AlwaysStrongMd3.toggleThemePreference(ctx, pal.dark);
                    mountUi(frag, overlayHost);
                }));
        root.addView(topBar);

        final View topBarLine = new View(ctx);
        topBarLine.setBackgroundColor(pal.goldLine);
        topBarLine.setAlpha(0f);
        root.addView(topBarLine, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, Math.max(1, AlwaysStrongMd3.dp(ctx, 1f))));

        // 2. Scrollable Content Area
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

        LinearLayout content = new LinearLayout(ctx);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 2),
                AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 30));

        // Hero Header
        LinearLayout hero = new LinearLayout(ctx);
        hero.setOrientation(LinearLayout.VERTICAL);
        hero.setPadding(AlwaysStrongMd3.dp(ctx, 8), AlwaysStrongMd3.dp(ctx, 4),
                AlwaysStrongMd3.dp(ctx, 8), AlwaysStrongMd3.dp(ctx, 14));

        LinearLayout heroTitleRow = new LinearLayout(ctx);
        heroTitleRow.setOrientation(LinearLayout.HORIZONTAL);
        heroTitleRow.setGravity(Gravity.CENTER_VERTICAL);

        TextView heroTitle = new TextView(ctx);
        heroTitle.setText("ROM Stealth");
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
        content.addView(hero);

        // 2A. Engine Status Hero Card (matches AlwaysStrong Keybox status card)
        LinearLayout statusCard = AlwaysStrongMd3.makeCard(ctx, pal);
        LinearLayout statusRow = new LinearLayout(ctx);
        statusRow.setOrientation(LinearLayout.HORIZONTAL);
        statusRow.setGravity(Gravity.CENTER_VERTICAL);
        statusRow.setPadding(AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 15),
                AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 15));

        final FrameLayout statusIconTile = AlwaysStrongMd3.makeSoftIconTile(
                ctx, AlwaysStrongMd3.IC_SHIELD_CHECK, pal.goodSoft, pal.good, 36);
        ((LinearLayout.LayoutParams) statusIconTile.getLayoutParams()).rightMargin =
                AlwaysStrongMd3.dp(ctx, 12);
        statusRow.addView(statusIconTile);

        LinearLayout statusCol = new LinearLayout(ctx);
        statusCol.setOrientation(LinearLayout.VERTICAL);
        TextView statusTitle = new TextView(ctx);
        statusTitle.setText("Kernel & Stealth Engine");
        statusTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        statusTitle.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        statusTitle.setTextColor(pal.ink);
        statusCol.addView(statusTitle);

        final TextView statusDetail = new TextView(ctx);
        statusDetail.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        statusDetail.setTextColor(pal.sub);
        statusDetail.setPadding(0, AlwaysStrongMd3.dp(ctx, 2), 0, 0);
        statusCol.addView(statusDetail);
        statusRow.addView(statusCol, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        LinearLayout checksRow = new LinearLayout(ctx);
        checksRow.setOrientation(LinearLayout.HORIZONTAL);
        checksRow.setGravity(Gravity.CENTER_VERTICAL);
        final AlwaysStrongMd3.GlyphDrawable[] engineChecks = new AlwaysStrongMd3.GlyphDrawable[3];
        for (int i = 0; i < 3; i++) {
            ImageView civ = new ImageView(ctx);
            engineChecks[i] = new AlwaysStrongMd3.GlyphDrawable(
                    AlwaysStrongMd3.IC_CHECK_CIRCLE, pal.track, 2.0f);
            civ.setImageDrawable(engineChecks[i]);
            LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(
                    AlwaysStrongMd3.dp(ctx, 24), AlwaysStrongMd3.dp(ctx, 24));
            if (i > 0) clp.leftMargin = AlwaysStrongMd3.dp(ctx, 5);
            checksRow.addView(civ, clp);
        }
        statusRow.addView(checksRow);
        statusCard.addView(statusRow);
        content.addView(statusCard);

        // 2B. Section: Play Integrity & Device Identity
        content.addView(AlwaysStrongMd3.makeSectionLabel(
                ctx, "Play Integrity & Device Identity", pal, false));
        LinearLayout coreCard = AlwaysStrongMd3.makeCard(ctx, pal);

        final TextView[] asSubRef = new TextView[1];
        coreCard.addView(makeNavRow(ctx, pal, AlwaysStrongMd3.IC_KEY, AlwaysStrongMd3.TILE_CRIMSON,
                "AlwaysStrong Play Integrity", "Off · Zero hooks active", asSubRef,
                () -> AlwaysStrongPrefsController.openPanel(frag, 0, () -> {
                    if (refreshRef[0] != null) refreshRef[0].run();
                })));
        coreCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 68, 0));

        coreCard.addView(makeNavRow(ctx, pal, AlwaysStrongMd3.IC_SHIELD_CHECK, AlwaysStrongMd3.TILE_PINE,
                "App Profiles & Privacy",
                "Per-app multi-profile data isolation, device spoofing & KuySpoof", null,
                () -> {
                    try {
                        Intent i = new Intent(Intent.ACTION_MAIN);
                        i.setComponent(new ComponentName("com.android.stealthprofiles",
                                "com.android.stealthprofiles.AppProfilesActivity"));
                        ctx.startActivity(i);
                    } catch (Throwable t) {
                        AlwaysStrongMd3.showFloatingToast(overlayHost,
                                "App Profiles module unavailable", pal);
                    }
                }));
        content.addView(coreCard);

        // 2C. Section: Per-App Stealth Guards
        content.addView(AlwaysStrongMd3.makeSectionLabel(ctx, "Per-App Stealth Guards", pal, false));
        LinearLayout guardsCard = AlwaysStrongMd3.makeCard(ctx, pal);

        final TextView[] hideDevSub = new TextView[1];
        guardsCard.addView(makeNavRow(ctx, pal, AlwaysStrongMd3.IC_TERMINAL, AlwaysStrongMd3.TILE_SPRUCE,
                "Hide Developer Options & ADB",
                "Hide ADB, USB debugging, Developer Options & mock location per app", hideDevSub,
                () -> showMd3StealthAppPicker(ctx, pal, overlayHost,
                        RomStealth.KEY_HIDE_DEV_APPS,
                        "Hide Developer Options & ADB",
                        "Selected apps see Developer Options and USB debugging as off.",
                        false, () -> { if (refreshRef[0] != null) refreshRef[0].run(); })));
        guardsCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 68, 0));

        final AlwaysStrongMd3.Md3Switch[] mockGlobalSw = new AlwaysStrongMd3.Md3Switch[1];
        guardsCard.addView(makeSwitchRow(ctx, pal, AlwaysStrongMd3.IC_PIN_LOC, AlwaysStrongMd3.TILE_GOLD,
                "Hide Mock Location (System-Wide)",
                "Strip mock flags, normalize GPS properties & hide mock apps in GMS FusedLocation",
                mockGlobalSw, (sw, on) -> {
                    Settings.Secure.putInt(ctx.getContentResolver(),
                            RomStealth.KEY_HIDE_MOCK_LOCATION, on ? 1 : 0);
                    AlwaysStrongMd3.showFloatingToast(overlayHost,
                            on ? "System-wide mock hide enabled" : "System-wide mock hide disabled", pal);
                }));
        guardsCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 68, 0));

        final TextView[] hideMockAppsSub = new TextView[1];
        guardsCard.addView(makeNavRow(ctx, pal, AlwaysStrongMd3.IC_PIN_LOC, AlwaysStrongMd3.TILE_GOLD,
                "Hide Mock Location (Per-App)",
                "Hide mock location flags, AppOps & ACCESS_MOCK_LOCATION apps for selected targets",
                hideMockAppsSub,
                () -> showMd3StealthAppPicker(ctx, pal, overlayHost,
                        RomStealth.KEY_HIDE_MOCK_APPS,
                        "Hide Mock Location (Per-App)",
                        "Hide mock location flags and AppOps specifically for these target apps.",
                        false, () -> { if (refreshRef[0] != null) refreshRef[0].run(); })));
        guardsCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 68, 0));

        final TextView[] hideAppListSub = new TextView[1];
        guardsCard.addView(makeNavRow(ctx, pal, AlwaysStrongMd3.IC_EYE_OFF, AlwaysStrongMd3.TILE_BERRY,
                "Hide App List (Target apps)",
                "Hide root, stealth, modding & custom-ROM packages from selected apps",
                hideAppListSub,
                () -> showMd3StealthAppPicker(ctx, pal, overlayHost,
                        RomStealth.KEY_HIDE_APP_LIST_APPS,
                        "Hide App List (Target apps)",
                        "Filter root, modding, and custom packages when these apps query PackageManager.",
                        false, () -> { if (refreshRef[0] != null) refreshRef[0].run(); })));
        guardsCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 68, 0));

        final TextView[] extraHiddenSub = new TextView[1];
        guardsCard.addView(makeNavRow(ctx, pal, AlwaysStrongMd3.IC_APPS, AlwaysStrongMd3.TILE_BERRY,
                "Extra Hidden Packages",
                "Additional packages hidden from the target apps above",
                extraHiddenSub,
                () -> showMd3StealthAppPicker(ctx, pal, overlayHost,
                        RomStealth.KEY_HIDDEN_PACKAGES,
                        "Extra Hidden Packages",
                        "Choose extra installed apps to hide from target apps in Hide App List.",
                        true, () -> { if (refreshRef[0] != null) refreshRef[0].run(); })));
        guardsCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 68, 0));

        final TextView[] hideA11ySub = new TextView[1];
        guardsCard.addView(makeNavRow(ctx, pal, AlwaysStrongMd3.IC_ACCESSIBILITY, AlwaysStrongMd3.TILE_COCOA,
                "Hide Accessibility Services",
                "Report zero installed and enabled accessibility services per app",
                hideA11ySub,
                () -> showMd3StealthAppPicker(ctx, pal, overlayHost,
                        RomStealth.KEY_HIDE_A11Y_APPS,
                        "Hide Accessibility Services",
                        "Selected apps see no enabled accessibility services.",
                        false, () -> { if (refreshRef[0] != null) refreshRef[0].run(); })));
        content.addView(guardsCard);

        // 2D. Section: Rescue & Runtime
        content.addView(AlwaysStrongMd3.makeSectionLabel(ctx, "Rescue & Runtime", pal, false));
        LinearLayout rescueCard = AlwaysStrongMd3.makeCard(ctx, pal);

        final AlwaysStrongMd3.Md3Switch[] autoAdbSw = new AlwaysStrongMd3.Md3Switch[1];
        rescueCard.addView(makeSwitchRow(ctx, pal, AlwaysStrongMd3.IC_TERMINAL, AlwaysStrongMd3.TILE_CRIMSON,
                "Auto ADB & Auto-Approve",
                "Keep USB debugging on at boot and auto-authorize PC RSA keys (ro.adb.secure=1 kept)",
                autoAdbSw, (sw, on) -> {
                    ContentResolver cr = ctx.getContentResolver();
                    Settings.Secure.putInt(cr, RomStealth.KEY_AUTO_ADB, on ? 1 : 0);
                    if (on) {
                        Settings.Global.putInt(cr, Settings.Global.ADB_ENABLED, 1);
                    }
                    AlwaysStrongMd3.showFloatingToast(overlayHost,
                            on ? "Auto ADB enabled" : "Auto ADB disabled", pal);
                }));
        rescueCard.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 68, 0));
        final AlwaysStrongMd3.Md3Switch[] stayAwakeSw = new AlwaysStrongMd3.Md3Switch[1];
        rescueCard.addView(makeSwitchRow(ctx, pal, AlwaysStrongMd3.IC_SUN, AlwaysStrongMd3.TILE_COCOA,
                "Stay Awake on USB",
                "Keep screen awake while connected to USB/charging without enabling Developer Options",
                stayAwakeSw, (sw, on) -> {
                    ContentResolver cr = ctx.getContentResolver();
                    Settings.Global.putInt(cr, Settings.Global.STAY_ON_WHILE_PLUGGED_IN, on ? 7 : 0);
                    AlwaysStrongMd3.showFloatingToast(overlayHost,
                            on ? "Stay Awake on USB enabled" : "Stay Awake on USB disabled", pal);
                }));
        content.addView(rescueCard);

        TextView footNote = new TextView(ctx);
        footNote.setText("ROM Stealth · Nusantara Christmas Edition");
        footNote.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        footNote.setTextColor(pal.sub);
        footNote.setGravity(Gravity.CENTER);
        footNote.setPadding(0, AlwaysStrongMd3.dp(ctx, 20), 0, AlwaysStrongMd3.dp(ctx, 6));
        content.addView(footNote);

        scroll.addView(content);
        root.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        overlayHost.addView(root, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        // State refresh binding
        Runnable refreshFn = () -> {
            ContentResolver cr = ctx.getContentResolver();
            boolean enforcing = SELinux.isSELinuxEnforced();
            String se = enforcing ? "Enforcing" : "Permissive";
            String svc = SystemProperties.get("init.svc.sys_cfg_sync", "stopped");
            boolean daemonUp = "running".equals(svc);
            String krel = System.getProperty("os.version", "unknown");

            heroSub.setText("SELinux " + se + " · Daemon " + svc);
            statusDetail.setText("Kernel " + krel + " · SELinux " + se + " · Daemon " + svc);
            engineChecks[0].setCheckColors(pal.checkGreen, pal.checkMark);
            engineChecks[1].setCheckColors(enforcing ? pal.checkGreen : pal.track,
                    enforcing ? pal.checkMark : pal.sub);
            engineChecks[2].setCheckColors(daemonUp ? pal.checkGreen : pal.track,
                    daemonUp ? pal.checkMark : pal.sub);

            if (asSubRef[0] != null) {
                asSubRef[0].setText(AlwaysStrongPrefsController.buildEntrySummary(ctx));
            }

            if (mockGlobalSw[0] != null) {
                mockGlobalSw[0].setCheckedSilent(
                        Settings.Secure.getInt(cr, RomStealth.KEY_HIDE_MOCK_LOCATION, 1) == 1);
            }
            if (autoAdbSw[0] != null) {
                autoAdbSw[0].setCheckedSilent(
                        Settings.Secure.getInt(cr, RomStealth.KEY_AUTO_ADB, 1) == 1);
            }
            if (stayAwakeSw[0] != null) {
                stayAwakeSw[0].setCheckedSilent(
                        Settings.Global.getInt(cr, Settings.Global.STAY_ON_WHILE_PLUGGED_IN, 0) != 0);
            }

            setCountSub(cr, hideDevSub[0], RomStealth.KEY_HIDE_DEV_APPS,
                    "Hide ADB, USB debugging, Developer Options & mock location per app");
            setCountSub(cr, hideMockAppsSub[0], RomStealth.KEY_HIDE_MOCK_APPS,
                    "Hide mock location flags, AppOps & ACCESS_MOCK_LOCATION apps for selected targets");
            setCountSub(cr, hideAppListSub[0], RomStealth.KEY_HIDE_APP_LIST_APPS,
                    "Hide root, stealth, modding & custom-ROM packages from selected apps");
            setCountSub(cr, extraHiddenSub[0], RomStealth.KEY_HIDDEN_PACKAGES,
                    "Additional packages hidden from the target apps above");
            setCountSub(cr, hideA11ySub[0], RomStealth.KEY_HIDE_A11Y_APPS,
                    "Report zero installed and enabled accessibility services per app");
        };
        refreshRef[0] = refreshFn;
        REFRESHERS.put(frag, refreshFn);
        refreshFn.run();
    }

    private static void setCountSub(ContentResolver cr, TextView tv, String secureKey, String fallback) {
        if (tv == null) return;
        Set<String> set = RomStealth.parseSet(Settings.Secure.getString(cr, secureKey));
        if (set.isEmpty()) {
            tv.setText(fallback);
        } else {
            tv.setText(set.size() + " app(s) selected · Tap to configure");
        }
    }

    // ---- Christmas MD3 28dp App Picker Modal (replaces legacy bottom-sheet picker) ----

    private static final class PickerEntry {
        final String label;
        final String labelLower;
        final String pkg;
        final String pkgLower;
        final Drawable icon;

        PickerEntry(String label, String pkg, Drawable icon) {
            this.label = label;
            this.labelLower = label.toLowerCase(Locale.ROOT);
            this.pkg = pkg;
            this.pkgLower = pkg.toLowerCase(Locale.ROOT);
            this.icon = icon;
        }
    }

    private static void showMd3StealthAppPicker(final Context ctx,
            final AlwaysStrongMd3.Palette pal, final FrameLayout overlayHost,
            final String secureKey, final String title, final String subtitle,
            final boolean includeSystemNonCore, final Runnable onSaved) {
        final Set<String> selected = new HashSet<>(RomStealth.parseSet(
                Settings.Secure.getString(ctx.getContentResolver(), secureKey)));
        final List<PickerEntry> allApps = new ArrayList<>();
        final AtomicBoolean loading = new AtomicBoolean(true);

        LinearLayout body = new LinearLayout(ctx);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(AlwaysStrongMd3.dp(ctx, 18), 0,
                AlwaysStrongMd3.dp(ctx, 18), 0);

        TextView desc = new TextView(ctx);
        desc.setText(subtitle);
        desc.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        desc.setTextColor(pal.sub);
        desc.setPadding(AlwaysStrongMd3.dp(ctx, 2), 0, AlwaysStrongMd3.dp(ctx, 2), AlwaysStrongMd3.dp(ctx, 10));
        body.addView(desc);

        // Search pill + count badge row
        LinearLayout searchPill = new LinearLayout(ctx);
        searchPill.setOrientation(LinearLayout.HORIZONTAL);
        searchPill.setGravity(Gravity.CENTER_VERTICAL);
        searchPill.setPadding(AlwaysStrongMd3.dp(ctx, 14), 0, AlwaysStrongMd3.dp(ctx, 10), 0);
        searchPill.setBackground(AlwaysStrongMd3.roundedRect(pal.field, pal.line,
                Math.max(1, AlwaysStrongMd3.dp(ctx, 1f)), AlwaysStrongMd3.dpf(ctx, 15)));

        ImageView sIcon = new ImageView(ctx);
        sIcon.setImageDrawable(new AlwaysStrongMd3.GlyphDrawable(AlwaysStrongMd3.IC_SEARCH, pal.faint, 2.0f));
        LinearLayout.LayoutParams silp = new LinearLayout.LayoutParams(
                AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 18));
        silp.rightMargin = AlwaysStrongMd3.dp(ctx, 10);
        searchPill.addView(sIcon, silp);

        final EditText searchInput = new EditText(ctx);
        searchInput.setHint("Search apps or package");
        searchInput.setHintTextColor(pal.faint);
        searchInput.setTextColor(pal.ink);
        searchInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.5f);
        searchInput.setBackground(null);
        searchInput.setSingleLine(true);
        searchPill.addView(searchInput, new LinearLayout.LayoutParams(
                0, AlwaysStrongMd3.dp(ctx, 44), 1f));

        final TextView countBadge = AlwaysStrongMd3.makeBadge(ctx,
                selected.size() + " selected", pal.accentSoft, pal.accentOnSoft);
        searchPill.addView(countBadge);

        LinearLayout.LayoutParams splp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, AlwaysStrongMd3.dp(ctx, 44));
        splp.bottomMargin = AlwaysStrongMd3.dp(ctx, 10);
        body.addView(searchPill, splp);

        // Overflow menu (Select all / Clear all)
        final LinearLayout overflowMenu = AlwaysStrongMd3.makeCard(ctx, pal);
        overflowMenu.setVisibility(View.GONE);
        LinearLayout.LayoutParams oml = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        oml.bottomMargin = AlwaysStrongMd3.dp(ctx, 10);
        body.addView(overflowMenu, oml);

        // Viewport-bounded 24dp Christmas card hosting recycled ListView (zero HWUI overflow)
        FrameLayout listCard = new FrameLayout(ctx);
        listCard.setBackground(AlwaysStrongMd3.roundedRect(
                pal.card, pal.line, Math.max(1, AlwaysStrongMd3.dp(ctx, 0.8f)), AlwaysStrongMd3.dpf(ctx, 24)));
        listCard.setClipToOutline(true);

        final List<PickerEntry> visibleApps = new ArrayList<>();
        final ListView listView = new ListView(ctx);
        listView.setDivider(new ColorDrawable(pal.line));
        listView.setDividerHeight(Math.max(1, AlwaysStrongMd3.dp(ctx, 0.8f)));
        listView.setVerticalScrollBarEnabled(false);
        listView.setSelector(new ColorDrawable(Color.TRANSPARENT));

        final TextView stateTv = new TextView(ctx);
        stateTv.setText("Loading installed apps...");
        stateTv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
        stateTv.setTextColor(pal.sub);
        stateTv.setGravity(Gravity.CENTER);
        stateTv.setPadding(AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 32),
                AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 32));

        listCard.addView(listView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        listCard.addView(stateTv, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        body.addView(listCard, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        final Dialog[] dlgRef = new Dialog[1];
        final TextView[] saveBtnRef = new TextView[1];

        LinearLayout footer = new LinearLayout(ctx);
        footer.setOrientation(LinearLayout.HORIZONTAL);
        footer.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        footer.setBackgroundColor(pal.bg);
        footer.setPadding(0, AlwaysStrongMd3.dp(ctx, 12), 0, AlwaysStrongMd3.dp(ctx, 16));

        TextView cancelBtn = AlwaysStrongMd3.makePillButton(ctx, "Cancel", false, false, pal, v -> {
            if (dlgRef[0] != null) dlgRef[0].dismiss();
        });
        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        clp.rightMargin = AlwaysStrongMd3.dp(ctx, 8);
        footer.addView(cancelBtn, clp);

        TextView saveBtn = AlwaysStrongMd3.makePillButton(ctx,
                selected.isEmpty() ? "Save" : ("Save (" + selected.size() + ")"),
                true, false, pal, v -> {
                    Settings.Secure.putString(ctx.getContentResolver(),
                            secureKey, RomStealth.serializeSet(selected));
                    if (onSaved != null) onSaved.run();
                    if (dlgRef[0] != null) dlgRef[0].dismiss();
                    AlwaysStrongMd3.showFloatingToast(overlayHost,
                            "Saved " + selected.size() + " app(s)", pal);
                });
        saveBtnRef[0] = saveBtn;
        footer.addView(saveBtn);
        body.addView(footer, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        final Runnable updateChrome = () -> {
            int n = selected.size();
            countBadge.setText(n + " selected");
            if (saveBtnRef[0] != null) {
                saveBtnRef[0].setText(n > 0 ? ("Save (" + n + ")") : "Save");
            }
        };

        final BaseAdapter adapter = new BaseAdapter() {
            @Override public int getCount() { return visibleApps.size(); }
            @Override public PickerEntry getItem(int pos) { return visibleApps.get(pos); }
            @Override public long getItemId(int pos) { return pos; }

            @Override
            public View getView(int pos, View convertView, ViewGroup parent) {
                final PickerEntry app = visibleApps.get(pos);
                LinearLayout row = new LinearLayout(ctx);
                row.setOrientation(LinearLayout.HORIZONTAL);
                row.setGravity(Gravity.CENTER_VERTICAL);
                row.setMinimumHeight(AlwaysStrongMd3.dp(ctx, 56));
                row.setPadding(AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 10),
                        AlwaysStrongMd3.dp(ctx, 14), AlwaysStrongMd3.dp(ctx, 10));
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
                pt.setText(app.pkg);
                pt.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);
                pt.setTextColor(pal.sub);
                pt.setSingleLine(true);
                pt.setEllipsize(TextUtils.TruncateAt.END);
                col.addView(pt);
                row.addView(col, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

                final AlwaysStrongMd3.Md3CheckCircle cb = new AlwaysStrongMd3.Md3CheckCircle(ctx, pal);
                cb.setChecked(selected.contains(app.pkg));
                row.addView(cb);

                row.setOnClickListener(v -> {
                    if (selected.contains(app.pkg)) selected.remove(app.pkg);
                    else selected.add(app.pkg);
                    cb.setChecked(selected.contains(app.pkg));
                    updateChrome.run();
                });
                return row;
            }
        };
        listView.setAdapter(adapter);

        final Runnable[] renderRef = new Runnable[1];
        renderRef[0] = () -> {
            if (loading.get()) {
                listView.setVisibility(View.GONE);
                stateTv.setVisibility(View.VISIBLE);
                stateTv.setText("Loading installed apps...");
                return;
            }
            String q = searchInput.getText() != null
                    ? searchInput.getText().toString().trim().toLowerCase(Locale.ROOT) : "";
            visibleApps.clear();
            for (PickerEntry e : allApps) {
                if (q.isEmpty() || e.labelLower.contains(q) || e.pkgLower.contains(q)) {
                    visibleApps.add(e);
                }
            }
            adapter.notifyDataSetChanged();
            if (visibleApps.isEmpty()) {
                listView.setVisibility(View.GONE);
                stateTv.setVisibility(View.VISIBLE);
                stateTv.setText(allApps.isEmpty()
                        ? "No eligible user apps installed on this device."
                        : "No apps match \"" + q + "\".");
            } else {
                stateTv.setVisibility(View.GONE);
                listView.setVisibility(View.VISIBLE);
            }
        };

        overflowMenu.addView(makeMenuRow(ctx, pal, AlwaysStrongMd3.IC_CHECK, "Select all visible", () -> {
            for (PickerEntry e : allApps) selected.add(e.pkg);
            overflowMenu.setVisibility(View.GONE);
            updateChrome.run();
            renderRef[0].run();
        }));
        overflowMenu.addView(AlwaysStrongMd3.makeDivider(ctx, pal, 46, 0));
        overflowMenu.addView(makeMenuRow(ctx, pal, AlwaysStrongMd3.IC_CLOSE, "Clear all", () -> {
            selected.clear();
            overflowMenu.setVisibility(View.GONE);
            updateChrome.run();
            renderRef[0].run();
        }));

        searchInput.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                renderRef[0].run();
            }
            @Override public void afterTextChanged(Editable s) {}
        });

        View kebab = AlwaysStrongMd3.makeIconButton(ctx, AlwaysStrongMd3.IC_MORE, pal.ink,
                "More options", pal, v -> overflowMenu.setVisibility(
                        overflowMenu.getVisibility() == View.VISIBLE ? View.GONE : View.VISIBLE));

        final Dialog d = AlwaysStrongMd3.createMd3Dialog(ctx, pal, title, null,
                new View[]{kebab}, body, true);
        dlgRef[0] = d;
        final AtomicBoolean dismissed = new AtomicBoolean(false);
        d.setOnDismissListener(x -> dismissed.set(true));
        renderRef[0].run();
        d.show();

        final PackageManager pm = ctx.getPackageManager();
        final Handler main = new Handler(Looper.getMainLooper());
        new Thread(() -> {
            List<ApplicationInfo> installed = pm.getInstalledApplications(0);
            List<PickerEntry> loaded = new ArrayList<>();
            for (ApplicationInfo ai : installed) {
                if (dismissed.get()) return;
                if (ai.packageName == null) continue;
                if ("android".equals(ai.packageName) || "com.android.settings".equals(ai.packageName)) {
                    continue;
                }
                boolean isSys = (ai.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
                if (!isSys || selected.contains(ai.packageName)
                        || (includeSystemNonCore && ai.uid >= 10000)) {
                    CharSequence lcs = pm.getApplicationLabel(ai);
                    String lbl = lcs != null ? lcs.toString() : ai.packageName;
                    Drawable ic;
                    try {
                        ic = pm.getApplicationIcon(ai);
                    } catch (Throwable e) {
                        ic = pm.getDefaultActivityIcon();
                    }
                    loaded.add(new PickerEntry(lbl, ai.packageName, ic));
                }
            }
            Collections.sort(loaded, (a, b) -> {
                boolean as = selected.contains(a.pkg);
                boolean bs = selected.contains(b.pkg);
                if (as != bs) return as ? -1 : 1;
                int c = a.label.compareToIgnoreCase(b.label);
                return c != 0 ? c : a.pkg.compareToIgnoreCase(b.pkg);
            });
            main.post(() -> {
                if (dismissed.get() || !d.isShowing()) return;
                allApps.clear();
                allApps.addAll(loaded);
                loading.set(false);
                renderRef[0].run();
            });
        }, "RomStealthMd3Picker").start();
    }

    // ---- Shared Row Builders ----

    private static LinearLayout makeSwitchRow(Context ctx, AlwaysStrongMd3.Palette pal,
            int iconId, int[] gradColors, String title, String subtitle,
            AlwaysStrongMd3.Md3Switch[] swOut,
            AlwaysStrongMd3.Md3Switch.OnCheckedListener listener) {
        LinearLayout row = new LinearLayout(ctx);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinimumHeight(AlwaysStrongMd3.dp(ctx, 62));
        row.setPadding(AlwaysStrongMd3.dp(ctx, 18), AlwaysStrongMd3.dp(ctx, 11),
                AlwaysStrongMd3.dp(ctx, 16), AlwaysStrongMd3.dp(ctx, 11));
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

    private static LinearLayout makeNavRow(Context ctx, AlwaysStrongMd3.Palette pal,
            int iconId, int[] gradColors, String title, String subtitle,
            TextView[] subOut, final Runnable onClick) {
        LinearLayout row = new LinearLayout(ctx);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinimumHeight(AlwaysStrongMd3.dp(ctx, 62));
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
        col.addView(t);

        TextView s = new TextView(ctx);
        s.setText(subtitle);
        s.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        s.setTextColor(pal.sub);
        s.setPadding(0, AlwaysStrongMd3.dp(ctx, 2), AlwaysStrongMd3.dp(ctx, 8), 0);
        col.addView(s);
        if (subOut != null) subOut[0] = s;
        row.addView(col, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        ImageView chev = new ImageView(ctx);
        chev.setImageDrawable(new AlwaysStrongMd3.GlyphDrawable(
                AlwaysStrongMd3.IC_CHEV_RIGHT, pal.faint, 2.0f));
        row.addView(chev, new LinearLayout.LayoutParams(
                AlwaysStrongMd3.dp(ctx, 20), AlwaysStrongMd3.dp(ctx, 20)));

        row.setOnClickListener(v -> onClick.run());
        return row;
    }

    private static LinearLayout makeMenuRow(Context ctx, AlwaysStrongMd3.Palette pal,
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
}
