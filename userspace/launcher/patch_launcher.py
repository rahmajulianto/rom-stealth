#!/usr/bin/env python3
"""
Launcher3 integration for ROM Stealth:
Adds native long-press SystemShortcut entries ("Switch Profile" and "Stealth")
into Launcher3's app icon popup menu (ShadeShortcutFactory / SystemShortcutFactory)
for all user-installed and enrolled apps, without hijacking normal single taps.
"""

from pathlib import Path
from typing import List

from tools_common import (
    AospEnvironment,
    PatchResult,
    apply_anchor_variants,
    audit_marker,
)


def _find_shortcut_factory(aosp_root: Path) -> Path:
    for rel in [
        "packages/apps/Launcher3/src/com/android/launcher3/customization/ShadeShortcutFactory.java",
        "packages/apps/Launcher3/src/com/android/launcher3/popup/SystemShortcutFactory.java",
        "packages/apps/Trebuchet/src/com/android/launcher3/popup/SystemShortcutFactory.java",
    ]:
        p = aosp_root / rel
        if p.is_file():
            return p
    return aosp_root / "packages/apps/Launcher3/src/com/android/launcher3/customization/ShadeShortcutFactory.java"


SHORTCUT_CLASSES = """
    private static boolean isStealthEligible(Context ctx, ItemInfo itemInfo) {
        if (itemInfo == null || itemInfo.getTargetComponent() == null) return false;
        String pkg = itemInfo.getTargetComponent().getPackageName();
        if (pkg == null || "com.android.stealthprofiles".equals(pkg)
                || ctx.getPackageName().equals(pkg)) {
            return false;
        }
        String enrolled = android.provider.Settings.Secure.getString(
                ctx.getContentResolver(), "rom_stealth_prompt_apps");
        if (enrolled != null && ("," + enrolled + ",").contains("," + pkg + ",")) {
            return true;
        }
        try {
            android.content.pm.ApplicationInfo ai = ctx.getPackageManager().getApplicationInfo(pkg, 0);
            return (ai.flags & android.content.pm.ApplicationInfo.FLAG_SYSTEM) == 0;
        } catch (Throwable ignored) {
            return false;
        }
    }

    public static class StealthSwitchShortcut extends SystemShortcut<Launcher> {
        public StealthSwitchShortcut() {
            super(R.drawable.ic_corp, R.string.app_info_drop_target_label);
        }

        @Override
        public void setIconAndLabelFor(View iconView, android.widget.TextView labelView) {
            iconView.setBackgroundResource(R.drawable.ic_corp);
            labelView.setText("Switch Profile");
        }

        @Override
        public void setIconAndContentDescriptionFor(android.widget.ImageView view) {
            view.setImageResource(R.drawable.ic_corp);
            view.setContentDescription("Switch Profile");
        }

        @Override
        public View.OnClickListener getOnClickListener(Launcher launcher, ItemInfo itemInfo) {
            if (!isStealthEligible(launcher, itemInfo)) return null;
            final String pkg = itemInfo.getTargetComponent().getPackageName();
            return (view) -> {
                dismissTaskMenuView(launcher);
                android.content.Intent i = new android.content.Intent();
                i.setClassName("com.android.stealthprofiles",
                        "com.android.stealthprofiles.ProfileQuickSwitchActivity");
                i.putExtra("pkg", pkg);
                i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK
                        | android.content.Intent.FLAG_ACTIVITY_CLEAR_TOP);
                try {
                    launcher.startActivity(i);
                } catch (Throwable ignored) {}
            };
        }
    }

    public static class StealthManageShortcut extends SystemShortcut<Launcher> {
        public StealthManageShortcut() {
            super(R.drawable.ic_protected_locked, R.string.app_info_drop_target_label);
        }

        @Override
        public void setIconAndLabelFor(View iconView, android.widget.TextView labelView) {
            iconView.setBackgroundResource(R.drawable.ic_protected_locked);
            labelView.setText("Stealth");
        }

        @Override
        public void setIconAndContentDescriptionFor(android.widget.ImageView view) {
            view.setImageResource(R.drawable.ic_protected_locked);
            view.setContentDescription("Stealth");
        }

        @Override
        public View.OnClickListener getOnClickListener(Launcher launcher, ItemInfo itemInfo) {
            if (!isStealthEligible(launcher, itemInfo)) return null;
            final String pkg = itemInfo.getTargetComponent().getPackageName();
            return (view) -> {
                dismissTaskMenuView(launcher);
                android.content.Intent i = new android.content.Intent();
                i.setClassName("com.android.stealthprofiles",
                        "com.android.stealthprofiles.AppProfileDetailActivity");
                i.putExtra("pkg", pkg);
                try {
                    android.content.pm.PackageManager pm = launcher.getPackageManager();
                    android.content.pm.ApplicationInfo ai = pm.getApplicationInfo(pkg, 0);
                    i.putExtra("label", pm.getApplicationLabel(ai).toString());
                    i.putExtra("uid", ai.uid);
                } catch (Throwable ignored) {}
                i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK
                        | android.content.Intent.FLAG_ACTIVITY_CLEAR_TOP);
                try {
                    launcher.startActivity(i);
                } catch (Throwable ignored) {}
            };
        }
    }
"""


def apply_launcher(env: AospEnvironment, dry_run: bool = False) -> List[PatchResult]:
    sf = _find_shortcut_factory(env.aosp_root)
    if not sf.is_file():
        return [PatchResult("launcher", str(sf), "SKIPPED", "Launcher3 shortcut factory not present in tree")]

    res: List[PatchResult] = []
    res.append(apply_anchor_variants(
        sf,
        "launcher.longpress_stealth_shortcuts",
        "StealthSwitchShortcut",
        [
            (
                "shade-shortcut-factory",
                "        super(new BottomSheetShortcut(),\n"
                "                new SystemShortcut.Widgets(),\n"
                "                new SystemShortcut.Install(),\n"
                "                new SystemShortcut.Uninstall(),\n"
                "                new SystemShortcut.DismissPrediction());\n"
                "    }",
                "        super(new BottomSheetShortcut(),\n"
                "                new SystemShortcut.Widgets(),\n"
                "                new StealthSwitchShortcut(),\n"
                "                new StealthManageShortcut(),\n"
                "                new SystemShortcut.Install(),\n"
                "                new SystemShortcut.Uninstall(),\n"
                "                new SystemShortcut.DismissPrediction());\n"
                "    }\n" + SHORTCUT_CLASSES,
            ),
            (
                "aosp-system-shortcut-factory",
                "        this(new SystemShortcut.AppInfo(),\n"
                "                new SystemShortcut.Widgets(),\n"
                "                new SystemShortcut.Install(),\n"
                "                new SystemShortcut.Uninstall(),\n"
                "                new SystemShortcut.DismissPrediction());\n"
                "    }",
                "        this(new SystemShortcut.AppInfo(),\n"
                "                new SystemShortcut.Widgets(),\n"
                "                new StealthSwitchShortcut(),\n"
                "                new StealthManageShortcut(),\n"
                "                new SystemShortcut.Install(),\n"
                "                new SystemShortcut.Uninstall(),\n"
                "                new SystemShortcut.DismissPrediction());\n"
                "    }\n" + SHORTCUT_CLASSES,
            ),
        ],
        dry_run=dry_run,
    ))
    return res


def audit_launcher(env: AospEnvironment) -> List[PatchResult]:
    sf = _find_shortcut_factory(env.aosp_root)
    if not sf.is_file():
        return []
    return [
        audit_marker(sf, "launcher.longpress_stealth_shortcuts", "StealthSwitchShortcut"),
    ]
