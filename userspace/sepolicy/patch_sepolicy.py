#!/usr/bin/env python3
"""
Installs rootless SELinux policy (u:r:sys_cfg_sync:s0) into system/sepolicy/{public,private}
(and mirrors into external/stealth_native/sepolicy/private), updates compat *.ignore.cil
entries for Treble checkapi, and adds targeted neverallow exclusions in system/sepolicy
so non-rooted AOSP 10-14+ user builds compile cleanly with SELinux Enforcing.
"""

import re
from pathlib import Path
from typing import List

from tools_common import (
    AospEnvironment,
    PatchResult,
    REPO_ROOT,
    audit_marker,
    copy_file_idempotent,
    ensure_unix_write,
)


def _patch_neverallow_domain_exclusion(
    path: Path,
    component: str,
    target_type_pattern: str,
    dry_run: bool,
) -> PatchResult:
    """
    Add `-sys_cfg_sync` on its own line inside matching `neverallow { domain ... } <target>`
    blocks so `checkpolicy` / `sepolicy_tests` accept sys_cfg_sync on non-rooted user builds.
    Skips blocks that already exempt `-coredomain` (sys_cfg_sync carries coredomain).
    """
    if not path.is_file():
        return PatchResult(component, str(path), "SKIPPED", "SELinux policy file not present")
    txt = path.read_text(encoding="utf-8", errors="ignore")
    rx = re.compile(
        r"(neverallow\s+\{\s*[^}]*?\bdomain\b[^}]*?)(\s*\}\s+" + target_type_pattern + r")",
        re.MULTILINE | re.DOTALL,
    )
    matches = list(rx.finditer(txt))
    if not matches:
        return PatchResult(component, str(path), "SKIPPED", f"No matching neverallow for {target_type_pattern}")

    changed = False

    def _repl(m: re.Match) -> str:
        nonlocal changed
        head, tail = m.group(1), m.group(2)
        # Skip rules that already exclude coredomain (vendor-only restrictions) or already list sys_cfg_sync
        if re.search(r"(^|\s)-coredomain\b", head) or re.search(r"(^|\s)-sys_cfg_sync\b", head):
            return m.group(0)
        changed = True
        # Always place -sys_cfg_sync on a new line so a trailing `# comment` never comments it out
        return f"{head.rstrip()}\n  -sys_cfg_sync{tail}"

    updated = rx.sub(_repl, txt)
    if not changed:
        return PatchResult(component, str(path), "ALREADY", f"-sys_cfg_sync already exempted for {target_type_pattern}")
    if dry_run:
        return PatchResult(component, str(path), "DRY_RUN", f"Would exempt -sys_cfg_sync for {target_type_pattern}")
    ensure_unix_write(path, updated)
    return PatchResult(component, str(path), "APPLIED", f"Added -sys_cfg_sync exclusion for {target_type_pattern}")


def _patch_dac_override_allowed_macro(path: Path, component: str, dry_run: bool) -> PatchResult:
    """Add `sys_cfg_sync` to AOSP's `define(`dac_override_allowed', `{ ... }')` m4 macro."""
    if not path.is_file():
        return PatchResult(component, str(path), "SKIPPED", "SELinux policy file not present")
    txt = path.read_text(encoding="utf-8", errors="ignore")
    rx = re.compile(r"(define\(`dac_override_allowed',\s*`\{\s*[^}]*?)(\s*\}'\))", re.DOTALL)
    m = rx.search(txt)
    if not m:
        return PatchResult(component, str(path), "SKIPPED", "No dac_override_allowed macro")
    if re.search(r"\bsys_cfg_sync\b", m.group(1)):
        return PatchResult(component, str(path), "ALREADY", "sys_cfg_sync already in dac_override_allowed")
    if dry_run:
        return PatchResult(component, str(path), "DRY_RUN", "Would add sys_cfg_sync to dac_override_allowed")
    updated = rx.sub(lambda mm: f"{mm.group(1).rstrip()}\n  sys_cfg_sync{mm.group(2)}", txt, count=1)
    ensure_unix_write(path, updated)
    return PatchResult(component, str(path), "APPLIED", "Added sys_cfg_sync to dac_override_allowed")


