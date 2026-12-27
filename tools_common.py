#!/usr/bin/env python3
"""Shared environment probing, idempotent file patching, and audit helpers for ROM Stealth."""

from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import shutil
from typing import Dict, List, Optional, Sequence, Tuple


REPO_ROOT = Path(__file__).resolve().parent


@dataclass
class PatchResult:
    component: str
    target: str
    status: str  # APPLIED, ALREADY, DRY_RUN, SKIPPED, NEEDS_PORT, MISSING, OK, FAIL
    detail: str = ""
    reference_patch: str = ""


@dataclass
class AospEnvironment:
    aosp_root: Path
    android_sdk: Optional[int] = None
    android_codename: str = "unknown"
    kernel_dir: Optional[Path] = None
    kernel_version: Optional[Tuple[int, int, int]] = None
    bionic_sysprop_cpp: Optional[Path] = None
    init_prop_service_cpp: Optional[Path] = None
    servicemanager_path: Optional[Path] = None
    servicemanager_kind: str = "unknown"  # "c-a10" or "cpp-a11+"
    pms_filter_path: Optional[Path] = None
    pms_kind: str = "unknown"  # "pms-a10-12" or "computer-a13+"
    settings_dir: Optional[Path] = None
    settings_provider_java: Optional[Path] = None
    ro_build_selinux_hits: List[str] = field(default_factory=list)

    def kernel_ver_str(self) -> str:
        if not self.kernel_version:
            return "unknown"
        return ".".join(str(x) for x in self.kernel_version)


def parse_kernel_version(kernel_dir: Path) -> Optional[Tuple[int, int, int]]:
    mk = kernel_dir / "Makefile"
    if not mk.is_file():
        return None
    head = mk.read_text(encoding="utf-8", errors="ignore")[:2048]
    v = re.search(r"^VERSION\s*=\s*(\d+)", head, re.M)
    p = re.search(r"^PATCHLEVEL\s*=\s*(\d+)", head, re.M)
    s = re.search(r"^SUBLEVEL\s*=\s*(\d+)", head, re.M)
    if v and p:
        return (int(v.group(1)), int(p.group(1)), int(s.group(1)) if s else 0)
    return None


def detect_android_sdk(aosp_root: Path) -> Tuple[Optional[int], str]:
    candidates = [
        aosp_root / "build/make/core/version_defaults.mk",
        aosp_root / "build/core/version_defaults.mk",
    ]
    for p in candidates:
        if p.is_file():
            txt = p.read_text(encoding="utf-8", errors="ignore")
            m_sdk = re.search(r"PLATFORM_SDK_VERSION\s*:?=\s*(\d+)", txt)
            m_rel = re.search(r"PLATFORM_VERSION\.[^:=]+:=\s*([0-9.]+)", txt)
            if not m_rel:
                m_rel = re.search(r"PLATFORM_VERSION\s*:?=\s*([0-9.]+)", txt)
            sdk = int(m_sdk.group(1)) if m_sdk else None
            rel = m_rel.group(1) if m_rel else (f"API {sdk}" if sdk else "unknown")
            return sdk, rel
    return None, "unknown"


def auto_discover_kernel(aosp_root: Path, explicit: Optional[str] = None) -> Optional[Path]:
    if explicit:
        kp = Path(explicit)
        if not kp.is_absolute():
            kp = aosp_root / kp
        return kp if kp.is_dir() else None
    kroot = aosp_root / "kernel"
    if not kroot.is_dir():
        return None
    # Prefer kernel/<vendor>/<platform> containing Makefile + security/selinux
    for mk in sorted(kroot.glob("*/*/Makefile")):
        d = mk.parent
        if (d / "security/selinux").is_dir() and (d / "mm").is_dir():
            return d
    for mk in sorted(kroot.glob("*/Makefile")):
        d = mk.parent
        if (d / "security/selinux").is_dir() and (d / "mm").is_dir():
            return d
    return None


