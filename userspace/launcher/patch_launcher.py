#!/usr/bin/env python3
"""
Launcher3 integration for ROM Stealth:
Adds a single native long-press SystemShortcut ("Stealth") into Launcher3's
app icon popup menu (ShadeShortcutFactory / SystemShortcutFactory) ONLY for
apps already enrolled/protected inside ROM Stealth (read from Launcher3's
private .stealth_enrolled file synced by sys_cfg_ctl).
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
    private static boolean isStealthEnrolled(Context ctx, ItemInfo itemInfo) {
        if (itemInfo == null || itemInfo.getTargetComponent() == null) return false;
        String pkg = itemInfo.getTargetComponent().getPackageName();
        if (pkg == null || "com.android.stealthprofiles".equals(pkg)
                || ctx.getPackageName().equals(pkg)) {
            return false;
        }
        java.io.File f = new java.io.File(ctx.getFilesDir(), ".stealth_enrolled");
        if (!f.isFile() || !f.canRead()) return false;
        try (java.io.BufferedReader br = new java.io.BufferedReader(new java.io.FileReader(f))) {
            String line;
            while ((line = br.readLine()) != null) {
                if (pkg.equals(line.trim())) return true;
            }
        } catch (Throwable ignored) {}
        return false;
    }

    public static class StealthShortcut extends SystemShortcut<Launcher> {
        public StealthShortcut() {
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
            if (!isStealthEnrolled(launcher, itemInfo)) return null;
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
"""


def apply_launcher(env: AospEnvironment, dry_run: bool = False) -> List[PatchResult]:
    sf = _find_shortcut_factory(env.aosp_root)
    if not sf.is_file():
        return [PatchResult("launcher", str(sf), "SKIPPED", "Launcher3 shortcut factory not present in tree")]

    res: List[PatchResult] = []
    res.append(apply_anchor_variants(
        sf,
        "launcher.longpress_stealth_shortcut",
        "StealthShortcut",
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
                "                new StealthShortcut(),\n"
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
                "                new StealthShortcut(),\n"
                "                new SystemShortcut.Install(),\n"
                "                new SystemShortcut.Uninstall(),\n"
                "                new SystemShortcut.DismissPrediction());\n"
                "    }\n" + SHORTCUT_CLASSES,
            ),
        ],
        dry_run=dry_run,
    ))
    # Fix upstream Launcher3 NPE in SystemShortcut.Uninstall on pinned shortcuts (null targetComponent)
    ss = env.aosp_root / "packages/apps/Launcher3/src/com/android/launcher3/popup/SystemShortcut.java"
    if ss.is_file():
        res.append(apply_anchor_variants(
            ss,
            "launcher.uninstall_null_guard",
            "if (itemInfo == null || itemInfo.getTargetComponent() == null) return null;",
            [
                (
                    "launcher3-uninstall-null-check",
                    "            // Get application information.\n"
                    "            String packageName = itemInfo.getTargetComponent().getPackageName();",
                    "            // Get application information.\n"
                    "            if (itemInfo == null || itemInfo.getTargetComponent() == null) return null;\n"
                    "            String packageName = itemInfo.getTargetComponent().getPackageName();",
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
        audit_marker(sf, "launcher.longpress_stealth_shortcut", "StealthShortcut"),
    ]
