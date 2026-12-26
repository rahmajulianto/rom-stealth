#!/usr/bin/env python3
"""
Launcher3 integration for ROM Stealth:
Intercepts Home/App Drawer icon taps for apps enrolled in Settings.Secure
`rom_stealth_prompt_apps` and opens ProfileQuickSwitchActivity so users can
switch profiles or create a new profile before launching the target app.
"""

from pathlib import Path
from typing import List

from tools_common import (
    AospEnvironment,
    PatchResult,
    apply_anchor_variants,
    audit_marker,
)


def _find_launcher_java(aosp_root: Path) -> Path:
    for rel in [
        "packages/apps/Launcher3/src/com/android/launcher3/Launcher.java",
        "packages/apps/Trebuchet/src/com/android/launcher3/Launcher.java",
    ]:
        p = aosp_root / rel
        if p.is_file():
            return p
    return aosp_root / "packages/apps/Launcher3/src/com/android/launcher3/Launcher.java"


def apply_launcher(env: AospEnvironment, dry_run: bool = False) -> List[PatchResult]:
    lj = _find_launcher_java(env.aosp_root)
    if not lj.is_file():
        return [PatchResult("launcher", str(lj), "SKIPPED", "Launcher3 source not present in tree")]

    hook = (
        "        // ROM Stealth: Quick Profile Switcher on Home/App Drawer tap\n"
        "        if (intent != null && Intent.ACTION_MAIN.equals(intent.getAction()) &&\n"
        "                !intent.getBooleanExtra(\"rom_stealth_direct_launch\", false)) {\n"
        "            String targetPkg = (intent.getComponent() != null)\n"
        "                    ? intent.getComponent().getPackageName() : intent.getPackage();\n"
        "            if (targetPkg != null && !\"com.android.stealthprofiles\".equals(targetPkg)) {\n"
        "                String promptCsv = android.provider.Settings.Secure.getString(\n"
        "                        getContentResolver(), \"rom_stealth_prompt_apps\");\n"
        "                if (promptCsv != null && (\",\" + promptCsv + \",\").contains(\",\" + targetPkg + \",\")) {\n"
        "                    Intent qs = new Intent();\n"
        "                    qs.setClassName(\"com.android.stealthprofiles\",\n"
        "                            \"com.android.stealthprofiles.ProfileQuickSwitchActivity\");\n"
        "                    qs.putExtra(\"pkg\", targetPkg);\n"
        "                    qs.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);\n"
        "                    try {\n"
        "                        startActivity(qs);\n"
        "                        return true;\n"
        "                    } catch (Throwable ignored) {}\n"
        "                }\n"
        "            }\n"
        "        }\n\n"
        "        boolean success = super.startActivitySafely(v, intent, item, sourceContainer);"
    )
    return [
        apply_anchor_variants(
            lj,
            "launcher.quick_profile_switch",
            "rom_stealth_prompt_apps",
            [
                (
                    "launcher3-a10..13-startActivitySafely",
                    "        boolean success = super.startActivitySafely(v, intent, item, sourceContainer);",
                    hook,
                ),
            ],
            dry_run=dry_run,
        )
    ]


def audit_launcher(env: AospEnvironment) -> List[PatchResult]:
    lj = _find_launcher_java(env.aosp_root)
    if not lj.is_file():
        return []
    return [
        audit_marker(lj, "launcher.quick_profile_switch", "rom_stealth_prompt_apps"),
    ]