def detect_aosp_env(aosp_root_str: str, kernel_dir: Optional[str] = None) -> AospEnvironment:
    root = Path(aosp_root_str).resolve()
    env = AospEnvironment(aosp_root=root)
    env.android_sdk, env.android_codename = detect_android_sdk(root)
    env.kernel_dir = auto_discover_kernel(root, kernel_dir)
    if env.kernel_dir:
        env.kernel_version = parse_kernel_version(env.kernel_dir)

    bionic_sp = root / "bionic/libc/system_properties/system_properties.cpp"
    if bionic_sp.is_file():
        env.bionic_sysprop_cpp = bionic_sp

    init_ps = root / "system/core/init/property_service.cpp"
    if init_ps.is_file():
        env.init_prop_service_cpp = init_ps

    sm_c = root / "frameworks/native/cmds/servicemanager/service_manager.c"
    sm_cpp = root / "frameworks/native/cmds/servicemanager/ServiceManager.cpp"
    if sm_c.is_file():
        env.servicemanager_path = sm_c
        env.servicemanager_kind = "c-a10"
    elif sm_cpp.is_file():
        env.servicemanager_path = sm_cpp
        env.servicemanager_kind = "cpp-a11+"

    pms_a10 = root / "frameworks/base/services/core/java/com/android/server/pm/PackageManagerService.java"
    pms_a13 = root / "frameworks/base/services/core/java/com/android/server/pm/ComputerEngine.java"
    if pms_a13.is_file():
        env.pms_filter_path = pms_a13
        env.pms_kind = "computer-a13+"
    elif pms_a10.is_file():
        env.pms_filter_path = pms_a10
        env.pms_kind = "pms-a10-12"

    sp_java = root / "frameworks/base/packages/SettingsProvider/src/com/android/providers/settings/SettingsProvider.java"
    if sp_java.is_file():
        env.settings_provider_java = sp_java

    s_dir = root / "packages/apps/Settings"
    if s_dir.is_dir():
        env.settings_dir = s_dir

    # Check common vendor makefiles for ro.build.selinux=1 leakage
    vendor_dir = root / "vendor"
    if vendor_dir.is_dir():
        for mk in vendor_dir.glob("*/*/*.mk"):
            try:
                txt = mk.read_text(encoding="utf-8", errors="ignore")
                if "ro.build.selinux=1" in txt:
                    env.ro_build_selinux_hits.append(str(mk.relative_to(root)))
            except OSError:
                pass
    return env


def ensure_unix_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def copy_file_idempotent(
    src: Path,
    dst: Path,
    component: str,
    dry_run: bool = False,
    executable: bool = False,
) -> PatchResult:
    if not src.is_file():
        return PatchResult(component, str(dst), "MISSING", f"Source missing: {src}")
    src_bytes = src.read_bytes()
    if dst.is_file() and dst.read_bytes() == src_bytes:
        return PatchResult(component, str(dst), "ALREADY", "Identical file already installed")
    if dry_run:
        return PatchResult(component, str(dst), "DRY_RUN", f"Would copy from {src.name}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    # Use copyfile (not copy2) so mtime is always refreshed for incremental Ninja/Make builds.
    shutil.copyfile(src, dst)
    try:
        os.utime(dst, None)
    except OSError:
        pass
    if executable:
        try:
            dst.chmod(0o755)
        except OSError:
            pass
    return PatchResult(component, str(dst), "APPLIED", f"Installed from {src.name}")


def apply_anchor_variants(
    target: Path,
    component: str,
    marker: str,
    variants: Sequence[Tuple[str, str, str]],
    dry_run: bool = False,
    reference_patch: str = "",
) -> PatchResult:
    """
    Idempotently apply the first matching (label, old, new) anchor variant to `target`.
    If `marker` is already present in `target`, returns ALREADY.
    """
    if not target.is_file():
        return PatchResult(component, str(target), "MISSING", "Target file not found", reference_patch)
    txt = target.read_text(encoding="utf-8", errors="ignore")
    if marker in txt:
        return PatchResult(component, str(target), "ALREADY", f"Marker '{marker}' present", reference_patch)

    for label, old, new in variants:
        cnt = txt.count(old)
        if cnt == 1:
            if dry_run:
                return PatchResult(component, str(target), "DRY_RUN", f"Matched variant '{label}'", reference_patch)
            updated = txt.replace(old, new, 1)
            ensure_unix_write(target, updated)
            return PatchResult(component, str(target), "APPLIED", f"Applied variant '{label}'", reference_patch)

    return PatchResult(
        component,
        str(target),
        "NEEDS_PORT",
        f"No exact anchor matched (tried {len(variants)} variant(s)); inspect reference patch",
        reference_patch,
    )


def audit_marker(target: Path, component: str, marker: str, note: str = "") -> PatchResult:
    if not target.is_file():
        return PatchResult(component, str(target), "MISSING", "Target file not found")
    txt = target.read_text(encoding="utf-8", errors="ignore")
    if marker in txt:
        return PatchResult(component, str(target), "OK", note or f"Found '{marker}'")
    return PatchResult(component, str(target), "FAIL", f"Missing '{marker}'")
