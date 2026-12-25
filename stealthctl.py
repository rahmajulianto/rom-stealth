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
    return [
        audit_marker(dst_dir / "libstealth_prop.c", "native.libstealth_prop", "is_hidden_oem_prop"),
        audit_marker(dst_dir / "sys_cfg_ctl", "native.sys_cfg_ctl.live_ssaid", "rom_stealth_ssaid_"),
        audit_marker(dst_dir / "sys_cfg_ctl", "native.sys_cfg_ctl.selinux_ctx", "get_app_selinux_ctx"),
        audit_marker(dst_dir / "Android.bp", "native.Android.bp", "libandroid_prop_compat"),
    ]


def apply_app(env: AospEnvironment, dry_run: bool = False) -> List[PatchResult]:
    dst_dir = env.aosp_root / "packages/apps/StealthProfiles"
    res: List[PatchResult] = []
    res.append(copy_file_idempotent(
        REPO_ROOT / "app/StealthProfiles/prebuilt/StealthProfiles_v27_api29.apk",
        dst_dir / "StealthProfiles.apk",
        "app.StealthProfiles.apk",
        dry_run=dry_run,
    ))
    mk_content = (
        "LOCAL_PATH := $(call my-dir)\n"
        "include $(CLEAR_VARS)\n"
        "LOCAL_MODULE := StealthProfiles\n"
        "LOCAL_SRC_FILES := StealthProfiles.apk\n"
        "LOCAL_MODULE_CLASS := APPS\n"
        "LOCAL_MODULE_SUFFIX := $(COMMON_ANDROID_PACKAGE_SUFFIX)\n"
        "LOCAL_CERTIFICATE := platform\n"
        "LOCAL_PRIVILEGED_MODULE := true\n"
        "LOCAL_REQUIRED_MODULES := libandroid_prop_compat sys_cfg_ctl sys_cfg_sync stealth_devices.db\n"
        "include $(BUILD_PREBUILT)\n"
    )
    mk_dst = dst_dir / "Android.mk"
    if mk_dst.is_file() and mk_dst.read_text(encoding="utf-8", errors="ignore").strip() == mk_content.strip():
        res.append(PatchResult("app.StealthProfiles.mk", str(mk_dst), "ALREADY", "Android.mk identical"))
    elif dry_run:
        res.append(PatchResult("app.StealthProfiles.mk", str(mk_dst), "DRY_RUN", "Would write Android.mk"))
    else:
        mk_dst.parent.mkdir(parents=True, exist_ok=True)
        mk_dst.write_text(mk_content, encoding="utf-8", newline="\n")
        res.append(PatchResult("app.StealthProfiles.mk", str(mk_dst), "APPLIED", "Wrote Android.mk"))
    return res


def audit_app(env: AospEnvironment) -> List[PatchResult]:
    apk = env.aosp_root / "packages/apps/StealthProfiles/StealthProfiles.apk"
    if not apk.is_file():
        return [PatchResult("app.StealthProfiles", str(apk), "MISSING", "StealthProfiles.apk not installed")]
    return [PatchResult("app.StealthProfiles", str(apk), "OK", f"Installed ({apk.stat().st_size} bytes)")]


MODULE_APPLIERS = {
    "kernel": apply_kernel,
    "bionic": apply_bionic,
    "init": apply_init,
    "servicemanager": apply_servicemanager,
    "framework": apply_framework,
    "services": apply_services,
    "settings_ui": apply_settings_ui,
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


def cmd_verify_device(args: argparse.Namespace) -> int:
    checks = [
        ("boot_completed", "getprop sys.boot_completed", lambda o: o.strip() == "1"),
        ("selinux_enforcing", "getenforce", lambda o: o.strip() == "Enforcing"),
        ("stealth_daemon", "getprop init.svc.sys_cfg_sync", lambda o: o.strip() == "running"),
        ("no_ro_build_selinux", "getprop ro.build.selinux", lambda o: o.strip() == ""),
        ("stealth_profiles_apk", "pm path com.android.stealthprofiles", lambda o: "StealthProfiles.apk" in o),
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

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
