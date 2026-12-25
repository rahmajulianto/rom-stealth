#!/usr/bin/env python3
"""
Installs the Material You Olive-Sage (Light & Dark) ROM Stealth Hub (RomStealthFragment)
and bottom-sheet searchable app picker modal into packages/apps/Settings, and wires
Settings$RomStealthActivity in Settings.java, AndroidManifest.xml, and SettingsGateway.java.
"""

from pathlib import Path
from typing import List

from tools_common import (
    AospEnvironment,
    PatchResult,
    REPO_ROOT,
    apply_anchor_variants,
    audit_marker,
    copy_file_idempotent,
)


UI_SRC = REPO_ROOT / "userspace/settings_ui"


def apply_settings_ui(env: AospEnvironment, dry_run: bool = False) -> List[PatchResult]:
    if not env.settings_dir or not env.settings_dir.is_dir():
        return [PatchResult("settings_ui", "packages/apps/Settings", "MISSING", "Settings app directory not found")]
    sdir = env.settings_dir
    res: List[PatchResult] = []

    # 1. Copy all standalone ROM Stealth Java, layout, drawable, color, string, xml files
    for f in sorted(UI_SRC.rglob("*")):
        if not f.is_file() or f.name == "patch_settings.py":
            continue
        if "__pycache__" in f.parts or f.suffix in (".pyc", ".pyo", ".py"):
            continue
        rel = f.relative_to(UI_SRC)
        res.append(copy_file_idempotent(f, sdir / rel, f"settings_ui.{rel.name}", dry_run=dry_run))

    # 2. Register Settings$RomStealthActivity in Settings.java
    s_java = sdir / "src/com/android/settings/Settings.java"
    res.append(apply_anchor_variants(
        s_java,
        "settings_ui.Settings.java",
        "class RomStealthActivity",
        [
            (
                "after-MaintainerInfoActivity",
                "    public static class MaintainerInfoActivity extends SettingsActivity { /* empty */ }",
                "    public static class MaintainerInfoActivity extends SettingsActivity { /* empty */ }\n    public static class RomStealthActivity extends SettingsActivity { /* empty */ }",
            ),
            (
                "after-SecurityDashboardActivity",
                "    public static class SecurityDashboardActivity extends SettingsActivity { /* empty */ }",
                "    public static class SecurityDashboardActivity extends SettingsActivity { /* empty */ }\n    public static class RomStealthActivity extends SettingsActivity { /* empty */ }",
            ),
            (
                "after-MyDeviceInfoActivity",
                "    public static class MyDeviceInfoActivity extends SettingsActivity { /* empty */ }",
                "    public static class MyDeviceInfoActivity extends SettingsActivity { /* empty */ }\n    public static class RomStealthActivity extends SettingsActivity { /* empty */ }",
            ),
        ],
        dry_run=dry_run,
    ))

    # 3. Register activity in AndroidManifest.xml
    manifest = sdir / "AndroidManifest.xml"
    activity_xml = """        <activity android:name=".Settings$RomStealthActivity"
                  android:label="@string/rom_stealth_title"
                  android:exported="true">
            <meta-data android:name="com.android.settings.FRAGMENT_CLASS"
                       android:value="com.android.settings.stealth.RomStealthFragment" />
        </activity>"""
    res.append(apply_anchor_variants(
        manifest,
        "settings_ui.AndroidManifest.xml",
        ".Settings$RomStealthActivity",
        [
            (
                "before-closing-application",
                "    </application>",
                activity_xml + "\n    </application>",
            ),
            (
                "before-closing-application-0indent",
                "</application>",
                activity_xml + "\n</application>",
            ),
        ],
        dry_run=dry_run,
    ))

    # 4. Register RomStealthFragment in SettingsGateway.java
    gw = sdir / "src/com/android/settings/core/gateway/SettingsGateway.java"
    res.append(apply_anchor_variants(
        gw,
        "settings_ui.SettingsGateway.import",
        "import com.android.settings.stealth.RomStealthFragment;",
        [
            (
                "after-package",
                "package com.android.settings.core.gateway;",
                "package com.android.settings.core.gateway;\n\nimport com.android.settings.stealth.RomStealthFragment;",
            ),
        ],
        dry_run=dry_run,
    ))
    res.append(apply_anchor_variants(
        gw,
        "settings_ui.SettingsGateway.entry",
        "RomStealthFragment.class.getName()",
        [
            (
                "in-ENTRY_FRAGMENTS",
                "    public static final String[] ENTRY_FRAGMENTS = {",
                "    public static final String[] ENTRY_FRAGMENTS = {\n            RomStealthFragment.class.getName(),",
            ),
        ],
        dry_run=dry_run,
    ))

    return res


def audit_settings_ui(env: AospEnvironment) -> List[PatchResult]:
    if not env.settings_dir or not env.settings_dir.is_dir():
        return [PatchResult("settings_ui", "packages/apps/Settings", "MISSING", "Not found")]
    sdir = env.settings_dir
    return [
        audit_marker(sdir / "src/com/android/settings/stealth/RomStealthFragment.java", "settings_ui.fragment", "nad_stealth_app_picker_dialog"),
        audit_marker(sdir / "res/layout/nad_stealth_app_picker_dialog.xml", "settings_ui.modal", "stealth_dialog_search"),
        audit_marker(sdir / "res/values-night/rom_stealth_colors.xml", "settings_ui.dark_colors", "stealth_sheet_bg"),
        audit_marker(sdir / "src/com/android/settings/Settings.java", "settings_ui.activity", "RomStealthActivity"),
        audit_marker(sdir / "AndroidManifest.xml", "settings_ui.manifest", "RomStealthActivity"),
        audit_marker(sdir / "src/com/android/settings/core/gateway/SettingsGateway.java", "settings_ui.gateway", "RomStealthFragment"),
    ]
