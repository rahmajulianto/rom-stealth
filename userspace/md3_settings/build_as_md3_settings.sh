#!/usr/bin/env bash
set -eo pipefail
export BASH_ENV=/dev/null
export JAVA_TOOL_OPTIONS=""

NAD=/serverhive4/labubuwashere/nad10
WORK=~/v38_repack/smali_work
OUT_APK=~/v38_repack/Settings_patched_native.apk

D8=$NAD/out/soong/host/linux-x86/bin/d8
ZIPALIGN=$NAD/out/host/linux-x86/bin/zipalign
JAVAC=$NAD/prebuilts/jdk/jdk9/linux-x86/bin/javac
JAVA9=$NAD/prebuilts/jdk/jdk9/linux-x86/bin/java
HOST_LIB=$NAD/out/host/linux-x86/lib64
SIGNAPK=$NAD/out/host/linux-x86/framework/signapk.jar
SMALI_JAR=$NAD/prebuilts/tools-extras/common/smali/smali.jar
BAKSMALI_JAR=$NAD/prebuilts/tools-extras/common/smali/baksmali.jar
FW_JAR=$NAD/out/target/common/obj/JAVA_LIBRARIES/framework_intermediates/classes-header.jar
PREF_JAR=$NAD/out/soong/.intermediates/prebuilts/sdk/current/androidx/androidx.preference_preference/android_common/turbine-combined/androidx.preference_preference.jar
ANDROID_JAR=$NAD/prebuilts/sdk/29/public/android.jar
PLAT_PEM=$NAD/vendor/nusantara/signing/keys/platform.x509.pem
PLAT_PK8=$NAD/vendor/nusantara/signing/keys/platform.pk8

rm -rf "$WORK/ctrl_classes" "$WORK/ctrl_dex" "$WORK/smali_out" "$WORK/classes.dex" "$WORK/classes_patched.dex" "$WORK/Settings_work.apk" "$WORK/Settings_aligned.apk" "$OUT_APK"
mkdir -p "$WORK/ctrl_classes" "$WORK/ctrl_dex"

# 1. Compile AlwaysStrongMd3.java, AlwaysStrongData.java, AlwaysStrongPrefsController.java, RomStealthUiController.java -> classes2.dex
"$JAVAC" -source 1.8 -target 1.8 \
    -classpath "$PREF_JAR:$FW_JAR:$ANDROID_JAR" \
    -d "$WORK/ctrl_classes" \
    "$WORK/ctrl_src/com/android/settings/stealth/AlwaysStrongMd3.java" \
    "$WORK/ctrl_src/com/android/settings/stealth/AlwaysStrongData.java" \
    "$WORK/ctrl_src/com/android/settings/stealth/AlwaysStrongPrefsController.java" \
    "$WORK/ctrl_src/com/android/settings/stealth/RomStealthUiController.java" \
    "$WORK/ctrl_src/com/android/settings/stealth/SettingsUiPolish.java"

"$D8" --min-api 29 \
    --lib "$FW_JAR" --lib "$PREF_JAR" --lib "$ANDROID_JAR" \
    --output "$WORK/ctrl_dex" \
    $(find "$WORK/ctrl_classes" -name "*.class")
mv "$WORK/ctrl_dex/classes.dex" "$WORK/ctrl_dex/classes2.dex"

# 2. Baksmali orig Settings.apk classes.dex, patch 2 lines in RomStealthFragment.smali, reassemble
cd "$WORK"
unzip -oq ~/v38_repack/orig_settings/Settings.apk classes.dex
"$JAVA9" -Xmx1536m -jar "$BAKSMALI_JAR" d classes.dex -o smali_out

python3 - << 'PY'
from pathlib import Path
f = Path("smali_out/com/android/settings/stealth/RomStealthFragment.smali")
t = f.read_text()

old_oncreate = """    invoke-direct {p0}, Lcom/android/settings/stealth/RomStealthFragment;->bindAutoAdbSwitch()V

    .line 123
    invoke-direct {p0}, Lcom/android/settings/stealth/RomStealthFragment;->refreshSummaries()V"""
new_oncreate = """    invoke-direct {p0}, Lcom/android/settings/stealth/RomStealthFragment;->bindAutoAdbSwitch()V

    invoke-static {p0}, Lcom/android/settings/stealth/AlwaysStrongPrefsController;->attach(Landroidx/preference/PreferenceFragmentCompat;)V

    .line 123
    invoke-direct {p0}, Lcom/android/settings/stealth/RomStealthFragment;->refreshSummaries()V"""
assert old_oncreate in t, "onCreate hook anchor missing"
t = t.replace(old_oncreate, new_oncreate, 1)

old_refresh = """    if-nez v0, :cond_7

    return-void

    :cond_7"""
new_refresh = """    if-nez v0, :cond_7

    return-void

    :cond_7
    invoke-static {p0}, Lcom/android/settings/stealth/AlwaysStrongPrefsController;->refresh(Landroidx/preference/PreferenceFragmentCompat;)V

    invoke-static {p0}, Lcom/android/settings/stealth/RomStealthUiController;->refresh(Landroidx/preference/PreferenceFragmentCompat;)V"""