def _append_context_lines(dst: Path, src: Path, component: str, dry_run: bool) -> PatchResult:
    if not dst.is_file():
        return PatchResult(component, str(dst), "SKIPPED", f"{dst.name} not present in system/sepolicy/private")
    if not src.is_file():
        return PatchResult(component, str(src), "MISSING", f"source {src.name} missing in repo")
    dst_txt = dst.read_text(encoding="utf-8", errors="ignore")
    wanted = [ln.strip() for ln in src.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")]
    missing = [ln for ln in wanted if ln not in dst_txt]
    if not missing:
        return PatchResult(component, str(dst), "ALREADY", f"All {len(wanted)} context entries present")
    if dry_run:
        return PatchResult(component, str(dst), "DRY_RUN", f"Would append {len(missing)} context entries")
    sep = "" if dst_txt.endswith("\n") else "\n"
    updated = dst_txt + sep + "# ROM Stealth rootless daemon contexts\n" + "\n".join(missing) + "\n"
    ensure_unix_write(dst, updated)
    return PatchResult(component, str(dst), "APPLIED", f"Appended {len(missing)} context entries")


def _patch_compat_ignore_cil(sepolicy_root: Path, dry_run: bool) -> List[PatchResult]:
    compat_dir = sepolicy_root / "private/compat"
    if not compat_dir.is_dir():
        return []
    res: List[PatchResult] = []
    rx = re.compile(r"(\(typeattributeset\s+new_objects\s*\(\s*new_objects\b)([^)]*)(\))", re.DOTALL)
    for cil in sorted(compat_dir.glob("*/*.ignore.cil")):
        txt = cil.read_text(encoding="utf-8", errors="ignore")
        m = rx.search(txt)
        comp = f"sepolicy.compat.{cil.name}"
        if not m:
            res.append(PatchResult(comp, str(cil), "SKIPPED", "No new_objects typeattributeset"))
            continue
        if re.search(r"\bsys_cfg_sync\b", m.group(2)):
            res.append(PatchResult(comp, str(cil), "ALREADY", "sys_cfg_sync already in new_objects"))
            continue
        if dry_run:
            res.append(PatchResult(comp, str(cil), "DRY_RUN", "Would add sys_cfg_sync to new_objects"))
            continue
        updated = rx.sub(lambda mm: f"{mm.group(1)}{mm.group(2).rstrip()}\n    sys_cfg_sync\n  {mm.group(3)}", txt, count=1)
        ensure_unix_write(cil, updated)
        res.append(PatchResult(comp, str(cil), "APPLIED", "Added sys_cfg_sync to new_objects"))
    return res


def apply_sepolicy(env: AospEnvironment, dry_run: bool = False) -> List[PatchResult]:
    src_priv = REPO_ROOT / "sepolicy/private"
    src_pub = REPO_ROOT / "sepolicy/public"
    dst_ext = env.aosp_root / "external/stealth_native/sepolicy/private"
    res: List[PatchResult] = []
    if not src_priv.is_dir():
        return [PatchResult("sepolicy", str(src_priv), "MISSING", "sepolicy/private missing in repo")]

    # Mirror into external/stealth_native/sepolicy/private for reference/board-dir layouts
    for f in sorted(src_priv.iterdir()):
        if f.is_file():
            res.append(copy_file_idempotent(f, dst_ext / f.name, f"sepolicy.{f.name}", dry_run=dry_run))

    sepolicy_root = env.aosp_root / "system/sepolicy"
    pub_dir = sepolicy_root / "public"
    priv_dir = sepolicy_root / "private"

    # Install directly into system/sepolicy/{public,private} so AOSP 10-14+ builds pick up
    # sys_cfg_sync automatically in BASE_PLAT_PUBLIC_POLICY / BASE_PLAT_PRIVATE_POLICY without
    # version-specific BoardConfig variables or plat_pub_policy unknown-type errors.
    if pub_dir.is_dir() and (src_pub / "sys_cfg_sync.te").is_file():
        res.append(copy_file_idempotent(
            src_pub / "sys_cfg_sync.te",
            pub_dir / "sys_cfg_sync.te",
            "sepolicy.public.sys_cfg_sync.te",
            dry_run=dry_run,
        ))
    if priv_dir.is_dir():
        res.append(copy_file_idempotent(
            src_priv / "sys_cfg_sync.te",
            priv_dir / "sys_cfg_sync.te",
            "sepolicy.private.sys_cfg_sync.te",
            dry_run=dry_run,
        ))
        res.append(_append_context_lines(
            priv_dir / "file_contexts",
            src_priv / "file_contexts",
            "sepolicy.private.file_contexts",
            dry_run=dry_run,
        ))
        res.append(_append_context_lines(
            priv_dir / "genfs_contexts",
            src_priv / "genfs_contexts",
            "sepolicy.private.genfs_contexts",
            dry_run=dry_run,
        ))
        res.extend(_patch_compat_ignore_cil(sepolicy_root, dry_run=dry_run))

    # Exempt sys_cfg_sync from AOSP public & private neverallow rules covering app_data_file,
    # privapp_data_file, keystore_data_file, system_data_file:file no_w_file_perms, and dac_override.
    # Avoid matching negative exclusions like `-apk_data_file` or broad `data_file_type` execute rules.
    app_data_pat = r"(?:\{\s*(?:(?!data_file_type)[^}])*?(?:(?<!-)\b(?:priv)?app_data_file\b)[^}]*?\}|(?<!-)\b(?:priv)?app_data_file\b)"
    for base_tag, base_dir in (("public", pub_dir), ("private", priv_dir)):
        if not base_dir.is_dir():
            continue
        res.append(_patch_neverallow_domain_exclusion(
            base_dir / "app.te",
            f"sepolicy.neverallow.{base_tag}.app_data_file",
            app_data_pat,
            dry_run=dry_run,
        ))
        res.append(_patch_neverallow_domain_exclusion(
            base_dir / "domain.te",
            f"sepolicy.neverallow.{base_tag}.domain_app_data",
            app_data_pat,
            dry_run=dry_run,
        ))
        res.append(_patch_neverallow_domain_exclusion(
            base_dir / "domain.te",
            f"sepolicy.neverallow.{base_tag}.keystore_data_file",
            r"(?:\{\s*[^}]*?(?<!-)\bkeystore_data_file\b[^}]*?\}|(?<!-)\bkeystore_data_file\b)",
            dry_run=dry_run,
        ))
        res.append(_patch_neverallow_domain_exclusion(
            base_dir / "keystore.te",
            f"sepolicy.neverallow.{base_tag}.keystore_te",
            r"(?:\{\s*[^}]*?(?<!-)\bkeystore_data_file\b[^}]*?\}|(?<!-)\bkeystore_data_file\b)",
            dry_run=dry_run,
        ))
        res.append(_patch_neverallow_domain_exclusion(
            base_dir / "domain.te",
            f"sepolicy.neverallow.{base_tag}.system_data_file",
            r"(?:\{\s*[^}]*?(?<!-)\bsystem_data_file\b[^}]*?\}|(?<!-)\bsystem_data_file\b):file",
            dry_run=dry_run,
        ))
        res.append(_patch_neverallow_domain_exclusion(
            base_dir / "domain.te",
            f"sepolicy.neverallow.{base_tag}.dac_override",
            r"self:(?:global_)?capability(?:_class_set)?\s+\{?[^;\n]*\bdac_override\b",
            dry_run=dry_run,
        ))
        res.append(_patch_dac_override_allowed_macro(
            base_dir / "domain.te",
            f"sepolicy.neverallow.{base_tag}.dac_override_allowed",
            dry_run=dry_run,
        ))

    return res


def audit_sepolicy(env: AospEnvironment) -> List[PatchResult]:
    dst_ext = env.aosp_root / "external/stealth_native/sepolicy/private"
    res = [
        audit_marker(dst_ext / "sys_cfg_sync.te", "sepolicy.sys_cfg_sync.te", "init_daemon_domain(sys_cfg_sync)"),
        audit_marker(dst_ext / "sys_cfg_sync.te", "sepolicy.sys_cfg_sync.mls", "mlstrustedsubject"),
        audit_marker(dst_ext / "file_contexts", "sepolicy.file_contexts", "sys_cfg_sync_exec"),
        audit_marker(dst_ext / "genfs_contexts", "sepolicy.genfs_contexts", "proc_stealth_uid_map"),
    ]
    sepolicy_root = env.aosp_root / "system/sepolicy"
    if (sepolicy_root / "public").is_dir():
        res.append(audit_marker(sepolicy_root / "public/sys_cfg_sync.te", "sepolicy.public.sys_cfg_sync.te", "type sys_cfg_sync, domain;"))
    if (sepolicy_root / "private").is_dir():
        res.append(audit_marker(sepolicy_root / "private/sys_cfg_sync.te", "sepolicy.private.sys_cfg_sync.te", "init_daemon_domain(sys_cfg_sync)"))
        if (sepolicy_root / "private/file_contexts").is_file():
            res.append(audit_marker(sepolicy_root / "private/file_contexts", "sepolicy.private.file_contexts", "sys_cfg_sync_exec"))
        if (sepolicy_root / "private/genfs_contexts").is_file():
            res.append(audit_marker(sepolicy_root / "private/genfs_contexts", "sepolicy.private.genfs_contexts", "proc_stealth_uid_map"))
    return res
