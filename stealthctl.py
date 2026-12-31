#!/usr/bin/env python3
"""
stealthctl.py — Modular, version-adaptive ROM Stealth orchestrator.

Commands:
  probe <aosp_root> [--kernel-dir PATH]
      Inspect an AOSP/ROM source tree and detect Android SDK, kernel version,
      Bionic/Init/ServiceManager/PMS/Settings layout, and ro.build.selinux leaks.

  apply <aosp_root> [--profile full|kernel-only|userspace-only|no-ui|duck-zero]
                    [--only mod1,mod2] [--skip mod1] [--kernel-dir PATH] [--dry-run]
      Idempotently install and patch ROM Stealth modules into any AOSP tree.

  audit <aosp_root> [--kernel-dir PATH] [--json]
      Verify every ROM Stealth hook and installed component across the ROM tree.

  parse-duck <report.txt> [--json]
      Parse a Duck Detector exported .txt report and classify hardware vs software findings.

  verify-device [--serial ID]
      Run live ADB health, stock-identity, SELinux, daemon, and rootfs checks on a device.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools_common import (
    AospEnvironment,
    PatchResult,
    audit_marker,
    copy_file_idempotent,
    detect_aosp_env,
)
from kernel.hooks.kernel_patcher import apply_kernel, audit_kernel
from userspace.bionic.patch_bionic import apply_bionic, audit_bionic
from userspace.init.patch_init import apply_init, audit_init
from userspace.servicemanager.patch_servicemanager import apply_servicemanager, audit_servicemanager
from userspace.framework.patch_framework import apply_framework, audit_framework
from userspace.services.patch_services import apply_services, audit_services
from userspace.settings_ui.patch_settings import apply_settings_ui, audit_settings_ui
from userspace.launcher.patch_launcher import apply_launcher, audit_launcher
from userspace.sepolicy.patch_sepolicy import apply_sepolicy, audit_sepolicy


def apply_native(env: AospEnvironment, dry_run: bool = False) -> List[PatchResult]:
    src_dir = REPO_ROOT / "native"
    dst_dir = env.aosp_root / "external/stealth_native"
    res: List[PatchResult] = []
    for f in sorted(src_dir.iterdir()):
        if not f.is_file():
            continue
        is_exec = f.name in ("sys_cfg_ctl", "sys_cfg_sync")
        res.append(copy_file_idempotent(f, dst_dir / f.name, f"native.{f.name}", dry_run=dry_run, executable=is_exec))
    return res


def audit_native(env: AospEnvironment) -> List[PatchResult]:
    dst_dir = env.aosp_root / "external/stealth_native"
    res = [
        audit_marker(dst_dir / "libstealth_prop.c", "native.libstealth_prop", "is_hidden_oem_prop"),
        audit_marker(dst_dir / "libstealth_prop.c", "native.libstealth_prop.iso_storage", "g_isolate_storage"),
        audit_marker(dst_dir / "libstealth_prop.c", "native.libstealth_prop.clock", "hook_clock_gettime"),
        audit_marker(dst_dir / "sys_cfg_ctl", "native.sys_cfg_ctl.auto_detect", "detect_host_device"),
        audit_marker(dst_dir / "sys_cfg_ctl", "native.sys_cfg_ctl.rootless_store", 'STORE="/data/misc/stealth_profiles"'),
        audit_marker(dst_dir / "sys_cfg_ctl", "native.sys_cfg_ctl.keystore2", "keystore2_export_uid"),
        audit_marker(dst_dir / "sys_cfg_ctl", "native.sys_cfg_ctl.sprop_pregen", "write_sprop_file"),
        audit_marker(dst_dir / "sys_cfg_ctl", "native.sys_cfg_ctl.iso_storage", "iso_storage"),
        audit_marker(dst_dir / "sys_cfg_ctl", "native.sys_cfg_ctl.strict_al", "strict_al"),
        audit_marker(dst_dir / "sys_cfg_ctl", "native.sys_cfg_ctl.storage_gb", "STORAGE_GB="),
        audit_marker(dst_dir / "sys_cfg_ctl", "native.sys_cfg_ctl.install_time", "INSTALL_TIME="),
        audit_marker(dst_dir / "sys_cfg_ctl", "native.sys_cfg_ctl.live_ssaid", "rom_stealth_ssaid_"),
        audit_marker(dst_dir / "sys_cfg_ctl", "native.sys_cfg_ctl.selinux_ctx", "get_app_selinux_ctx"),
        audit_marker(dst_dir / "sys_cfg_ctl", "native.sys_cfg_ctl.gms_guard", "is_protected_google_pkg"),
        audit_marker(dst_dir / "Android.bp", "native.Android.bp", "libandroid_prop_compat"),
        audit_marker(dst_dir / "Android.bp", "native.Android.bp.privapp_xml", "privapp-permissions-stealth.xml"),
        audit_marker(dst_dir / "init.sys_cfg.rc", "native.init_rc.rootless", "seclabel u:r:sys_cfg_sync:s0"),
    ]
    return res


def apply_app(env: AospEnvironment, dry_run: bool = False) -> List[PatchResult]:
    src_dir = REPO_ROOT / "app/StealthProfiles"
    dst_dir = env.aosp_root / "packages/apps/StealthProfiles"
    res: List[PatchResult] = []
    for f in sorted(src_dir.rglob("*")):
        if not f.is_file():
            continue
        if "prebuilt" in f.parts or "__pycache__" in f.parts:
            continue
        rel = f.relative_to(src_dir)
        res.append(copy_file_idempotent(f, dst_dir / rel, f"app.{rel.name}", dry_run=dry_run))
    return res


def audit_app(env: AospEnvironment) -> List[PatchResult]:
    dst_dir = env.aosp_root / "packages/apps/StealthProfiles"
    src_detail = dst_dir / "src/com/android/stealthprofiles/AppProfileDetailActivity.java"
    if src_detail.is_file():
        return [
            audit_marker(src_detail, "app.StealthProfiles.source", "getHostHardwareLabel"),
            audit_marker(src_detail, "app.StealthProfiles.iso_storage", "STORAGE_ISOLATION"),
            audit_marker(src_detail, "app.StealthProfiles.strict_applist", "STRICT_APPLIST"),
            audit_marker(dst_dir / "Android.mk", "app.StealthProfiles.mk", "BUILD_PACKAGE"),
        ]
    apk = dst_dir / "StealthProfiles.apk"
    if apk.is_file():
        return [PatchResult("app.StealthProfiles", str(apk), "OK", f"Prebuilt installed ({apk.stat().st_size} bytes)")]
    return [PatchResult("app.StealthProfiles", str(dst_dir), "MISSING", "StealthProfiles source/APK not installed")]


MODULE_APPLIERS = {
    "kernel": apply_kernel,
    "bionic": apply_bionic,
    "init": apply_init,
    "servicemanager": apply_servicemanager,
    "framework": apply_framework,
    "services": apply_services,
    "settings_ui": apply_settings_ui,
    "launcher": apply_launcher,
    "sepolicy": apply_sepolicy,
    "native": apply_native,
    "app": apply_app,
}

MODULE_AUDITORS = {
    "kernel": audit_kernel,
    "bionic": audit_bionic,
    "init": audit_init,
    "servicemanager": audit_servicemanager,
    "framework": audit_framework,
    "services": audit_services,
    "settings_ui": audit_settings_ui,
    "launcher": audit_launcher,
    "sepolicy": audit_sepolicy,
    "native": audit_native,
    "app": audit_app,
}


def load_profiles() -> Dict[str, dict]:
    p = REPO_ROOT / "config/profiles.json"
    return json.loads(p.read_text(encoding="utf-8"))["profiles"]


def parse_duck_report(report_path: Path) -> Dict[str, object]:
    txt = report_path.read_text(encoding="utf-8", errors="replace")
    sections = txt.split("\n--------------------------------------------------------------------------------\n")
    cards: List[Dict[str, str]] = []
    seen = set()
    for sec in sections:
        lines = [ln.strip() for ln in sec.strip().splitlines() if ln.strip()]
        if not lines:
            continue
        m = re.match(r"^\[(✖ DANGER|▲ WARNING|ℹ INFO|✔ CLEAR)\]\s+(.+)$", lines[0])
        if not m:
            continue
        status_raw, card_name = m.group(1), m.group(2).strip()
        if card_name in seen:
            continue
        verdict = ""
        quick = ""
        for ln in lines[1:5]:
            if ln.startswith("Verdict"):
                verdict = ln.split(":", 1)[1].strip()
            elif ln.startswith("Quick Facts"):
                quick = ln.split(":", 1)[1].strip()
        if not verdict:
            continue  # Skip top-findings summary duplicate
        seen.add(card_name)
        status = status_raw.split()[-1]  # DANGER, WARNING, INFO, CLEAR
        cards.append({"card": card_name, "status": status, "verdict": verdict, "quick_facts": quick})

    sw_dangers = [c for c in cards if c["status"] == "DANGER" and c["card"] != "Bootloader"]
    hw_dangers = [c for c in cards if c["status"] == "DANGER" and c["card"] == "Bootloader"]
    warnings = [c for c in cards if c["status"] == "WARNING"]
    clears = [c for c in cards if c["status"] == "CLEAR"]
    infos = [c for c in cards if c["status"] == "INFO"]
    return {
        "total_cards": len(cards),
        "danger_total": len(sw_dangers) + len(hw_dangers),
        "danger_software": len(sw_dangers),
        "danger_hardware_tee": len(hw_dangers),
        "warning_total": len(warnings),
        "clear_total": len(clears),
        "info_total": len(infos),
        "software_clean": (len(sw_dangers) == 0 and len(warnings) == 0),
        "software_issues": sw_dangers + warnings,
        "cards": cards,
    }


def cmd_probe(args: argparse.Namespace) -> int:
    env = detect_aosp_env(args.aosp_root, args.kernel_dir)
    info = {
        "aosp_root": str(env.aosp_root),
        "android_sdk": env.android_sdk,
        "android_version": env.android_codename,
        "kernel_dir": str(env.kernel_dir) if env.kernel_dir else None,
        "kernel_version": env.kernel_ver_str(),
        "bionic_sysprop_cpp": str(env.bionic_sysprop_cpp) if env.bionic_sysprop_cpp else None,
        "init_prop_service_cpp": str(env.init_prop_service_cpp) if env.init_prop_service_cpp else None,
        "servicemanager": f"{env.servicemanager_kind} ({env.servicemanager_path})" if env.servicemanager_path else None,
        "pms_filter": f"{env.pms_kind} ({env.pms_filter_path})" if env.pms_filter_path else None,
        "settings_dir": str(env.settings_dir) if env.settings_dir else None,
        "settings_provider_java": str(env.settings_provider_java) if env.settings_provider_java else None,
        "vendor_ro_build_selinux_leaks": env.ro_build_selinux_hits,
    }
    if args.json:
        print(json.dumps(info, indent=2))
    else:
        print("=== ROM STEALTH ENVIRONMENT PROBE ===")
        for k, v in info.items():
            print(f"  {k:30s}: {v}")
        if env.ro_build_selinux_hits:
            print("  [WARN] Remove ro.build.selinux=1 from vendor makefiles listed above to avoid prop_area hole!")
    return 0


def cmd_apply(args: argparse.Namespace) -> int:
    env = detect_aosp_env(args.aosp_root, args.kernel_dir)
    profiles = load_profiles()
    if args.only:
        modules = [m.strip() for m in args.only.split(",") if m.strip()]
    else:
        if args.profile not in profiles:
            print(f"ERR: Unknown profile '{args.profile}'. Valid: {', '.join(profiles.keys())}", file=sys.stderr)
            return 2
        modules = list(profiles[args.profile]["modules"])
    if args.skip:
        skip_set = {m.strip() for m in args.skip.split(",") if m.strip()}
        modules = [m for m in modules if m not in skip_set]

    all_res: List[PatchResult] = []
    for mod in modules:
        fn = MODULE_APPLIERS.get(mod)
        if not fn:
            print(f"ERR: Unknown module '{mod}'", file=sys.stderr)
            return 2
        all_res.extend(fn(env, dry_run=args.dry_run))

    counts: Dict[str, int] = {}
    for r in all_res:
        counts[r.status] = counts.get(r.status, 0) + 1
        ref_note = f" | ref: {r.reference_patch}" if (r.status == "NEEDS_PORT" and r.reference_patch) else ""
        print(f"[{r.status:10s}] {r.component:38s} -> {r.detail}{ref_note}")

    print(f"\nSUMMARY ({'DRY-RUN' if args.dry_run else 'APPLY'}): " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    return 1 if counts.get("NEEDS_PORT", 0) or counts.get("MISSING", 0) else 0


def cmd_audit(args: argparse.Namespace) -> int:
    env = detect_aosp_env(args.aosp_root, args.kernel_dir)
    all_res: List[PatchResult] = []
    for mod, fn in MODULE_AUDITORS.items():
        all_res.extend(fn(env))
    if env.ro_build_selinux_hits:
        all_res.append(PatchResult(
            "vendor.no_ro_build_selinux",
            ", ".join(env.ro_build_selinux_hits),
            "FAIL",
            "Found ro.build.selinux=1 in vendor makefiles",
        ))
    else:
        all_res.append(PatchResult("vendor.no_ro_build_selinux", "vendor/", "OK", "No ro.build.selinux=1 found"))

    if args.json:
        print(json.dumps([r.__dict__ for r in all_res], indent=2))
    else:
        for r in all_res:
            print(f"[{r.status:7s}] {r.component:38s} {r.detail}")
    fails = [r for r in all_res if r.status in ("FAIL", "MISSING")]
    ok = len(all_res) - len(fails)
    print(f"\nAUDIT SUMMARY: {ok}/{len(all_res)} passed, {len(fails)} failed/missing")
    return 0 if not fails else 1


def cmd_parse_duck(args: argparse.Namespace) -> int:
    summary = parse_duck_report(Path(args.report))
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(
            f"Duck Detector Report: {summary['total_cards']} cards | "
            f"Danger={summary['danger_total']} (software={summary['danger_software']}, hw_tee={summary['danger_hardware_tee']}) | "
            f"Warning={summary['warning_total']} | Clear={summary['clear_total']} | Info={summary['info_total']}"
        )
        if summary["software_issues"]:
            print("Remaining software findings:")
            for c in summary["software_issues"]:
                print(f"  [{c['status']}] {c['card']}: {c['verdict']}")
        else:
            print("SOFTWARE VERDICT: 100% CLEAN (0 software Danger, 0 Warning)")
    return 0 if summary["software_clean"] else 1


def _adb(serial: Optional[str], shell_cmd: str) -> Tuple[int, str]:
    cmd = ["adb"]
    if serial:
        cmd.extend(["-s", serial])
    cmd.extend(["shell", shell_cmd])
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    return p.returncode, (p.stdout + p.stderr).strip()


def cmd_gen_otacerts(args: argparse.Namespace) -> int:
    import tempfile
    import zipfile
    signers = json.loads((REPO_ROOT / "config/oem_signers.json").read_text(encoding="utf-8"))["signers"]
    oem_key = args.oem.strip().lower()
    if oem_key in ("redmi", "poco"):
        oem_key = "xiaomi"
    elif oem_key == "honor":
        oem_key = "huawei"
    elif oem_key == "iqoo":
        oem_key = "vivo"
    dn = signers.get(oem_key, signers["google"])
    subj = f"/C={dn['C']}/ST={dn['ST']}/L={dn['L']}/O={dn['O']}/OU={dn['OU']}/CN={dn['CN']}"
    out_zip = Path(args.output)
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        key_p = Path(td) / "key.pem"
        crt_p = Path(td) / "releasekey.x509.pem"
        cmd = [
            "openssl", "req", "-x509", "-newkey", "ec",
            "-pkeyopt", "ec_paramgen_curve:prime256v1",
            "-nodes", "-days", "9125",
            "-subj", subj,
            "-keyout", str(key_p),
            "-out", str(crt_p),
        ]
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode != 0:
            print(f"ERR: openssl failed (rc={p.returncode}): {p.stderr.strip()}", file=sys.stderr)
            return 1
        with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(crt_p, arcname="releasekey.x509.pem")
    print(f"Generated OEM-coherent otacerts.zip ({subj}) -> {out_zip}")
    return 0


def cmd_verify_device(args: argparse.Namespace) -> int:
    checks = [
        ("boot_completed", "getprop sys.boot_completed", lambda o: o.strip() == "1"),
        ("selinux_enforcing", "getenforce", lambda o: o.strip() == "Enforcing"),
        ("stealth_daemon", "getprop init.svc.sys_cfg_sync", lambda o: o.strip() == "running"),
        ("no_ro_build_selinux", "getprop ro.build.selinux", lambda o: o.strip() == ""),
        ("bootloader_not_unknown", "getprop ro.bootloader", lambda o: o.strip() not in ("", "unknown")),
        ("stealth_profiles_apk", "pm path com.android.stealthprofiles", lambda o: "StealthProfiles" in o),
        ("rootfs_metadata_linkerconfig", "ls -d /metadata /linkerconfig", lambda o: "/metadata" in o and "/linkerconfig" in o),
        ("kernel_uname_clean", "uname -a", lambda o: not re.search(r"dirty|lineage|nad|nusantara|labubu|serverhive|eng\.", o, re.I)),
        (
            "zero_custom_rom_props",
            "getprop | grep -iE 'nad|nusantara|lineage|labubu|serverhive|unofficial|eol|dirty|eng\\.' || echo CLEAN",
            lambda o: o.strip() == "CLEAN",
        ),
    ]
    failed = 0
    for name, sh, pred in checks:
        rc, out = _adb(args.serial, sh)
        passed = (rc == 0 and pred(out))
        status = "PASS" if passed else "FAIL"
        if not passed:
            failed += 1
        print(f"[{status}] {name:30s} -> {out.splitlines()[0] if out else '(empty)'}")
    print(f"\nDEVICE VERIFY: {len(checks) - failed}/{len(checks)} checks passed")
    return 0 if failed == 0 else 1


def cmd_uptime(args: argparse.Namespace) -> int:
    if args.pkg:
        if not args.value:
            print("ERR: --pkg requires a value: off | random | <seconds>", file=sys.stderr)
            return 2
        rc, out = _adb(args.serial, f"su -c '/system/bin/sys_cfg_ctl set-uptime {args.pkg} {args.value}' 2>/dev/null || /system/bin/sys_cfg_ctl set-uptime {args.pkg} {args.value}")
        print(out)
        return rc
    if args.set_val is not None:
        val = args.set_val.strip()
        if val in ("off", "0"):
            mode, sec = "off", "0"
        elif val == "random":
            import random
            mode, sec = "random", str(random.randint(86400, 604800))
        elif val.isdigit() and int(val) < 315360000:
            mode, sec = "custom", val
        else:
            print(f"ERR: invalid uptime value '{val}' (use off | random | <seconds>)", file=sys.stderr)
            return 2
        sh = (
            f"settings put global rom_stealth_uptime_mode {mode} && "
            f"settings put global rom_stealth_uptime_offset_sec {sec} && "
            f"(setprop persist.sys.rom_stealth.uptime_off {sec} 2>/dev/null || true) && "
            f"echo GLOBAL_UPTIME_SET:{mode}:{sec}"
        )
        rc, out = _adb(args.serial, sh)
        print(out)
        return rc
    sh = (
        "echo mode=$(settings get global rom_stealth_uptime_mode) ; "
        "echo offset_sec=$(settings get global rom_stealth_uptime_offset_sec) ; "
        "echo prop=$(getprop persist.sys.rom_stealth.uptime_off) ; "
        "echo host_uptime=$(cat /proc/uptime)"
    )
    rc, out = _adb(args.serial, sh)
    print(out)
    return rc


def main() -> int:
    ap = argparse.ArgumentParser(description="ROM Stealth modular installer, auditor, and verifier")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_probe = sub.add_parser("probe", help="Inspect target AOSP tree and kernel version")
    p_probe.add_argument("aosp_root")
    p_probe.add_argument("--kernel-dir", default=None)
    p_probe.add_argument("--json", action="store_true")
    p_probe.set_defaults(func=cmd_probe)

    p_apply = sub.add_parser("apply", help="Apply ROM Stealth modules to an AOSP tree")
    p_apply.add_argument("aosp_root")
    p_apply.add_argument("--profile", default="full", help="Profile from config/profiles.json")
    p_apply.add_argument("--only", default=None, help="Comma-separated module list")
    p_apply.add_argument("--skip", default=None, help="Comma-separated modules to skip")
    p_apply.add_argument("--kernel-dir", default=None)
    p_apply.add_argument("--dry-run", action="store_true")
    p_apply.set_defaults(func=cmd_apply)

    p_audit = sub.add_parser("audit", help="Audit all ROM Stealth hooks in an AOSP tree")
    p_audit.add_argument("aosp_root")
    p_audit.add_argument("--kernel-dir", default=None)
    p_audit.add_argument("--json", action="store_true")
    p_audit.set_defaults(func=cmd_audit)

    p_duck = sub.add_parser("parse-duck", help="Parse an exported Duck Detector .txt report")
    p_duck.add_argument("report")
    p_duck.add_argument("--json", action="store_true")
    p_duck.set_defaults(func=cmd_parse_duck)

    p_dev = sub.add_parser("verify-device", help="Run live ADB verification checks against a device")
    p_dev.add_argument("--serial", default=None)
    p_dev.set_defaults(func=cmd_verify_device)

    p_ota = sub.add_parser("gen-otacerts", help="Generate an OEM-coherent release otacerts.zip")
    p_ota.add_argument("output")
    p_ota.add_argument("--oem", default="google", help="OEM key from config/oem_signers.json (xiaomi, samsung, oppo, google, ...)")
    p_ota.set_defaults(func=cmd_gen_otacerts)

    p_up = sub.add_parser("uptime", help="Get or change global/per-app ROM Stealth uptime offset via ADB")
    p_up.add_argument("--serial", default=None)
    p_up.add_argument("--set", dest="set_val", default=None, help="Set global uptime offset: off | random | <seconds>")
    p_up.add_argument("--pkg", default=None, help="Set per-app uptime offset for package")
    p_up.add_argument("value", nargs="?", default=None, help="Value when --pkg is given: off | random | <seconds>")
    p_up.set_defaults(func=cmd_uptime)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