assert old_refresh in t, "refreshSummaries hook anchor missing"
t = t.replace(old_refresh, new_refresh, 1)

# Append Christmas MD3 onCreateView + onDestroyView overrides on RomStealthFragment
overrides = """
.method public onCreateView(Landroid/view/LayoutInflater;Landroid/view/ViewGroup;Landroid/os/Bundle;)Landroid/view/View;
    .locals 1

    invoke-super {p0, p1, p2, p3}, Lcom/android/settings/SettingsPreferenceFragment;->onCreateView(Landroid/view/LayoutInflater;Landroid/view/ViewGroup;Landroid/os/Bundle;)Landroid/view/View;

    move-result-object v0

    invoke-static {p0, v0}, Lcom/android/settings/stealth/RomStealthUiController;->wrapView(Landroidx/preference/PreferenceFragmentCompat;Landroid/view/View;)Landroid/view/View;

    move-result-object v0

    return-object v0
.end method

.method public onDestroyView()V
    .locals 0

    invoke-static {p0}, Lcom/android/settings/stealth/RomStealthUiController;->onDestroyView(Landroidx/preference/PreferenceFragmentCompat;)V

    invoke-super {p0}, Landroidx/preference/PreferenceFragmentCompat;->onDestroyView()V

    return-void
.end method
"""
t = t.rstrip() + "\n" + overrides
f.write_text(t)
# Hook SettingsHomepageActivity.onCreate -> SettingsUiPolish.applyHomepage(this)
hp = Path("smali_out/com/android/settings/homepage/SettingsHomepageActivity.smali")
ht = hp.read_text()
hp_anchor = "    invoke-virtual {p0, p1}, Landroid/app/Activity;->setContentView(I)V"
assert hp_anchor in ht, "SettingsHomepageActivity anchor missing"
ht = ht.replace(
    hp_anchor,
    hp_anchor + "\n\n    invoke-static {p0}, Lcom/android/settings/stealth/SettingsUiPolish;->applyHomepage(Landroid/app/Activity;)V",
    1,
)
hp.write_text(ht)

# Hook SettingsBaseActivity.onCreate right at :catch_cb (p0 is still Activity, right after setStatusBarColor!)
sb = Path("smali_out/com/android/settings/core/SettingsBaseActivity.smali")
st = sb.read_text()
sb_anchor = "    :catch_cb\n    const p1, 0x7f0a030a"
assert sb_anchor in st, "SettingsBaseActivity :catch_cb anchor missing"
st = st.replace(
    sb_anchor,
    "    :catch_cb\n    invoke-static {p0}, Lcom/android/settings/stealth/SettingsUiPolish;->applySubpage(Landroid/app/Activity;)V\n\n    const p1, 0x7f0a030a",
    1,
)
sb.write_text(st)

# Hook NadAboutHeaderPreference.onBindViewHolder -> SettingsUiPolish.polishAboutHeader(holder)
ab = Path("smali_out/com/android/settings/deviceinfo/aboutphone/NadAboutHeaderPreference.smali")
at = ab.read_text()
ab_anchor = "    invoke-super {p0, p1}, Landroidx/preference/Preference;->onBindViewHolder(Landroidx/preference/PreferenceViewHolder;)V"
assert ab_anchor in at, "NadAboutHeaderPreference anchor missing"
at = at.replace(
    ab_anchor,
    ab_anchor + "\n\n    invoke-static {p1}, Lcom/android/settings/stealth/SettingsUiPolish;->polishAboutHeader(Landroidx/preference/PreferenceViewHolder;)V",
    1,
)
ab.write_text(at)

print("SMALI_HOOK_OK")
PY

"$JAVA9" -Xmx1536m -jar "$SMALI_JAR" a smali_out -o "$WORK/classes_patched.dex"

# 3. Repack orig Settings.apk preserving resources.arsc & all v38 nad121/Christmas assets bit-for-bit
cp -p ~/v38_repack/orig_settings/Settings.apk "$WORK/Settings_work.apk"
zip -qd "$WORK/Settings_work.apk" "META-INF/*" "classes.dex"
cp "$WORK/classes_patched.dex" "$WORK/ctrl_dex/classes.dex"
(cd "$WORK/ctrl_dex" && zip -q "$WORK/Settings_work.apk" classes.dex classes2.dex)

"$ZIPALIGN" -f -p 4 "$WORK/Settings_work.apk" "$WORK/Settings_aligned.apk"
"$JAVA9" -Xmx1536m -Djava.library.path="$HOST_LIB" \
    -jar "$SIGNAPK" -a 4 "$PLAT_PEM" "$PLAT_PK8" \
    "$WORK/Settings_aligned.apk" "$OUT_APK"

"$ZIPALIGN" -c 4 "$OUT_APK"
ls -lh "$OUT_APK"
echo "BUILD_AS_MD3_SETTINGS_OK"
