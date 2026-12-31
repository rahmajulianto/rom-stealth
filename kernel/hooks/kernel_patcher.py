#!/usr/bin/env python3
"""
Version-adaptive kernel patcher for ROM Stealth (Linux 4.4 through 6.1+ / GKI & Non-GKI).

All hooks are independent of KernelSU/BakaSU (no #ifdef CONFIG_KSU gating) so ROM Stealth
works equally well on non-rooted, BakaSU, KernelSU, or APatch kernels.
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
    ensure_unix_write,
)


REF_DIR = "kernel/patches/reference-4.4-sdm660"


def _add_include(target: Path, component: str, include_line: str, after_anchors: List[str], dry_run: bool) -> PatchResult:
    variants = [(f"after {a}", a, f"{a}\n{include_line}") for a in after_anchors]
    return apply_anchor_variants(target, component, include_line, variants, dry_run=dry_run)


def apply_kernel(env: AospEnvironment, dry_run: bool = False) -> List[PatchResult]:
    res: List[PatchResult] = []
    if not env.kernel_dir or not env.kernel_dir.is_dir():
        return [PatchResult("kernel", "kernel/", "MISSING", "Kernel directory not found; pass --kernel-dir")]

    kdir = env.kernel_dir
    kver = env.kernel_version or (4, 4, 0)

    # 1. Install version-adaptive rom_stealth.h and mm/rom_stealth_prop.c
    res.append(copy_file_idempotent(
        REPO_ROOT / "kernel/common/include/linux/rom_stealth.h",
        kdir / "include/linux/rom_stealth.h",
        "kernel.core",
        dry_run=dry_run,
    ))
    res.append(copy_file_idempotent(
        REPO_ROOT / "kernel/common/mm/rom_stealth_prop.c",
        kdir / "mm/rom_stealth_prop.c",
        "kernel.core",
        dry_run=dry_run,
    ))

    # 2. Wire mm/Makefile
    mm_mk = kdir / "mm/Makefile"
    if mm_mk.is_file():
        txt = mm_mk.read_text(encoding="utf-8", errors="ignore")
        if "rom_stealth_prop.o" in txt:
            res.append(PatchResult("kernel.core", str(mm_mk), "ALREADY", "rom_stealth_prop.o registered"))
        elif dry_run:
            res.append(PatchResult("kernel.core", str(mm_mk), "DRY_RUN", "Would append obj-y += rom_stealth_prop.o"))
        else:
            ensure_unix_write(mm_mk, txt.rstrip("\n") + "\n\nobj-y += rom_stealth_prop.o\n")
            res.append(PatchResult("kernel.core", str(mm_mk), "APPLIED", "Appended obj-y += rom_stealth_prop.o"))
    else:
        res.append(PatchResult("kernel.core", str(mm_mk), "MISSING", "mm/Makefile not found"))

    # 3. security/selinux/ss/services.c: Hide root/custom-ROM SELinux types from uid >= 10000 oracles
    svc_c = kdir / "security/selinux/ss/services.c"
    res.append(_add_include(svc_c, "kernel.selinux_oracle", "#include <linux/cred.h>", ["#include <linux/kernel.h>"], dry_run))
    res.append(_add_include(svc_c, "kernel.selinux_oracle", "#include <linux/uidgid.h>", ["#include <linux/cred.h>", "#include <linux/kernel.h>"], dry_run))
    selinux_oracle_block = (
        '\t/* ROM Stealth: hide root/custom-ROM SELinux types from untrusted app oracles\n'
        '\t * (sockcreate, fscreate, selinuxfs/context, selinuxfs/access DirtySepolicy)\n'
        '\t * at the exact same code path and timing as nonexistent SELinux types. */\n'
        '\tif (from_kuid(&init_user_ns, current_uid()) >= 10000U) {\n'
        '\t\tif (!strcmp(scontextp, "ksu") ||\n'
        '\t\t    !strcmp(scontextp, "ksu_file") ||\n'
        '\t\t    !strcmp(scontextp, "adbroot") ||\n'
        '\t\t    !strcmp(scontextp, "adbroot_exec") ||\n'
        '\t\t    !strcmp(scontextp, "adbroot_data_file") ||\n'
        '\t\t    !strcmp(scontextp, "adbroot_service") ||\n'
        '\t\t    !strcmp(scontextp, "backuptool") ||\n'
        '\t\t    !strcmp(scontextp, "lineage_hardware_service") ||\n'
        '\t\t    !strcmp(scontextp, "lineage_livedisplay_service") ||\n'
        '\t\t    !strcmp(scontextp, "magisk") ||\n'
        '\t\t    !strcmp(scontextp, "magisk_file") ||\n'
        '\t\t    !strcmp(scontextp, "sys_cfg_sync") ||\n'
        '\t\t    !strcmp(scontextp, "sys_cfg_sync_exec") ||\n'
        '\t\t    !strcmp(scontextp, "stealth_data_file") ||\n'
        '\t\t    !strcmp(scontextp, "proc_stealth_uid_map") ||\n'
        '\t\t    !strcmp(scontextp, "su") ||\n'
        '\t\t    !strcmp(scontextp, "su_exec"))\n'
        '\t\t\tgoto out;\n'
        '\t}'
    )
    res.append(apply_anchor_variants(
        svc_c,
        "kernel.selinux_oracle",
        'strcmp(scontextp, "ksu")',
        [
            (
                "linux-4.4..4.14-pol",
                "\ttypdatum = hashtab_search(pol->p_types.table, scontextp);\n\tif (!typdatum || typdatum->attribute)\n\t\tgoto out;",
                "\ttypdatum = hashtab_search(pol->p_types.table, scontextp);\n\tif (!typdatum || typdatum->attribute)\n\t\tgoto out;\n\n" + selinux_oracle_block,
            ),
            (
                "linux-4.19..5.10-symtab",
                "\ttypdatum = symtab_search(&pol->p_types, scontextp);\n\tif (!typdatum || typdatum->attribute)\n\t\tgoto out;",
                "\ttypdatum = symtab_search(&pol->p_types, scontextp);\n\tif (!typdatum || typdatum->attribute)\n\t\tgoto out;\n\n" + selinux_oracle_block,
            ),
            (
                "linux-5.15+-policydb",
                "\ttypdatum = symtab_search(&policydb->p_types, scontextp);\n\tif (!typdatum || typdatum->attribute)\n\t\tgoto out;",
                "\ttypdatum = symtab_search(&policydb->p_types, scontextp);\n\tif (!typdatum || typdatum->attribute)\n\t\tgoto out;\n\n" + selinux_oracle_block,
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/security_selinux_ss_services.c.patch",
    ))

    # 4. security/selinux/selinuxfs.c: Clamp avd.seqno=1 for uid>=10000 (DirtySepolicy 2.2)
    sf_c = kdir / "security/selinux/selinuxfs.c"
    res.append(_add_include(sf_c, "kernel.selinux_seqno", "#include <linux/cred.h>", ["#include <linux/kernel.h>"], dry_run))
    res.append(_add_include(sf_c, "kernel.selinux_seqno", "#include <linux/uidgid.h>", ["#include <linux/cred.h>", "#include <linux/kernel.h>"], dry_run))
    seqno_clamp = (
        "\t/* ROM Stealth: present initial policy epoch (seqno=1) to untrusted apps */\n"
        "\tif (from_kuid(&init_user_ns, current_uid()) >= 10000U && avd.seqno > 1U)\n"
        "\t\tavd.seqno = 1U;"
    )
    res.append(apply_anchor_variants(
        sf_c,
        "kernel.selinux_seqno",
        "avd.seqno = 1U;",
        [
            (
                "linux-4.4..4.14-legacy",
                "\tsecurity_compute_av_user(ssid, tsid, tclass, &avd);\n\n\tlength = scnprintf(buf, SIMPLE_TRANSACTION_LIMIT,",
                "\tsecurity_compute_av_user(ssid, tsid, tclass, &avd);\n\n" + seqno_clamp + "\n\n\tlength = scnprintf(buf, SIMPLE_TRANSACTION_LIMIT,",
            ),
            (
                "linux-4.19+-fsi-state",
                "\tsecurity_compute_av_user(fsi->state, ssid, tsid, tclass, &avd);\n\n\tlength = scnprintf(buf, SIMPLE_TRANSACTION_LIMIT,",
                "\tsecurity_compute_av_user(fsi->state, ssid, tsid, tclass, &avd);\n\n" + seqno_clamp + "\n\n\tlength = scnprintf(buf, SIMPLE_TRANSACTION_LIMIT,",
            ),
            (
                "linux-5.15+-state-direct",
                "\tsecurity_compute_av_user(&selinux_state, ssid, tsid, tclass, &avd);\n\n\tlength = scnprintf(buf, SIMPLE_TRANSACTION_LIMIT,",
                "\tsecurity_compute_av_user(&selinux_state, ssid, tsid, tclass, &avd);\n\n" + seqno_clamp + "\n\n\tlength = scnprintf(buf, SIMPLE_TRANSACTION_LIMIT,",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/security_selinux_selinuxfs.c.patch",
    ))

    # 5. fs/open.c: Block stealth paths in faccessat & do_sys_open(at2), wrap system_prop shmem shadow
    open_c = kdir / "fs/open.c"
    res.append(_add_include(open_c, "kernel.fs_open", "#include <linux/rom_stealth.h>", ["#include <linux/fs.h>"], dry_run))
    res.append(apply_anchor_variants(
        open_c,
        "kernel.fs_open.faccessat",
        "rom_stealth_is_blocked_name(filename)",
        [
            (
                "linux-4.4..5.4-faccessat",
                "\tif (mode & ~S_IRWXO)\t/* where's F_OK, X_OK, W_OK, R_OK? */\n\t\treturn -EINVAL;",
                "\tif (mode & ~S_IRWXO)\t/* where's F_OK, X_OK, W_OK, R_OK? */\n\t\treturn -EINVAL;\n\tif (unlikely(rom_stealth_is_blocked_name(filename)))\n\t\treturn -ENOENT;",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fs_open.c.patch",
    ))
    res.append(apply_anchor_variants(
        open_c,
        "kernel.fs_open.do_sys_open",
        "rom_stealth_check_open_path(",
        [
            (
                "linux-4.4..5.4-do_sys_open",
                "\tif (fd)\n\t\treturn fd;\n\n\ttmp = getname(filename);\n\tif (IS_ERR(tmp))\n\t\treturn PTR_ERR(tmp);\n\n\tfd = get_unused_fd_flags(flags);\n\tif (fd >= 0) {\n\t\tstruct file *f = do_filp_open(dfd, tmp, &op);\n\t\tif (IS_ERR(f)) {\n\t\t\tput_unused_fd(fd);\n\t\t\tfd = PTR_ERR(f);\n\t\t} else {\n\t\t\tfsnotify_open(f);\n\t\t\tfd_install(fd, f);\n\t\t}\n\t}",
                "\tif (fd)\n\t\treturn fd;\n\n\t{\n\t\tint _rs_err = rom_stealth_check_open_path(filename, flags);\n\t\tif (unlikely(_rs_err))\n\t\t\treturn _rs_err;\n\t}\n\n\ttmp = getname(filename);\n\tif (IS_ERR(tmp))\n\t\treturn PTR_ERR(tmp);\n\n\tfd = get_unused_fd_flags(flags);\n\tif (fd >= 0) {\n\t\tstruct file *f = do_filp_open(dfd, tmp, &op);\n\t\tif (IS_ERR(f) && PTR_ERR(f) == -ENOENT && (op.open_flag & O_ACCMODE) == O_RDONLY && rom_stealth_is_matching_oem_kpath(tmp->name))\n\t\t\tf = rom_stealth_open_oem_marker_file(tmp->name);\n\t\tif (IS_ERR(f)) {\n\t\t\tput_unused_fd(fd);\n\t\t\tfd = PTR_ERR(f);\n\t\t} else {\n\t\t\tf = rom_stealth_maybe_wrap_prop_file(f);\n\t\t\tfsnotify_open(f);\n\t\t\tfd_install(fd, f);\n\t\t}\n\t}",
            ),
            (
                "linux-6.6+-do_sys_openat2",
                "\tint fd = build_open_flags(how, &op);\n\tstruct filename *tmp;\n\n\tif (fd)\n\t\treturn fd;\n\n\ttmp = getname(filename);\n\tif (IS_ERR(tmp))\n\t\treturn PTR_ERR(tmp);\n\n\tfd = get_unused_fd_flags(how->flags);\n\tif (fd >= 0) {\n\t\tstruct file *f = do_filp_open(dfd, tmp, &op);\n\t\tif (IS_ERR(f)) {\n\t\t\tput_unused_fd(fd);\n\t\t\tfd = PTR_ERR(f);\n\t\t} else {\n\t\t\tfd_install(fd, f);\n\t\t}\n\t}",
                "\tint fd = build_open_flags(how, &op);\n\tstruct filename *tmp;\n\n\tif (fd)\n\t\treturn fd;\n\n\t{\n\t\tint _rs_err = rom_stealth_check_open_path(filename, how->flags);\n\t\tif (unlikely(_rs_err))\n\t\t\treturn _rs_err;\n\t}\n\n\ttmp = getname(filename);\n\tif (IS_ERR(tmp))\n\t\treturn PTR_ERR(tmp);\n\n\tfd = get_unused_fd_flags(how->flags);\n\tif (fd >= 0) {\n\t\tstruct file *f = do_filp_open(dfd, tmp, &op);\n\t\tif (IS_ERR(f)) {\n\t\t\tput_unused_fd(fd);\n\t\t\tfd = PTR_ERR(f);\n\t\t} else {\n\t\t\tf = rom_stealth_maybe_wrap_prop_file(f);\n\t\t\tfd_install(fd, f);\n\t\t}\n\t}",
            ),
            (
                "linux-5.6+-do_sys_openat2-real",
                "\tint fd = build_open_flags(how, &op);\n\tstruct filename *tmp;\n\n\tif (fd)\n\t\treturn fd;\n\n\ttmp = getname(filename);\n\tif (IS_ERR(tmp))\n\t\treturn PTR_ERR(tmp);\n\n\tfd = get_unused_fd_flags(how->flags);\n\tif (fd >= 0) {\n\t\tstruct file *f = do_filp_open(dfd, tmp, &op);\n\t\tif (IS_ERR(f)) {\n\t\t\tput_unused_fd(fd);\n\t\t\tfd = PTR_ERR(f);\n\t\t} else {\n\t\t\tfsnotify_open(f);\n\t\t\tfd_install(fd, f);\n\t\t}\n\t}",
                "\tint fd = build_open_flags(how, &op);\n\tstruct filename *tmp;\n\n\tif (fd)\n\t\treturn fd;\n\n\t{\n\t\tint _rs_err = rom_stealth_check_open_path(filename, how->flags);\n\t\tif (unlikely(_rs_err))\n\t\t\treturn _rs_err;\n\t}\n\n\ttmp = getname(filename);\n\tif (IS_ERR(tmp))\n\t\treturn PTR_ERR(tmp);\n\n\tfd = get_unused_fd_flags(how->flags);\n\tif (fd >= 0) {\n\t\tstruct file *f = do_filp_open(dfd, tmp, &op);\n\t\tif (IS_ERR(f)) {\n\t\t\tput_unused_fd(fd);\n\t\t\tfd = PTR_ERR(f);\n\t\t} else {\n\t\t\tf = rom_stealth_maybe_wrap_prop_file(f);\n\t\t\tfsnotify_open(f);\n\t\t\tfd_install(fd, f);\n\t\t}\n\t}",
            ),
            (
                "linux-5.6+-do_sys_openat2",
                "\tfd = build_open_flags(how, &op);\n\tif (fd)\n\t\treturn fd;\n\n\ttmp = getname(filename);\n\tif (IS_ERR(tmp))\n\t\treturn PTR_ERR(tmp);\n\n\tfd = get_unused_fd_flags(how->flags);\n\tif (fd >= 0) {\n\t\tstruct file *f = do_filp_open(dfd, tmp, &op);\n\t\tif (IS_ERR(f)) {\n\t\t\tput_unused_fd(fd);\n\t\t\tfd = PTR_ERR(f);\n\t\t} else {\n\t\t\tfsnotify_open(f);\n\t\t\tfd_install(fd, f);\n\t\t}\n\t}",
                "\tfd = build_open_flags(how, &op);\n\tif (fd)\n\t\treturn fd;\n\n\t{\n\t\tint _rs_err = rom_stealth_check_open_path(filename, how->flags);\n\t\tif (unlikely(_rs_err))\n\t\t\treturn _rs_err;\n\t}\n\n\ttmp = getname(filename);\n\tif (IS_ERR(tmp))\n\t\treturn PTR_ERR(tmp);\n\n\tfd = get_unused_fd_flags(how->flags);\n\tif (fd >= 0) {\n\t\tstruct file *f = do_filp_open(dfd, tmp, &op);\n\t\tif (IS_ERR(f)) {\n\t\t\tput_unused_fd(fd);\n\t\t\tfd = PTR_ERR(f);\n\t\t} else {\n\t\t\tf = rom_stealth_maybe_wrap_prop_file(f);\n\t\t\tfsnotify_open(f);\n\t\t\tfd_install(fd, f);\n\t\t}\n\t}",
            ),
            (
                "linux-4.4..5.4-do_sys_open-upgrade",
                "\tif (fd)\n\t\treturn fd;\n\n\tif (unlikely(rom_stealth_is_blocked_name(filename)))\n\t\treturn -ENOENT;\n\n\ttmp = getname(filename);",
                "\tif (fd)\n\t\treturn fd;\n\n\t{\n\t\tint _rs_err = rom_stealth_check_open_path(filename, flags);\n\t\tif (unlikely(_rs_err))\n\t\t\treturn _rs_err;\n\t}\n\n\ttmp = getname(filename);",
            ),
            (
                "linux-5.6+-do_sys_openat2-upgrade",
                "\tfd = build_open_flags(how, &op);\n\tif (fd)\n\t\treturn fd;\n\n\tif (unlikely(rom_stealth_is_blocked_name(filename)))\n\t\treturn -ENOENT;\n\n\ttmp = getname(filename);",
                "\tfd = build_open_flags(how, &op);\n\tif (fd)\n\t\treturn fd;\n\n\t{\n\t\tint _rs_err = rom_stealth_check_open_path(filename, how->flags);\n\t\tif (unlikely(_rs_err))\n\t\t\treturn _rs_err;\n\t}\n\n\ttmp = getname(filename);",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fs_open.c.patch",
    ))

    if open_c.is_file() and "faccessat" in open_c.read_text(encoding="utf-8", errors="ignore"):
        res.append(apply_anchor_variants(
            open_c,
            "kernel.fs_open.faccessat_oem",
            "rom_stealth_is_matching_oem_name(filename)",
            [
                (
                    "linux-5.8+-do_faccessat",
                    "\tif (mode & ~S_IRWXO)\t/* where's F_OK, X_OK, W_OK, R_OK? */\n\t\treturn -EINVAL;\n\n\tif (flags & ~(AT_EACCESS | AT_SYMLINK_NOFOLLOW | AT_EMPTY_PATH))\n\t\treturn -EINVAL;",
                    "\tif (mode & ~S_IRWXO)\t/* where's F_OK, X_OK, W_OK, R_OK? */\n\t\treturn -EINVAL;\n\n\tif (flags & ~(AT_EACCESS | AT_SYMLINK_NOFOLLOW | AT_EMPTY_PATH))\n\t\treturn -EINVAL;\n\tif (unlikely(rom_stealth_is_blocked_name(filename)))\n\t\treturn -ENOENT;\n\tif (unlikely((mode & ~S_IROTH) == 0 && rom_stealth_is_matching_oem_name(filename)))\n\t\treturn 0;",
                ),
                (
                    "linux-4.4..5.4-sys_faccessat",
                    "\tif (mode & ~S_IRWXO)\t/* where's F_OK, X_OK, W_OK, R_OK? */\n\t\treturn -EINVAL;",
                    "\tif (mode & ~S_IRWXO)\t/* where's F_OK, X_OK, W_OK, R_OK? */\n\t\treturn -EINVAL;\n\tif (unlikely(rom_stealth_is_blocked_name(filename)))\n\t\treturn -ENOENT;\n\tif (unlikely((mode & ~S_IROTH) == 0 && rom_stealth_is_matching_oem_name(filename)))\n\t\treturn 0;",
                ),
            ],
            dry_run=dry_run,
        ))

    # 6. fs/stat.c: normalize /data/local/tmp inode + block stealth paths in vfs_fstatat/statx & readlinkat
    stat_c = kdir / "fs/stat.c"
    res.append(_add_include(stat_c, "kernel.fs_stat", "#include <linux/cred.h>", ["#include <linux/fs.h>"], dry_run))
    res.append(_add_include(stat_c, "kernel.fs_stat", "#include <linux/uidgid.h>", ["#include <linux/cred.h>", "#include <linux/fs.h>"], dry_run))
    res.append(_add_include(stat_c, "kernel.fs_stat", "#include <linux/rom_stealth.h>", ["#include <linux/uidgid.h>", "#include <linux/fs.h>"], dry_run))
    tmp_ino_fix = (
        '\tif (!ret && path->dentry &&\n'
        '\t    from_kuid(&init_user_ns, current_uid()) >= 10000U &&\n'
        '\t    path->dentry->d_name.len == 3 &&\n'
        '\t    memcmp(path->dentry->d_name.name, "tmp", 3) == 0 &&\n'
        '\t    path->dentry->d_parent &&\n'
        '\t    path->dentry->d_parent->d_name.len == 5 &&\n'
        '\t    memcmp(path->dentry->d_parent->d_name.name, "local", 5) == 0) {\n'
        '\t\tif (stat->ino > 10000)\n'
        '\t\t\tstat->ino = 24;\n'
        '\t} else if (!ret && inode && stat->ino != 100 && stat->ino != 24) {\n'
        '\t\tstat->ino = rom_stealth_adjust_inode(inode->i_sb, stat->ino);\n'
        '\t}\n'
        '\treturn ret;'
    )
    res.append(apply_anchor_variants(
        stat_c,
        "kernel.fs_stat.tmp_inode",
        "stat->ino = 24;",
        [
            (
                "linux-4.4..4.10-vfs_getattr_nosec",
                "int vfs_getattr_nosec(struct path *path, struct kstat *stat)\n{\n\tstruct inode *inode = d_backing_inode(path->dentry);\n\n\tif (inode->i_op->getattr)\n\t\treturn inode->i_op->getattr(path->mnt, path->dentry, stat);\n\n\tgeneric_fillattr(inode, stat);\n\treturn 0;\n}",
                "int vfs_getattr_nosec(struct path *path, struct kstat *stat)\n{\n\tstruct inode *inode = d_backing_inode(path->dentry);\n\tint ret = 0;\n\n\tif (inode->i_op->getattr)\n\t\tret = inode->i_op->getattr(path->mnt, path->dentry, stat);\n\telse\n\t\tgeneric_fillattr(inode, stat);\n\n" + tmp_ino_fix + "\n}",
            ),
            (
                "linux-4.11..5.10-vfs_getattr_nosec",
                "\tif (inode->i_op->getattr)\n\t\treturn inode->i_op->getattr(path, stat, request_mask,\n\t\t\t\t\t    query_flags);\n\n\tgeneric_fillattr(inode, stat);\n\treturn 0;",
                "\tint ret = 0;\n\tif (inode->i_op->getattr)\n\t\tret = inode->i_op->getattr(path, stat, request_mask,\n\t\t\t\t\t   query_flags);\n\telse\n\t\tgeneric_fillattr(inode, stat);\n\n" + tmp_ino_fix,
            ),
            (
                "linux-5.12..6.2-vfs_getattr_nosec-mnt_userns",
                "\tif (inode->i_op->getattr)\n\t\treturn inode->i_op->getattr(mnt_userns, path, stat,\n\t\t\t\t\t    request_mask, query_flags);\n\n\tgeneric_fillattr(mnt_userns, inode, stat);\n\treturn 0;",
                "\tint ret = 0;\n\tif (inode->i_op->getattr)\n\t\tret = inode->i_op->getattr(mnt_userns, path, stat,\n\t\t\t\t\t   request_mask, query_flags);\n\telse\n\t\tgeneric_fillattr(mnt_userns, inode, stat);\n\n" + tmp_ino_fix,
            ),
            (
                "linux-6.3..6.5-vfs_getattr_nosec-idmap3",
                "\tif (inode->i_op->getattr)\n\t\treturn inode->i_op->getattr(idmap, path, stat,\n\t\t\t\t\t    request_mask, query_flags);\n\n\tgeneric_fillattr(idmap, inode, stat);\n\treturn 0;",
                "\tint ret = 0;\n\tif (inode->i_op->getattr)\n\t\tret = inode->i_op->getattr(idmap, path, stat,\n\t\t\t\t\t   request_mask, query_flags);\n\telse\n\t\tgeneric_fillattr(idmap, inode, stat);\n\n" + tmp_ino_fix,
            ),
            (
                "linux-6.6+-vfs_getattr_nosec-idmap4",
                "\tif (inode->i_op->getattr)\n\t\treturn inode->i_op->getattr(idmap, path, stat,\n\t\t\t\t\t    request_mask, query_flags);\n\n\tgeneric_fillattr(idmap, request_mask, inode, stat);\n\treturn 0;",
                "\tint ret = 0;\n\tif (inode->i_op->getattr)\n\t\tret = inode->i_op->getattr(idmap, path, stat,\n\t\t\t\t\t   request_mask, query_flags);\n\telse\n\t\tgeneric_fillattr(idmap, request_mask, inode, stat);\n\n" + tmp_ino_fix,
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fs_stat.c.patch",
    ))
    if stat_c.is_file() and "stat->ino = 24;" in stat_c.read_text(encoding="utf-8", errors="ignore"):
        res.append(apply_anchor_variants(
            stat_c,
            "kernel.fs_stat.adjust_inode",
            "rom_stealth_adjust_inode",
            [
                (
                    "linux-4.4..6.12-vfs_getattr_nosec-adjust_inode",
                    "\t\tstat->ino = 24;\n\t}\n\treturn ret;",
                    "\t\tstat->ino = 24;\n\t} else if (!ret && inode && stat->ino != 100 && stat->ino != 24) {\n\t\tstat->ino = rom_stealth_adjust_inode(inode->i_sb, stat->ino);\n\t}\n\treturn ret;",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/fs_stat.c.patch",
        ))
    res.append(apply_anchor_variants(
        stat_c,
        "kernel.fs_stat.vfs_fstatat",
        "rom_stealth_is_matching_oem_",
        [
            (
                "linux-4.4..4.14-vfs_fstatat",
                "\tif ((flag & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT |\n\t\t      AT_EMPTY_PATH)) != 0)\n\t\tgoto out;",
                "\tif ((flag & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT |\n\t\t      AT_EMPTY_PATH)) != 0)\n\t\tgoto out;\n\tif (unlikely(rom_stealth_is_blocked_name(filename)))\n\t\treturn -ENOENT;\n\tif (unlikely(rom_stealth_is_matching_oem_name(filename))) {\n\t\trom_stealth_fill_oem_kstat(stat);\n\t\treturn 0;\n\t}",
            ),
            (
                "linux-4.4..4.14-vfs_fstatat-upgrade",
                "\tif (unlikely(rom_stealth_is_blocked_name(filename)))\n\t\treturn -ENOENT;",
                "\tif (unlikely(rom_stealth_is_blocked_name(filename)))\n\t\treturn -ENOENT;\n\tif (unlikely(rom_stealth_is_matching_oem_name(filename))) {\n\t\trom_stealth_fill_oem_kstat(stat);\n\t\treturn 0;\n\t}",
            ),
            (
                "linux-4.19..6.1-vfs_statx",
                "\tif ((flags & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT |\n\t\t       AT_EMPTY_PATH | KSTAT_QUERY_FLAGS)) != 0)\n\t\treturn -EINVAL;",
                "\tif ((flags & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT |\n\t\t       AT_EMPTY_PATH | KSTAT_QUERY_FLAGS)) != 0)\n\t\treturn -EINVAL;\n\tif (unlikely(rom_stealth_is_blocked_name(filename)))\n\t\treturn -ENOENT;\n\tif (unlikely(rom_stealth_is_matching_oem_name(filename))) {\n\t\trom_stealth_fill_oem_kstat(stat);\n\t\treturn 0;\n\t}",
            ),
            (
                "linux-6.2+-vfs_statx-filename",
                "\tif (flags & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT | AT_EMPTY_PATH |\n\t\t      AT_STATX_SYNC_TYPE))\n\t\treturn -EINVAL;",
                "\tif (flags & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT | AT_EMPTY_PATH |\n\t\t      AT_STATX_SYNC_TYPE))\n\t\treturn -EINVAL;\n\tif (unlikely(filename && rom_stealth_is_blocked_kpath(filename->name)))\n\t\treturn -ENOENT;\n\tif (unlikely(filename && rom_stealth_is_matching_oem_kpath(filename->name))) {\n\t\trom_stealth_fill_oem_kstat(stat);\n\t\treturn 0;\n\t}",
            ),
            (
                "linux-6.2+-vfs_statx-filename-upgrade",
                "\tif (unlikely(filename && rom_stealth_is_blocked_kpath(filename->name)))\n\t\treturn -ENOENT;",
                "\tif (unlikely(filename && rom_stealth_is_blocked_kpath(filename->name)))\n\t\treturn -ENOENT;\n\tif (unlikely(filename && rom_stealth_is_matching_oem_kpath(filename->name))) {\n\t\trom_stealth_fill_oem_kstat(stat);\n\t\treturn 0;\n\t}",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fs_stat.c.patch",
    ))
    res.append(apply_anchor_variants(
        stat_c,
        "kernel.fs_stat.readlinkat",
        "rom_stealth_is_blocked_name(pathname)",
        [
            (
                "linux-4.4..5.4-readlinkat",
                "\tif (bufsiz <= 0)\n\t\treturn -EINVAL;\n\nretry:\n\terror = user_path_at_empty(dfd, pathname, lookup_flags, &path, &empty);",
                "\tif (bufsiz <= 0)\n\t\treturn -EINVAL;\n\n\tif (unlikely(rom_stealth_is_blocked_name(pathname)))\n\t\treturn -ENOENT;\n\nretry:\n\terror = user_path_at_empty(dfd, pathname, lookup_flags, &path, &empty);",
            ),
            (
                "linux-5.6+-do_readlinkat",
                "\tif (bufsiz <= 0)\n\t\treturn -EINVAL;\n\nretry:\n\terror = user_path_at(dfd, pathname, lookup_flags, &path);",
                "\tif (bufsiz <= 0)\n\t\treturn -EINVAL;\n\n\tif (unlikely(rom_stealth_is_blocked_name(pathname)))\n\t\treturn -ENOENT;\n\nretry:\n\terror = user_path_at(dfd, pathname, lookup_flags, &path);",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fs_stat.c.patch",
    ))

    # 7. fs/statfs.c: block stealth paths & scale per-UID storage/f_fsid in user_statfs
    statfs_c = kdir / "fs/statfs.c"
    res.append(_add_include(statfs_c, "kernel.fs_statfs", "#include <linux/rom_stealth.h>", ["#include <linux/fs.h>"], dry_run))
    res.append(apply_anchor_variants(
        statfs_c,
        "kernel.fs_statfs.statfs",
        "rom_stealth_is_blocked_name(pathname)",
        [
            (
                "linux-4.4..6.1-user_statfs",
                "int user_statfs(const char __user *pathname, struct kstatfs *st)\n{\n\tstruct path path;",
                "int user_statfs(const char __user *pathname, struct kstatfs *st)\n{\n\tstruct path path;\n\tif (unlikely(rom_stealth_is_blocked_name(pathname)))\n\t\treturn -ENOENT;",
            ),
            (
                "linux-4.4-syscall-statfs",
                "SYSCALL_DEFINE2(statfs, const char __user *, pathname, struct statfs __user *, buf)\n{\n\tstruct kstatfs st;\n\tint error = user_statfs(pathname, &st);",
                "SYSCALL_DEFINE2(statfs, const char __user *, pathname, struct statfs __user *, buf)\n{\n\tstruct kstatfs st;\n\tint error;\n\tif (unlikely(rom_stealth_is_blocked_name(pathname)))\n\t\treturn -ENOENT;\n\terror = user_statfs(pathname, &st);",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fs_statfs.c.patch",
    ))
    if statfs_c.is_file() and "vfs_statfs(&path, st);" in statfs_c.read_text(encoding="utf-8", errors="ignore"):
        res.append(apply_anchor_variants(
            statfs_c,
            "kernel.fs_statfs.adjust",
            "rom_stealth_adjust_statfs(pathname, st);",
            [
                (
                    "linux-4.4..6.12-user_statfs-adjust",
                    "\tif (!error) {\n\t\terror = vfs_statfs(&path, st);\n\t\tpath_put(&path);",
                    "\tif (!error) {\n\t\terror = vfs_statfs(&path, st);\n\t\tif (!error)\n\t\t\trom_stealth_adjust_statfs(pathname, st);\n\t\tpath_put(&path);",
                ),
            ],
            dry_run=dry_run,
        ))

    # 8. fs/proc/task_mmu.c & fs/proc/base.c & fs/proc/array.c & fs/proc/uptime.c
    tmmu_c = kdir / "fs/proc/task_mmu.c"
    res.append(_add_include(tmmu_c, "kernel.proc_maps", "#include <linux/rom_stealth.h>", ["#include <linux/mm.h>", "#include <linux/pagewalk.h>", "#include <linux/seq_file.h>"], dry_run))
    res.append(apply_anchor_variants(
        tmmu_c,
        "kernel.proc_maps.vma",
        "rom_stealth_is_hidden_map_file(file)",
        [
            (
                "linux-4.4..5.15-show_map_vma",
                "\tif (file) {\n\t\tstruct inode *inode = file_inode(vma->vm_file);",
                "\tif (file) {\n\t\tstruct inode *inode = file_inode(vma->vm_file);\n\t\tif (unlikely(rom_stealth_is_hidden_map_file(file)))\n\t\t\treturn;",
            ),
            (
                "linux-5.4..6.12-show_map_vma-file",
                "\tif (file) {\n\t\tstruct inode *inode = file_inode(file);",
                "\tif (file) {\n\t\tstruct inode *inode = file_inode(file);\n\t\tif (unlikely(rom_stealth_is_hidden_map_file(file)))\n\t\t\treturn;",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fs_proc_task_mmu.c.patch",
    ))
    if tmmu_c.is_file() and "seq_file_path(m, file," in tmmu_c.read_text(encoding="utf-8", errors="ignore"):
        res.append(apply_anchor_variants(
            tmmu_c,
            "kernel.proc_maps.prop_clean",
            "g_rs_props_dev",
            [
                (
                    "linux-4.4..6.12-show_map_vma-clean-prop",
                    "\tdev_t dev = 0;\n\tconst char *name = NULL;\n\n\tif (file) {\n\t\tstruct inode *inode = file_inode(vma->vm_file);\n\t\tif (unlikely(rom_stealth_is_hidden_map_file(file)))\n\t\t\treturn;",
                    "\tdev_t dev = 0;\n\tconst char *name = NULL;\n\tbool is_rs_prop = false;\n\n\tif (file) {\n\t\tstruct inode *inode = file_inode(vma->vm_file);\n\t\tstruct dentry *rs_d = file->f_path.dentry;\n\t\tif (unlikely(rom_stealth_is_hidden_map_file(file)))\n\t\t\treturn;\n\t\tif (rs_d && rs_d->d_name.name && d_unlinked(rs_d) &&\n\t\t    rs_d->d_name.len > 11 && memcmp(rs_d->d_name.name, \"u:object_r:\", 11) == 0)\n\t\t\tis_rs_prop = true;",
                ),
            ],
            dry_run=dry_run,
        ))

    pbase_c = kdir / "fs/proc/base.c"
    res.append(_add_include(pbase_c, "kernel.proc_map_files", "#include <linux/rom_stealth.h>", ["#include <linux/proc_fs.h>"], dry_run))
    res.append(apply_anchor_variants(
        pbase_c,
        "kernel.proc_map_files.lookup",
        "rom_stealth_is_hidden_map_file(vma->vm_file)",
        [
            (
                "linux-4.4..5.15-proc_map_files_lookup",
                "\tif (vma->vm_file)\n\t\tresult = proc_map_files_instantiate(dir, dentry, task,",
                "\tif (vma->vm_file && !unlikely(rom_stealth_is_hidden_map_file(vma->vm_file)))\n\t\tresult = proc_map_files_instantiate(dir, dentry, task,",
            ),
            (
                "linux-5.16+-proc_map_files_lookup",
                "\tif (vma->vm_file)\n\t\tresult = proc_map_files_instantiate(dentry, task,",
                "\tif (vma->vm_file && !unlikely(rom_stealth_is_hidden_map_file(vma->vm_file)))\n\t\tresult = proc_map_files_instantiate(dentry, task,",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fs_proc_base.c.patch",
    ))

    uptime_c = kdir / "fs/proc/uptime.c"
    res.append(_add_include(uptime_c, "kernel.proc_uptime", "#include <linux/rom_stealth.h>", ["#include <linux/fs.h>"], dry_run))
    res.append(apply_anchor_variants(
        uptime_c,
        "kernel.proc_uptime.offset",
        "stealth_lookup_uptime_off(",
        [
            (
                "linux-4.4..4.14-boottime",
                "\tget_monotonic_boottime(&uptime);",
                "\tget_monotonic_boottime(&uptime);\n\t{\n\t\tu32 _suid = from_kuid(&init_user_ns, current_uid());\n\t\tu64 _uoff = 0;\n\t\tif (_suid >= 10000 && stealth_lookup_uptime_off(_suid, &_uoff))\n\t\t\tuptime.tv_sec += _uoff;\n\t}",
            ),
            (
                "linux-4.19..6.1-ktime_boottime",
                "\tktime_get_boottime_ts64(&uptime);",
                "\tktime_get_boottime_ts64(&uptime);\n\t{\n\t\tu32 _suid = from_kuid(&init_user_ns, current_uid());\n\t\tu64 _uoff = 0;\n\t\tif (_suid >= 10000 && stealth_lookup_uptime_off(_suid, &_uoff))\n\t\t\tuptime.tv_sec += _uoff;\n\t}",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fs_proc_uptime.c.patch",
    ))

    # Note (v39.2): Keep stock TracerPid in fs/proc/array.c. Unconditionally zeroing TracerPid
    # breaks Promon SHIELD / DexGuard self-ptrace canaries (BRImo, Livin' Mandiri).
    arr_c = kdir / "fs/proc/array.c"
    if arr_c.is_file() and "rom_stealth_tracer_pid" in arr_c.read_text(encoding="utf-8", errors="ignore"):
        res.append(apply_anchor_variants(
            arr_c,
            "kernel.proc_tracerpid.revert",
            "/* stock_tracerpid_clean */",
            [
                (
                    "revert-linux-4.4..4.14-task_state",
                    "\t\ttgid, pid_nr_ns(pid, ns), ppid, (from_kuid(&init_user_ns, current_uid()) >= 10000 ? 0 : tpid), /* rom_stealth_tracer_pid */",
                    "\t\ttgid, pid_nr_ns(pid, ns), ppid, tpid, /* stock_tracerpid_clean */",
                ),
                (
                    "revert-linux-4.19+-seq_put_decimal",
                    "\tseq_put_decimal_ull(m, \"\\nTracerPid:\\t\", (from_kuid(&init_user_ns, current_uid()) >= 10000 ? 0 : tpid)); /* rom_stealth_tracer_pid */",
                    "\tseq_put_decimal_ull(m, \"\\nTracerPid:\\t\", tpid); /* stock_tracerpid_clean */",
                ),
            ],
            dry_run=dry_run,
        ))

    # 9. net/unix/af_unix.c: hide abstract @jdwp-control socket from uid >= 10000
    af_unix = kdir / "net/unix/af_unix.c"
    if af_unix.is_file() and "#include <linux/cred.h>" not in af_unix.read_text(encoding="utf-8", errors="ignore"):
        res.append(_add_include(af_unix, "kernel.jdwp_socket.inc", "#include <linux/cred.h>", ["#include <linux/module.h>", "#include <linux/kernel.h>"], dry_run))
    res.append(apply_anchor_variants(
        af_unix,
        "kernel.jdwp_socket",
        "jdwp-control",
        [
            (
                "linux-4.4..5.10-unix_find_other",
                "static struct sock *unix_find_other(struct net *net,\n\t\t\t\t    struct sockaddr_un *sunname, int len,\n\t\t\t\t    int type, unsigned int hash, int *error)\n{",
                "static struct sock *unix_find_other(struct net *net,\n\t\t\t\t    struct sockaddr_un *sunname, int len,\n\t\t\t\t    int type, unsigned int hash, int *error)\n{\n\tif (sunname && len > 1 && sunname->sun_path[0] == 0 &&\n\t    strncmp(sunname->sun_path + 1, \"jdwp-control\", 12) == 0 &&\n\t    from_kuid(&init_user_ns, current_uid()) >= 10000) {\n\t\t*error = -ECONNREFUSED;\n\t\treturn NULL;\n\t}",
            ),
            (
                "linux-6.1+-unix_find_abstract-4arg",
                "static struct sock *unix_find_abstract(struct net *net,\n\t\t\t\t       struct sockaddr_un *sunaddr,\n\t\t\t\t       int addr_len, int type)\n{",
                "static struct sock *unix_find_abstract(struct net *net,\n\t\t\t\t       struct sockaddr_un *sunaddr,\n\t\t\t\t       int addr_len, int type)\n{\n\tif (sunaddr && addr_len > 1 && sunaddr->sun_path[0] == 0 &&\n\t    strncmp(sunaddr->sun_path + 1, \"jdwp-control\", 12) == 0 &&\n\t    from_kuid(&init_user_ns, current_uid()) >= 10000)\n\t\treturn ERR_PTR(-ECONNREFUSED);",
            ),
            (
                "linux-5.18+-unix_find_abstract",
                "static struct sock *unix_find_abstract(struct net *net,\n\t\t\t\t       struct sockaddr_un *sunname, int len,\n\t\t\t\t       int type, unsigned int hash)\n{",
                "static struct sock *unix_find_abstract(struct net *net,\n\t\t\t\t       struct sockaddr_un *sunname, int len,\n\t\t\t\t       int type, unsigned int hash)\n{\n\tif (sunname && len > 1 && sunname->sun_path[0] == 0 &&\n\t    strncmp(sunname->sun_path + 1, \"jdwp-control\", 12) == 0 &&\n\t    from_kuid(&init_user_ns, current_uid()) >= 10000)\n\t\treturn ERR_PTR(-ECONNREFUSED);",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/net_unix_af_unix.c.patch",
    ))

    # 10. kernel/sys.c: prctl(0x53544C50U..54U) bridge + getpriority(PRIO_USER) UID side-channel hide
    sys_c = kdir / "kernel/sys.c"
    res.append(_add_include(sys_c, "kernel.prctl", "#include <linux/rom_stealth.h>", ["#include <linux/syscalls.h>"], dry_run))
    res.append(apply_anchor_variants(
        sys_c,
        "kernel.getpriority_uid",
        "rom_stealth_is_strict_applist_current()",
        [
            (
                "linux-4.4..6.12-getpriority-fresh",
                "\tif (which > PRIO_USER || which < PRIO_PROCESS)\n\t\treturn -EINVAL;",
                "\tif (which > PRIO_USER || which < PRIO_PROCESS)\n\t\treturn -EINVAL;\n\tif (which == PRIO_USER && who >= 10000 &&\n\t    ((u32)who % 100000U) != (from_kuid(&init_user_ns, current_uid()) % 100000U) &&\n\t    (rom_stealth_is_strict_applist_current() ||\n\t     (rom_stealth_is_hide_applist_current() &&\n\t      rom_stealth_is_hidden_pkg_appid((u32)who % 100000U))))\n\t\treturn -ESRCH;",
            ),
            (
                "linux-4.4..6.12-getpriority-upgrade",
                "\tif (which == PRIO_USER && who >= 10000 &&\n\t    rom_stealth_is_hide_applist_current() &&\n\t    ((u32)who % 100000U) != (from_kuid(&init_user_ns, current_uid()) % 100000U) &&\n\t    rom_stealth_is_hidden_pkg_appid((u32)who % 100000U))\n\t\treturn -ESRCH;",
                "\tif (which == PRIO_USER && who >= 10000 &&\n\t    ((u32)who % 100000U) != (from_kuid(&init_user_ns, current_uid()) % 100000U) &&\n\t    (rom_stealth_is_strict_applist_current() ||\n\t     (rom_stealth_is_hide_applist_current() &&\n\t      rom_stealth_is_hidden_pkg_appid((u32)who % 100000U))))\n\t\treturn -ESRCH;",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/kernel_sys.c.patch",
    ))
    if sys_c.is_file() and "SYSCALL_DEFINE3(setpriority" in sys_c.read_text(encoding="utf-8", errors="ignore"):
        res.append(apply_anchor_variants(
            sys_c,
            "kernel.setpriority_uid",
            "rom_stealth_setpriority_uid",
            [
                (
                    "linux-4.4..6.12-setpriority-susfs",
                    "#endif // #ifdef CONFIG_KSU_SUSFS_PRIORITY_UID_FILTER\n\t\t}\n\t\tdo_each_thread(g, p) {",
                    "#endif // #ifdef CONFIG_KSU_SUSFS_PRIORITY_UID_FILTER\n\t\t\tif (who >= 10000 && /* rom_stealth_setpriority_uid */\n\t\t\t    ((u32)who % 100000U) != (from_kuid(&init_user_ns, cred->uid) % 100000U) &&\n\t\t\t    (rom_stealth_is_strict_applist_current() ||\n\t\t\t     (rom_stealth_is_hide_applist_current() &&\n\t\t\t      rom_stealth_is_hidden_pkg_appid((u32)who % 100000U)))) {\n\t\t\t\tfree_uid(user);\n\t\t\t\tgoto out_unlock;\n\t\t\t}\n\t\t}\n\t\tdo_each_thread(g, p) {",
                ),
                (
                    "linux-4.4..6.12-setpriority-plain",
                    "\t\t\tif (!user)\n\t\t\t\tgoto out_unlock;\t/* No processes for this user */\n\t\t}\n\t\tdo_each_thread(g, p) {",
                    "\t\t\tif (!user)\n\t\t\t\tgoto out_unlock;\t/* No processes for this user */\n\t\t\tif (who >= 10000 && /* rom_stealth_setpriority_uid */\n\t\t\t    ((u32)who % 100000U) != (from_kuid(&init_user_ns, cred->uid) % 100000U) &&\n\t\t\t    (rom_stealth_is_strict_applist_current() ||\n\t\t\t     (rom_stealth_is_hide_applist_current() &&\n\t\t\t      rom_stealth_is_hidden_pkg_appid((u32)who % 100000U)))) {\n\t\t\t\tfree_uid(user);\n\t\t\t\tgoto out_unlock;\n\t\t\t}\n\t\t}\n\t\tdo_each_thread(g, p) {",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/kernel_sys.c.patch",
        ))
    res.append(apply_anchor_variants(
        sys_c,
        "kernel.prctl",
        "rom_stealth_get_conf_data_prctl(arg2, arg3)",
        [
            (
                "linux-4.4..6.12-prctl-upgrade-v391",
                "\tif (option == 0x53544C52U)\n\t\treturn rom_stealth_get_uptime_off_prctl(arg2, arg3);",
                "\tif (option == 0x53544C52U)\n\t\treturn rom_stealth_get_uptime_off_prctl(arg2, arg3);\n\tif (option == 0x53544C53U)\n\t\treturn rom_stealth_get_sprop_data_prctl(arg2, arg3);\n\tif (option == 0x53544C54U)\n\t\treturn rom_stealth_get_conf_data_prctl(arg2, arg3);",
            ),
            (
                "linux-4.4..6.12-prctl-upgrade-v39",
                "\tif (option == 0x53544C52U)\n\t\treturn rom_stealth_get_uptime_off_prctl(arg2);",
                "\tif (option == 0x53544C52U)\n\t\treturn rom_stealth_get_uptime_off_prctl(arg2, arg3);\n\tif (option == 0x53544C53U)\n\t\treturn rom_stealth_get_sprop_data_prctl(arg2, arg3);\n\tif (option == 0x53544C54U)\n\t\treturn rom_stealth_get_conf_data_prctl(arg2, arg3);",
            ),
            (
                "linux-4.4..6.12-prctl-upgrade-v33",
                "\tif (option == 0x53544C51U)\n\t\treturn rom_stealth_get_sprop_prctl(arg2, arg3);",
                "\tif (option == 0x53544C51U)\n\t\treturn rom_stealth_get_sprop_prctl(arg2, arg3);\n\tif (option == 0x53544C52U)\n\t\treturn rom_stealth_get_uptime_off_prctl(arg2, arg3);\n\tif (option == 0x53544C53U)\n\t\treturn rom_stealth_get_sprop_data_prctl(arg2, arg3);\n\tif (option == 0x53544C54U)\n\t\treturn rom_stealth_get_conf_data_prctl(arg2, arg3);",
            ),
            (
                "linux-4.4..6.12-prctl-upgrade-v32",
                "\tif (option == 0x53544C50U) {\n\t\tu32 ruid = from_kuid(&init_user_ns, current_uid());\n\t\tif (ruid == 0 || ruid == 1000)\n\t\t\treturn rom_stealth_dev_prctl(arg2, arg3);\n\t\treturn -EINVAL;\n\t}",
                "\tif (option == 0x53544C50U) {\n\t\tu32 ruid = from_kuid(&init_user_ns, current_uid());\n\t\tif (ruid == 0 || ruid == 1000)\n\t\t\treturn rom_stealth_dev_prctl(arg2, arg3);\n\t\treturn -EINVAL;\n\t}\n\tif (option == 0x53544C51U)\n\t\treturn rom_stealth_get_sprop_prctl(arg2, arg3);\n\tif (option == 0x53544C52U)\n\t\treturn rom_stealth_get_uptime_off_prctl(arg2, arg3);\n\tif (option == 0x53544C53U)\n\t\treturn rom_stealth_get_sprop_data_prctl(arg2, arg3);\n\tif (option == 0x53544C54U)\n\t\treturn rom_stealth_get_conf_data_prctl(arg2, arg3);",
            ),
            (
                "linux-4.4..6.12-prctl-fresh",
                "SYSCALL_DEFINE5(prctl, int, option, unsigned long, arg2, unsigned long, arg3,\n\t\tunsigned long, arg4, unsigned long, arg5)\n{",
                "SYSCALL_DEFINE5(prctl, int, option, unsigned long, arg2, unsigned long, arg3,\n\t\tunsigned long, arg4, unsigned long, arg5)\n{\n\tif (option == 0x53544C50U) {\n\t\tu32 ruid = from_kuid(&init_user_ns, current_uid());\n\t\tif (ruid == 0 || ruid == 1000)\n\t\t\treturn rom_stealth_dev_prctl(arg2, arg3);\n\t\treturn -EINVAL;\n\t}\n\tif (option == 0x53544C51U)\n\t\treturn rom_stealth_get_sprop_prctl(arg2, arg3);\n\tif (option == 0x53544C52U)\n\t\treturn rom_stealth_get_uptime_off_prctl(arg2, arg3);\n\tif (option == 0x53544C53U)\n\t\treturn rom_stealth_get_sprop_data_prctl(arg2, arg3);\n\tif (option == 0x53544C54U)\n\t\treturn rom_stealth_get_conf_data_prctl(arg2, arg3);",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/kernel_sys.c.patch",
    ))

    # 11. drivers/base/soc.c & arch/arm64/kernel/cpuinfo.c (per-UID hardware/SoC identity)
    soc_c = kdir / "drivers/base/soc.c"
    res.append(_add_include(soc_c, "kernel.soc_identity", "#include <linux/rom_stealth.h>", ["#include <linux/sys_soc.h>"], dry_run))
    soc_override_block = (
        '\tu32 _suid = from_kuid(&init_user_ns, current_uid());\n'
        '\tif (_suid >= 10000 && attr && attr->attr.name && !strcmp(attr->attr.name, "serial_number")) {\n'
        '\t\tchar _sser[32];\n'
        '\t\tif (stealth_lookup_soc_serial(_suid, _sser, sizeof(_sser))) {\n'
        '\t\t\tu32 _sval = 0;\n'
        '\t\t\tif (kstrtou32(_sser, 16, &_sval) == 0 && _sval > 0)\n'
        '\t\t\t\treturn sprintf(buf, "%u\\n", _sval);\n'
        '\t\t\treturn sprintf(buf, "%s\\n", _sser);\n'
        '\t\t}\n'
        '\t}\n'
        '\tif (_suid >= 10000 && (attr == &dev_attr_machine || attr == &dev_attr_soc_id)) {\n'
        '\t\tchar _hw[96];\n'
        '\t\tif (stealth_lookup_hw(_suid, _hw, sizeof(_hw))) {\n'
        '\t\t\tconst char *_m = NULL, *_id = NULL;\n'
        '\t\t\tif (strstr(_hw, "LAHAINA")) { _m = "LAHAINA"; _id = "415"; }\n'
        '\t\t\telse if (strstr(_hw, "SM8450")) { _m = "SM8450"; _id = "457"; }\n'
        '\t\t\telse if (strstr(_hw, "Tensor")) { _m = "Tensor"; _id = "400"; }\n'
        '\t\t\telse if (strstr(_hw, "Exynos")) { _m = "Exynos 2100"; _id = "9840"; }\n'
        '\t\t\telse if (strstr(_hw, "MT6877")) { _m = "MT6877"; _id = "6877"; }\n'
        '\t\t\telse if (strstr(_hw, "Kirin990")) { _m = "Kirin990"; _id = "3690"; }\n'
        '\t\t\tif (attr == &dev_attr_machine && _m) return sprintf(buf, "%s\\n", _m);\n'
        '\t\t\tif (attr == &dev_attr_soc_id && _id) return sprintf(buf, "%s\\n", _id);\n'
        '\t\t}\n'
        '\t}\n\n'
    )
    res.append(apply_anchor_variants(
        soc_c,
        "kernel.soc_identity",
        "stealth_lookup_hw(",
        [
            (
                "linux-4.4..5.4-soc_info_get",
                "\tstruct soc_device *soc_dev = container_of(dev, struct soc_device, dev);\n\n\tif (attr == &dev_attr_machine)",
                "\tstruct soc_device *soc_dev = container_of(dev, struct soc_device, dev);\n" + soc_override_block + "\tif (attr == &dev_attr_machine)",
            ),
            (
                "linux-5.10..6.12-soc_info_show",
                "\tstruct soc_device *soc_dev = container_of(dev, struct soc_device, dev);\n\tconst char *output;\n\n\tif (attr == &dev_attr_machine)",
                "\tstruct soc_device *soc_dev = container_of(dev, struct soc_device, dev);\n\tconst char *output;\n" + soc_override_block + "\tif (attr == &dev_attr_machine)",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/drivers_base_soc.c.patch",
    ))

    cpuinfo_c = kdir / "arch/arm64/kernel/cpuinfo.c"
    res.append(_add_include(cpuinfo_c, "kernel.arm64_cpuinfo", "#include <linux/rom_stealth.h>", ["#include <linux/cpu.h>", "#include <linux/init.h>"], dry_run))
    res.append(apply_anchor_variants(
        cpuinfo_c,
        "kernel.arm64_cpuinfo.hw",
        "stealth_lookup_hw(",
        [
            (
                "linux-4.4-qcom-cpuinfo",
                "\tif (!arch_read_hardware_id)\n\t\tseq_printf(m, \"Hardware\\t: %s\\n\", machine_name);\n\telse\n\t\tseq_printf(m, \"Hardware\\t: %s\\n\", arch_read_hardware_id());",
                "\t{\n\t\tu32 _suid = from_kuid(&init_user_ns, current_uid());\n\t\tchar _hw[96];\n\t\tif (_suid >= 10000 && stealth_lookup_hw(_suid, _hw, sizeof(_hw)))\n\t\t\tseq_printf(m, \"Hardware\\t: %s\\n\", _hw);\n\t\telse if (!arch_read_hardware_id)\n\t\t\tseq_printf(m, \"Hardware\\t: %s\\n\", machine_name);\n\t\telse\n\t\t\tseq_printf(m, \"Hardware\\t: %s\\n\", arch_read_hardware_id());\n\t}",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/arch_arm64_kernel_cpuinfo.c.patch",
    ))

    # 12. drivers/char/random.c: per-UID /proc/sys/kernel/random/boot_id isolation
    rand_c = kdir / "drivers/char/random.c"
    res.append(_add_include(rand_c, "kernel.boot_id", "#include <linux/rom_stealth.h>", ["#include <linux/random.h>", "#include <linux/utsname.h>"], dry_run))
    res.append(apply_anchor_variants(
        rand_c,
        "kernel.boot_id.proc_do_uuid",
        "stealth_lookup_boot_id(",
        [
            (
                "linux-5.17..6.12-proc_do_uuid",
                "\tuuid = table->data;\n\tif (!uuid) {\n\t\tuuid = tmp_uuid;\n\t\tgenerate_random_uuid(uuid);\n\t} else {",
                "\tuuid = table->data;\n\tif (uuid == sysctl_bootid) {\n\t\tu32 _suid = from_kuid(&init_user_ns, current_uid());\n\t\tchar _bid[48];\n\t\tif (_suid >= 10000 && stealth_lookup_boot_id(_suid, _bid, sizeof(_bid)) && strlen(_bid) >= 32) {\n\t\t\tsnprintf(uuid_string, sizeof(uuid_string), \"%.8s-%.4s-4%.3s-8%.3s-%.12s\",\n\t\t\t\t _bid, _bid + 8, _bid + 12, _bid + 16, _bid + 20);\n\t\t\treturn proc_dostring(&fake_table, 0, buf, lenp, ppos);\n\t\t}\n\t}\n\tif (!uuid) {\n\t\tuuid = tmp_uuid;\n\t\tgenerate_random_uuid(uuid);\n\t} else {",
            ),
            (
                "linux-4.4..5.15-proc_do_uuid",
                "\tuuid = table->data;\n\tif (!uuid) {\n\t\tuuid = tmp_uuid;",
                "\tuuid = table->data;\n\tif (uuid == sysctl_bootid) {\n\t\tu32 _suid = from_kuid(&init_user_ns, current_uid());\n\t\tchar _bid[48];\n\t\tif (_suid >= 10000 && stealth_lookup_boot_id(_suid, _bid, sizeof(_bid)) && strlen(_bid) >= 32) {\n\t\t\tsnprintf((char *)buf, sizeof(buf), \"%.8s-%.4s-4%.3s-8%.3s-%.12s\",\n\t\t\t\t _bid, _bid + 8, _bid + 12, _bid + 16, _bid + 20);\n\t\t\tfake_table.data = buf;\n\t\t\tfake_table.maxlen = sizeof(buf);\n\t\t\treturn proc_dostring(&fake_table, write, buffer, lenp, ppos);\n\t\t}\n\t}\n\tif (!uuid) {\n\t\tuuid = tmp_uuid;",
            ),
        ],
        dry_run=dry_run,
    ))

    # 13. net/core/net-sysfs.c: per-UID /sys/class/net/{wlan0,eth0}/address isolation (Grab libpsec)
    nsys_c = kdir / "net/core/net-sysfs.c"
    if nsys_c.is_file():
        res.append(_add_include(nsys_c, "kernel.net_mac", "#include <linux/rom_stealth.h>", ["#include <linux/netdevice.h>"], dry_run))
        res.append(apply_anchor_variants(
            nsys_c,
            "kernel.net_mac.address_show",
            "stealth_lookup_boot_id(_suid, _bid",
            [
                (
                    "linux-4.4..5.15-address_show",
                    "\tread_lock(&dev_base_lock);\n\tif (dev_isalive(ndev))\n\t\tret = sysfs_format_mac(buf, ndev->dev_addr, ndev->addr_len);",
                    "\tread_lock(&dev_base_lock);\n\tif (dev_isalive(ndev)) {\n\t\tu32 _suid = from_kuid(&init_user_ns, current_uid());\n\t\tchar _bid[48];\n\t\tif (_suid >= 10000 && ndev->addr_len == 6 &&\n\t\t    (!strcmp(ndev->name, \"wlan0\") || !strcmp(ndev->name, \"eth0\")) &&\n\t\t    stealth_lookup_boot_id(_suid, _bid, sizeof(_bid)) && strlen(_bid) >= 12) {\n\t\t\tunsigned char _fmac[6];\n\t\t\tint _i;\n\t\t\tfor (_i = 0; _i < 6; _i++) {\n\t\t\t\tunsigned int _v = 0;\n\t\t\t\tsscanf(_bid + (_i * 2), \"%2x\", &_v);\n\t\t\t\t_fmac[_i] = (unsigned char)_v;\n\t\t\t}\n\t\t\t_fmac[0] = (_fmac[0] & 0xFC) | 0x02;\n\t\t\tret = sysfs_format_mac(buf, _fmac, 6);\n\t\t} else {\n\t\t\tret = sysfs_format_mac(buf, ndev->dev_addr, ndev->addr_len);\n\t\t}\n\t}",
                ),
            ],
            dry_run=dry_run,
        ))

    # 14. net/core/dev_ioctl.c (4.4-5.14) / net/core/dev.c dev_get_mac_address (5.15-6.12+): per-UID SIOCGIFHWADDR MAC isolation
    dio_c = kdir / "net/core/dev_ioctl.c"
    dev_c = kdir / "net/core/dev.c"
    if dio_c.is_file() and "dev_get_mac_address(" in dio_c.read_text(encoding="utf-8", errors="ignore") and dev_c.is_file():
        res.append(_add_include(dev_c, "kernel.net_ioctl_mac", "#include <linux/rom_stealth.h>", ["#include <linux/netdevice.h>"], dry_run))
        res.append(apply_anchor_variants(
            dev_c,
            "kernel.net_ioctl_mac.siocgifhwaddr",
            "stealth_lookup_boot_id(_suid, _bid",
            [
                (
                    "linux-5.15..6.12-dev_get_mac_address",
                    "\tif (!dev->addr_len)\n\t\tmemset(sa->sa_data, 0, size);\n\telse\n\t\tmemcpy(sa->sa_data, dev->dev_addr,\n\t\t       min_t(size_t, size, dev->addr_len));",
                    "\tif (!dev->addr_len)\n\t\tmemset(sa->sa_data, 0, size);\n\telse {\n\t\tu32 _suid = from_kuid(&init_user_ns, current_uid());\n\t\tchar _bid[48];\n\t\tif (_suid >= 10000 && dev->addr_len == 6 &&\n\t\t    (!strcmp(dev->name, \"wlan0\") || !strcmp(dev->name, \"eth0\")) &&\n\t\t    stealth_lookup_boot_id(_suid, _bid, sizeof(_bid)) && strlen(_bid) >= 12) {\n\t\t\tunsigned char _fmac[6];\n\t\t\tint _i;\n\t\t\tfor (_i = 0; _i < 6; _i++) {\n\t\t\t\tunsigned int _v = 0;\n\t\t\t\tsscanf(_bid + (_i * 2), \"%2x\", &_v);\n\t\t\t\t_fmac[_i] = (unsigned char)_v;\n\t\t\t}\n\t\t\t_fmac[0] = (_fmac[0] & 0xFC) | 0x02;\n\t\t\tmemcpy(sa->sa_data, _fmac, 6);\n\t\t} else {\n\t\t\tmemcpy(sa->sa_data, dev->dev_addr,\n\t\t\t       min_t(size_t, size, dev->addr_len));\n\t\t}\n\t}",
                ),
            ],
            dry_run=dry_run,
        ))
    elif dio_c.is_file():
        res.append(_add_include(dio_c, "kernel.net_ioctl_mac", "#include <linux/rom_stealth.h>", ["#include <linux/netdevice.h>"], dry_run))
        res.append(apply_anchor_variants(
            dio_c,
            "kernel.net_ioctl_mac.siocgifhwaddr",
            "stealth_lookup_boot_id(_suid, _bid",
            [
                (
                    "linux-4.4..5.14-siocgifhwaddr",
                    "\tcase SIOCGIFHWADDR:\n\t\tif (!dev->addr_len)\n\t\t\tmemset(ifr->ifr_hwaddr.sa_data, 0,\n\t\t\t       sizeof(ifr->ifr_hwaddr.sa_data));\n\t\telse\n\t\t\tmemcpy(ifr->ifr_hwaddr.sa_data, dev->dev_addr,\n\t\t\t       min(sizeof(ifr->ifr_hwaddr.sa_data),\n\t\t\t\t   (size_t)dev->addr_len));",
                    "\tcase SIOCGIFHWADDR:\n\t\tif (!dev->addr_len)\n\t\t\tmemset(ifr->ifr_hwaddr.sa_data, 0,\n\t\t\t       sizeof(ifr->ifr_hwaddr.sa_data));\n\t\telse {\n\t\t\tu32 _suid = from_kuid(&init_user_ns, current_uid());\n\t\t\tchar _bid[48];\n\t\t\tif (_suid >= 10000 && dev->addr_len == 6 &&\n\t\t\t    (!strcmp(dev->name, \"wlan0\") || !strcmp(dev->name, \"eth0\")) &&\n\t\t\t    stealth_lookup_boot_id(_suid, _bid, sizeof(_bid)) && strlen(_bid) >= 12) {\n\t\t\t\tunsigned char _fmac[6];\n\t\t\t\tint _i;\n\t\t\t\tfor (_i = 0; _i < 6; _i++) {\n\t\t\t\t\tunsigned int _v = 0;\n\t\t\t\t\tsscanf(_bid + (_i * 2), \"%2x\", &_v);\n\t\t\t\t\t_fmac[_i] = (unsigned char)_v;\n\t\t\t\t}\n\t\t\t\t_fmac[0] = (_fmac[0] & 0xFC) | 0x02;\n\t\t\t\tmemcpy(ifr->ifr_hwaddr.sa_data, _fmac, 6);\n\t\t\t} else {\n\t\t\t\tmemcpy(ifr->ifr_hwaddr.sa_data, dev->dev_addr,\n\t\t\t\t       min(sizeof(ifr->ifr_hwaddr.sa_data),\n\t\t\t\t\t   (size_t)dev->addr_len));\n\t\t\t}\n\t\t}",
                ),
            ],
            dry_run=dry_run,
        ))

    # 15. fs/proc/stat.c: per-UID btime isolation (atomic single replacement — never splits braces)
    pstat_c = kdir / "fs/proc/stat.c"
    if pstat_c.is_file():
        res.append(_add_include(pstat_c, "kernel.proc_stat", "#include <linux/rom_stealth.h>", ["#include <linux/proc_fs.h>", "#include <linux/fs.h>"], dry_run))
        res.append(apply_anchor_variants(
            pstat_c,
            "kernel.proc_stat.btime",
            "stealth_lookup_uptime_off(",
            [
                (
                    "linux-4.4..5.4-show_stat-btime",
                    '\tseq_printf(p,\n\t\t"\\nctxt %llu\\n"\n\t\t"btime %lu\\n"\n\t\t"processes %lu\\n"\n\t\t"procs_running %lu\\n"\n\t\t"procs_blocked %lu\\n",\n\t\tnr_context_switches(),\n\t\t(unsigned long)jif,\n\t\ttotal_forks,\n\t\tnr_running(),\n\t\tnr_iowait());',
                    '\t{\n\t\tunsigned long _bt = (unsigned long)jif;\n\t\tu32 _suid = from_kuid(&init_user_ns, current_uid());\n\t\tif (_suid >= 10000) {\n\t\t\tu64 _off = 0;\n\t\t\tif (stealth_lookup_uptime_off(_suid, &_off) && _off > 0 && _bt > (unsigned long)_off)\n\t\t\t\t_bt -= (unsigned long)_off;\n\t\t}\n\t\tseq_printf(p,\n\t\t\t"\\nctxt %llu\\n"\n\t\t\t"btime %lu\\n"\n\t\t\t"processes %lu\\n"\n\t\t\t"procs_running %lu\\n"\n\t\t\t"procs_blocked %lu\\n",\n\t\t\tnr_context_switches(),\n\t\t\t_bt,\n\t\t\ttotal_forks,\n\t\t\tnr_running(),\n\t\t\tnr_iowait());\n\t}',
                ),
                (
                    "linux-5.10..6.12-show_stat-btime-boottime",
                    '\tseq_printf(p,\n\t\t"\\nctxt %llu\\n"\n\t\t"btime %llu\\n"\n\t\t"processes %lu\\n"\n\t\t"procs_running %u\\n"\n\t\t"procs_blocked %u\\n",\n\t\tnr_context_switches(),\n\t\t(unsigned long long)boottime.tv_sec,\n\t\ttotal_forks,\n\t\tnr_running(),\n\t\tnr_iowait());',
                    '\t{\n\t\tunsigned long long _bt = (unsigned long long)boottime.tv_sec;\n\t\tu32 _suid = from_kuid(&init_user_ns, current_uid());\n\t\tif (_suid >= 10000) {\n\t\t\tu64 _off = 0;\n\t\t\tif (stealth_lookup_uptime_off(_suid, &_off) && _off > 0 && _bt > (unsigned long long)_off)\n\t\t\t\t_bt -= (unsigned long long)_off;\n\t\t}\n\t\tseq_printf(p,\n\t\t\t"\\nctxt %llu\\n"\n\t\t\t"btime %llu\\n"\n\t\t\t"processes %lu\\n"\n\t\t\t"procs_running %u\\n"\n\t\t\t"procs_blocked %u\\n",\n\t\t\tnr_context_switches(),\n\t\t\t_bt,\n\t\t\ttotal_forks,\n\t\t\tnr_running(),\n\t\t\tnr_iowait());\n\t}',
                ),
            ],
            dry_run=dry_run,
        ))

    # 16. fs/proc/version.c: dynamically sanitize custom build host/user/compiler from /proc/version for uid >= 10000
    pver_c = kdir / "fs/proc/version.c"
    if pver_c.is_file():
        res.append(_add_include(pver_c, "kernel.proc_version", "#include <linux/cred.h>", ["#include <linux/utsname.h>", "#include <linux/fs.h>"], dry_run))
        res.append(_add_include(pver_c, "kernel.proc_version", "#include <linux/uidgid.h>", ["#include <linux/cred.h>", "#include <linux/utsname.h>"], dry_run))
        res.append(_add_include(pver_c, "kernel.proc_version", "#include <linux/rom_stealth.h>", ["#include <linux/uidgid.h>", "#include <linux/utsname.h>"], dry_run))
        res.append(apply_anchor_variants(
            pver_c,
            "kernel.proc_version.susfs_extern",
            "susfs_is_uname_spoof_buffer_set",
            [
                (
                    "linux-4.4..6.12-version-susfs-extern",
                    "#include <linux/utsname.h>",
                    "#include <linux/utsname.h>\n#ifdef CONFIG_KSU_SUSFS_SPOOF_UNAME\n#include <linux/jump_label.h>\nextern struct static_key_false susfs_is_uname_spoof_buffer_set;\nextern void susfs_spoof_uname(struct new_utsname *tmp);\n#endif",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            pver_c,
            "kernel.proc_version.show",
            "susfs_spoof_uname(&tmp);",
            [
                (
                    "linux-4.4..6.12-version_proc_show-upgrade",
                    '\tif (from_kuid(&init_user_ns, current_uid()) >= 10000U) { /* rom_stealth_clean_version */\n'
                    '\t\tchar _vbuf[256];\n'
                    '\t\trom_stealth_format_proc_version(utsname()->sysname, utsname()->release,\n'
                    '\t\t\t\t\t\tutsname()->version, _vbuf, sizeof(_vbuf));\n'
                    '\t\tseq_puts(m, _vbuf);\n'
                    '\t\treturn 0;\n'
                    '\t}\n'
                    '\tseq_printf(m, linux_proc_banner,\n\t\tutsname()->sysname,\n\t\tutsname()->release,\n\t\tutsname()->version);',
                    '\tstruct new_utsname tmp;\n\n'
                    '\tdown_read(&uts_sem);\n'
                    '\tmemcpy(&tmp, utsname(), sizeof(tmp));\n'
                    '#ifdef CONFIG_KSU_SUSFS_SPOOF_UNAME\n'
                    '\tif (static_branch_likely(&susfs_is_uname_spoof_buffer_set))\n'
                    '\t\tsusfs_spoof_uname(&tmp);\n'
                    '#endif\n'
                    '\tup_read(&uts_sem);\n\n'
                    '\tif (from_kuid(&init_user_ns, current_uid()) >= 10000U) { /* rom_stealth_clean_version */\n'
                    '\t\tchar _vbuf[256];\n'
                    '\t\trom_stealth_format_proc_version(tmp.sysname, tmp.release,\n'
                    '\t\t\t\t\t\ttmp.version, _vbuf, sizeof(_vbuf));\n'
                    '\t\tseq_puts(m, _vbuf);\n'
                    '\t\treturn 0;\n'
                    '\t}\n'
                    '\tseq_printf(m, linux_proc_banner,\n\t\ttmp.sysname,\n\t\ttmp.release,\n\t\ttmp.version);',
                ),
                (
                    "linux-4.4..6.12-version_proc_show",
                    "\tseq_printf(m, linux_proc_banner,\n\t\tutsname()->sysname,\n\t\tutsname()->release,\n\t\tutsname()->version);",
                    '\tstruct new_utsname tmp;\n\n'
                    '\tdown_read(&uts_sem);\n'
                    '\tmemcpy(&tmp, utsname(), sizeof(tmp));\n'
                    '#ifdef CONFIG_KSU_SUSFS_SPOOF_UNAME\n'
                    '\tif (static_branch_likely(&susfs_is_uname_spoof_buffer_set))\n'
                    '\t\tsusfs_spoof_uname(&tmp);\n'
                    '#endif\n'
                    '\tup_read(&uts_sem);\n\n'
                    '\tif (from_kuid(&init_user_ns, current_uid()) >= 10000U) { /* rom_stealth_clean_version */\n'
                    '\t\tchar _vbuf[256];\n'
                    '\t\trom_stealth_format_proc_version(tmp.sysname, tmp.release,\n'
                    '\t\t\t\t\t\ttmp.version, _vbuf, sizeof(_vbuf));\n'
                    '\t\tseq_puts(m, _vbuf);\n'
                    '\t\treturn 0;\n'
                    '\t}\n'
                    '\tseq_printf(m, linux_proc_banner,\n\t\ttmp.sysname,\n\t\ttmp.release,\n\t\ttmp.version);',
                ),
            ],
            dry_run=dry_run,
        ))

    # 17. kernel/sys.c: dynamically sanitize newuname() release/version for uid >= 10000 (consistent with /proc/version)
    res.append(apply_anchor_variants(
        sys_c,
        "kernel.newuname",
        "rom_stealth_clean_uname",
        [
            (
                "linux-4.4..6.12-newuname",
                "SYSCALL_DEFINE1(newuname, struct new_utsname __user *, name)\n{\n\tstruct new_utsname tmp;\n\n\tdown_read(&uts_sem);\n\tmemcpy(&tmp, utsname(), sizeof(tmp));\n\tup_read(&uts_sem);",
                'SYSCALL_DEFINE1(newuname, struct new_utsname __user *, name)\n'
                '{\n'
                '\tstruct new_utsname tmp;\n\n'
                '\tdown_read(&uts_sem);\n'
                '\tmemcpy(&tmp, utsname(), sizeof(tmp));\n'
                '\tup_read(&uts_sem);\n'
                '\tif (from_kuid(&init_user_ns, current_uid()) >= 10000U) { /* rom_stealth_clean_uname */\n'
                '\t\tchar _crel[sizeof(tmp.release)] = {0};\n'
                '\t\tchar _cver[sizeof(tmp.version)] = {0};\n'
                '\t\trom_stealth_sanitize_uts_release(tmp.release, _crel, sizeof(_crel));\n'
                '\t\trom_stealth_sanitize_uts_version(tmp.version, _cver, sizeof(_cver));\n'
                '\t\tmemcpy(tmp.release, _crel, sizeof(tmp.release));\n'
                '\t\tmemcpy(tmp.version, _cver, sizeof(tmp.version));\n'
                '\t}',
            ),
        ],
        dry_run=dry_run,
    ))

    # 18. drivers/soc/qcom/socinfo.c: per-UID /sys/devices/soc0/serial_number isolation
    qcom_soc_c = kdir / "drivers/soc/qcom/socinfo.c"
    if qcom_soc_c.is_file():
        res.append(_add_include(qcom_soc_c, "kernel.qcom_soc_serial", "#include <linux/cred.h>", ["#include <linux/sys_soc.h>", "#include <linux/kernel.h>"], dry_run))
        res.append(_add_include(qcom_soc_c, "kernel.qcom_soc_serial", "#include <linux/uidgid.h>", ["#include <linux/cred.h>", "#include <linux/sys_soc.h>"], dry_run))
        res.append(_add_include(qcom_soc_c, "kernel.qcom_soc_serial", "#include <linux/rom_stealth.h>", ["#include <linux/uidgid.h>", "#include <linux/sys_soc.h>"], dry_run))
        res.append(apply_anchor_variants(
            qcom_soc_c,
            "kernel.qcom_soc_serial.show",
            "stealth_lookup_soc_serial(",
            [
                (
                    "linux-4.4-qcom-msm_get_serial_number",
                    "msm_get_serial_number(struct device *dev,\n\t\t\tstruct device_attribute *attr,\n\t\t\tchar *buf)\n{\n\treturn snprintf(buf, PAGE_SIZE, \"%u\\n\",\n\t\tsocinfo_get_serial_number());\n}",
                    "msm_get_serial_number(struct device *dev,\n\t\t\tstruct device_attribute *attr,\n\t\t\tchar *buf)\n{\n\tu32 _suid = from_kuid(&init_user_ns, current_uid());\n\tchar _sser[32];\n\tif (_suid >= 10000U && stealth_lookup_soc_serial(_suid, _sser, sizeof(_sser))) {\n\t\tu32 _sval = 0;\n\t\tif (kstrtou32(_sser, 16, &_sval) == 0 && _sval > 0)\n\t\t\treturn snprintf(buf, PAGE_SIZE, \"%u\\n\", _sval);\n\t\treturn snprintf(buf, PAGE_SIZE, \"%s\\n\", _sser);\n\t}\n\treturn snprintf(buf, PAGE_SIZE, \"%u\\n\",\n\t\tsocinfo_get_serial_number());\n}",
                ),
            ],
            dry_run=dry_run,
        ))

    # 19. fs/proc/meminfo.c: per-UID RAM total/free/available scaling from stealth_uid_map
    pmem_c = kdir / "fs/proc/meminfo.c"
    if pmem_c.is_file():
        res.append(_add_include(pmem_c, "kernel.proc_meminfo", "#include <linux/cred.h>", ["#include <linux/proc_fs.h>", "#include <linux/fs.h>"], dry_run))
        res.append(_add_include(pmem_c, "kernel.proc_meminfo", "#include <linux/uidgid.h>", ["#include <linux/cred.h>", "#include <linux/proc_fs.h>"], dry_run))
        res.append(_add_include(pmem_c, "kernel.proc_meminfo", "#include <linux/rom_stealth.h>", ["#include <linux/uidgid.h>", "#include <linux/proc_fs.h>"], dry_run))
        res.append(apply_anchor_variants(
            pmem_c,
            "kernel.proc_meminfo.ram",
            "stealth_lookup_ram_mb(",
            [
                (
                    "linux-4.4..5.10-meminfo_proc_show",
                    "\tavailable = si_mem_available();",
                    "\tavailable = si_mem_available();\n"
                    "\t{\n"
                    "\t\tu32 _suid = from_kuid(&init_user_ns, current_uid());\n"
                    "\t\tu32 _ram_mb = 0;\n"
                    "\t\tif (_suid >= 10000U && stealth_lookup_ram_mb(_suid, &_ram_mb) && _ram_mb >= 512 && i.totalram > 0) {\n"
                    "\t\t\tunsigned long _target_pages = ((unsigned long)_ram_mb) << (20 - PAGE_SHIFT);\n"
                    "\t\t\tunsigned long _orig_total = i.totalram;\n"
                    "\t\t\ti.totalram = _target_pages;\n"
                    "\t\t\ti.freeram = (unsigned long)(((u64)i.freeram * _target_pages) / _orig_total);\n"
                    "\t\t\tavailable = (long)(((u64)available * _target_pages) / _orig_total);\n"
                    "\t\t}\n"
                    "\t}",
                ),
            ],
            dry_run=dry_run,
        ))

    # 20. net/ipv4/arp.c: hide gateway router MAC address in /proc/net/arp for isolated profiles
    arp_c = kdir / "net/ipv4/arp.c"
    if arp_c.is_file():
        res.append(_add_include(arp_c, "kernel.proc_net_arp", "#include <linux/cred.h>", ["#include <linux/proc_fs.h>", "#include <linux/netdevice.h>"], dry_run))
        res.append(_add_include(arp_c, "kernel.proc_net_arp", "#include <linux/uidgid.h>", ["#include <linux/cred.h>", "#include <linux/proc_fs.h>"], dry_run))
        res.append(_add_include(arp_c, "kernel.proc_net_arp", "#include <linux/rom_stealth.h>", ["#include <linux/uidgid.h>", "#include <linux/proc_fs.h>"], dry_run))
        res.append(apply_anchor_variants(
            arp_c,
            "kernel.proc_net_arp.show",
            "rom_stealth_hide_arp",
            [
                (
                    "linux-4.4..6.1-arp_seq_show",
                    "\t} else {\n\t\tstruct neigh_seq_state *state = seq->private;",
                    "\t} else {\n"
                    "\t\tu32 _suid = from_kuid(&init_user_ns, current_uid());\n"
                    "\t\tchar _bid[48];\n"
                    "\t\tif (_suid >= 10000U && stealth_lookup_boot_id(_suid, _bid, sizeof(_bid))) /* rom_stealth_hide_arp */\n"
                    "\t\t\treturn 0;\n"
                    "\t\t{\n"
                    "\t\tstruct neigh_seq_state *state = seq->private;",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            arp_c,
            "kernel.proc_net_arp.close",
            "arp_format_neigh_entry(seq, v);\n\t\t}",
            [
                (
                    "linux-4.4..6.1-arp_seq_show_close",
                    "\t\tif (state->flags & NEIGH_SEQ_IS_PNEIGH)\n\t\t\tarp_format_pneigh_entry(seq, v);\n\t\telse\n\t\t\tarp_format_neigh_entry(seq, v);",
                    "\t\tif (state->flags & NEIGH_SEQ_IS_PNEIGH)\n\t\t\tarp_format_pneigh_entry(seq, v);\n\t\telse\n\t\t\tarp_format_neigh_entry(seq, v);\n\t\t}",
                ),
            ],
            dry_run=dry_run,
        ))

    # 21. fs/readdir.c: hide stealth_uid_map & su entries from getdents / getdents64 (handles int on <=5.19 and bool on >=6.1)
    rdir_c = kdir / "fs/readdir.c"
    if rdir_c.is_file():
        res.append(_add_include(rdir_c, "kernel.fs_readdir", "#include <linux/rom_stealth.h>", ["#include <linux/fs.h>"], dry_run))
        filldir_skip_ret = "true" if kver >= (6, 1, 0) else "0"
        res.append(apply_anchor_variants(
            rdir_c,
            "kernel.fs_readdir.filldir",
            "rom_stealth_is_hidden_dirent(NULL, name, namlen)",
            [
                (
                    "linux-4.4..5.19-filldir",
                    "\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn buf->error;\n\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn -EINVAL;\n\td_ino = ino;",
                    f"\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn buf->error;\n\tif (unlikely(rom_stealth_is_hidden_dirent(NULL, name, namlen)))\n\t\treturn {filldir_skip_ret};\n\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn -EINVAL;\n\td_ino = ino;",
                ),
                (
                    "linux-6.1+-bool-filldir-real",
                    "\tint reclen = ALIGN(offsetof(struct linux_dirent, d_name) + namlen + 2,\n\t\tsizeof(long));\n\tint prev_reclen;\n\n\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn false;",
                    "\tint reclen = ALIGN(offsetof(struct linux_dirent, d_name) + namlen + 2,\n\t\tsizeof(long));\n\tint prev_reclen;\n\n\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn false;\n\tif (unlikely(rom_stealth_is_hidden_dirent(NULL, name, namlen)))\n\t\treturn true;",
                ),
                (
                    "linux-6.1+-bool-filldir",
                    "\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn false;\n\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn false;\n\td_ino = ino;",
                    "\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn false;\n\tif (unlikely(rom_stealth_is_hidden_dirent(NULL, name, namlen)))\n\t\treturn true;\n\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn false;\n\td_ino = ino;",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            rdir_c,
            "kernel.fs_readdir.filldir64",
            "/* filldir64 */",
            [
                (
                    "linux-4.4..5.19-filldir64",
                    "\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn buf->error;\n\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn -EINVAL;\n\tdirent = buf->previous;",
                    f"\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn buf->error;\n\tif (unlikely(rom_stealth_is_hidden_dirent(NULL, name, namlen))) /* filldir64 */\n\t\treturn {filldir_skip_ret};\n\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn -EINVAL;\n\tdirent = buf->previous;",
                ),
                (
                    "linux-6.1+-bool-filldir64-real",
                    "\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn false;\n\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn false;\n\tprev_reclen = buf->prev_reclen;",
                    "\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn false;\n\tif (unlikely(rom_stealth_is_hidden_dirent(NULL, name, namlen))) /* filldir64 */\n\t\treturn true;\n\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn false;\n\tprev_reclen = buf->prev_reclen;",
                ),
                (
                    "linux-6.1+-bool-filldir64",
                    "\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn false;\n\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn false;\n\tdirent = buf->previous;",
                    "\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn false;\n\tif (unlikely(rom_stealth_is_hidden_dirent(NULL, name, namlen))) /* filldir64 */\n\t\treturn true;\n\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn false;\n\tdirent = buf->previous;",
                ),
            ],
            dry_run=dry_run,
        ))

    # 22. net/core/rtnetlink.c: per-UID RTM_GETLINK IFLA_ADDRESS + IFLA_PERM_ADDRESS MAC isolation (getifaddrs / NetworkInterface)
    rtnl_c = kdir / "net/core/rtnetlink.c"
    if rtnl_c.is_file():
        res.append(_add_include(rtnl_c, "kernel.rtnetlink_mac", "#include <linux/rom_stealth.h>", ["#include <linux/netdevice.h>"], dry_run))
        res.append(apply_anchor_variants(
            rtnl_c,
            "kernel.rtnetlink_mac.ifla_address",
            "/* rom_stealth_rtnl_mac */",
            [
                (
                    "linux-4.4..6.12-rtnl_fill_ifinfo-addr",
                    "\tif (dev->addr_len) {\n\t\tif (nla_put(skb, IFLA_ADDRESS, dev->addr_len, dev->dev_addr) ||\n\t\t    nla_put(skb, IFLA_BROADCAST, dev->addr_len, dev->broadcast))\n\t\t\tgoto nla_put_failure;\n\t}",
                    "\tif (dev->addr_len) {\n\t\tunsigned char _rs_mac[6];\n\t\tconst void *_rs_addr = dev->dev_addr;\n\t\t/* rom_stealth_rtnl_mac */\n\t\tif (dev->addr_len == 6 &&\n\t\t    stealth_lookup_net_mac(from_kuid(&init_user_ns, current_uid()), dev->name, _rs_mac))\n\t\t\t_rs_addr = _rs_mac;\n\t\tif (nla_put(skb, IFLA_ADDRESS, dev->addr_len, _rs_addr) ||\n\t\t    nla_put(skb, IFLA_BROADCAST, dev->addr_len, dev->broadcast))\n\t\t\tgoto nla_put_failure;\n\t}",
                ),
            ],
            dry_run=dry_run,
        ))
        if "IFLA_PERM_ADDRESS" in rtnl_c.read_text(encoding="utf-8", errors="ignore"):
            res.append(apply_anchor_variants(
                rtnl_c,
                "kernel.rtnetlink_mac.ifla_perm_address",
                "/* rom_stealth_rtnl_perm_mac */",
                [
                    (
                        "linux-5.4..6.12-rtnl_fill_ifinfo-perm-addr",
                        "\tif (memchr_inv(dev->perm_addr, '\\0', dev->addr_len) &&\n\t    nla_put(skb, IFLA_PERM_ADDRESS, dev->addr_len, dev->perm_addr))\n\t\tgoto nla_put_failure;",
                        "\tif (memchr_inv(dev->perm_addr, '\\0', dev->addr_len)) {\n\t\tunsigned char _rs_pmac[6];\n\t\tconst void *_rs_paddr = dev->perm_addr;\n\t\t/* rom_stealth_rtnl_perm_mac */\n\t\tif (dev->addr_len == 6 &&\n\t\t    stealth_lookup_net_mac(from_kuid(&init_user_ns, current_uid()), dev->name, _rs_pmac))\n\t\t\t_rs_paddr = _rs_pmac;\n\t\tif (nla_put(skb, IFLA_PERM_ADDRESS, dev->addr_len, _rs_paddr))\n\t\t\tgoto nla_put_failure;\n\t}",
                    ),
                ],
                dry_run=dry_run,
            ))

    # 23. fs/proc_namespace.c: hide usb-ffs / /adb / magisk / kernelsu mounts from user apps (uid >= 10000)
    pn_c = kdir / "fs/proc_namespace.c"
    if pn_c.is_file():
        res.append(apply_anchor_variants(
            pn_c,
            "kernel.proc_namespace.helper",
            "rom_stealth_hide_mount",
            [
                (
                    "linux-4.4..6.12-proc_namespace-helper",
                    '#include "internal.h"',
                    '#include "internal.h"\n#include <linux/cred.h>\n\nstatic inline bool rom_stealth_hide_mount(const char *dev, const char *mp)\n{\n\tif (from_kuid(&init_user_ns, current_uid()) < 10000U)\n\t\treturn false;\n\tif (dev && (strstr(dev, "magisk") || strstr(dev, "kernelsu") || strstr(dev, "finasu") || strstr(dev, "folkzygisk")))\n\t\treturn true;\n\tif (mp && (strstr(mp, "magisk") || strstr(mp, "kernelsu") || strstr(mp, "finasu") || strstr(mp, "folkzygisk")))\n\t\treturn true;\n\treturn false;\n}',
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            pn_c,
            "kernel.proc_namespace.show_vfsmnt",
            "/* rom_stealth_hide_vfsmnt */",
            [
                (
                    "linux-4.4..6.12-show_vfsmnt",
                    "\tstruct path mnt_path = { .dentry = mnt->mnt_root, .mnt = mnt };\n\tstruct super_block *sb = mnt_path.dentry->d_sb;\n\n\tif (sb->s_op->show_devname) {",
                    "\tstruct path mnt_path = { .dentry = mnt->mnt_root, .mnt = mnt };\n\tstruct super_block *sb = mnt_path.dentry->d_sb;\n\n\t/* rom_stealth_hide_vfsmnt */\n\tif (rom_stealth_hide_mount(r->mnt_devname, mnt->mnt_root ? mnt->mnt_root->d_name.name : NULL))\n\t\treturn SEQ_SKIP;\n\n\tif (sb->s_op->show_devname) {",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            pn_c,
            "kernel.proc_namespace.show_mountinfo",
            "/* rom_stealth_hide_mountinfo */",
            [
                (
                    "linux-4.4..6.12-show_mountinfo",
                    "\tstruct path mnt_path = { .dentry = mnt->mnt_root, .mnt = mnt };\n\tint err = 0;",
                    "\tstruct path mnt_path = { .dentry = mnt->mnt_root, .mnt = mnt };\n\tint err = 0;\n\n\t/* rom_stealth_hide_mountinfo */\n\tif (rom_stealth_hide_mount(r->mnt_devname, mnt->mnt_root ? mnt->mnt_root->d_name.name : NULL))\n\t\treturn SEQ_SKIP;",
                ),
            ],
            dry_run=dry_run,
        ))

    # 24. kernel/time/posix-timers.c: align raw syscall clock_gettime(CLOCK_BOOTTIME*) with per-UID UPTIME_OFF
    ptimers_c = kdir / "kernel/time/posix-timers.c"
    if ptimers_c.is_file():
        res.append(apply_anchor_variants(
            ptimers_c,
            "kernel.posix_timers.flag",
            "int rom_stealth_boottime_hook_present = 1;",
            [
                (
                    "linux-4.4..6.12-after-syscalls-h",
                    "#include <linux/syscalls.h>",
                    "#include <linux/syscalls.h>\n#include <linux/rom_stealth.h>\nint rom_stealth_boottime_hook_present = 1;",
                ),
                (
                    "linux-4.4..6.12-after-time-h",
                    "#include <linux/time.h>",
                    "#include <linux/time.h>\n#include <linux/rom_stealth.h>\nint rom_stealth_boottime_hook_present = 1;",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            ptimers_c,
            "kernel.posix_timers.boottime",
            "rom_stealth_get_boottime_off_for_clock(",
            [
                (
                    "linux-4.4..4.14-clock_gettime",
                    "\terror = kc->clock_get(which_clock, &kernel_tp);\n\n\tif (!error && copy_to_user(tp, &kernel_tp, sizeof (kernel_tp)))",
                    "\terror = kc->clock_get(which_clock, &kernel_tp);\n\tif (!error)\n\t\tkernel_tp.tv_sec += rom_stealth_get_boottime_off_for_clock(which_clock);\n\n\tif (!error && copy_to_user(tp, &kernel_tp, sizeof (kernel_tp)))",
                ),
                (
                    "linux-4.19..5.4-clock_gettime",
                    "\terror = kc->clock_get(which_clock, &kernel_tp);\n\n\tif (!error && put_timespec64(&kernel_tp, tp))",
                    "\terror = kc->clock_get(which_clock, &kernel_tp);\n\tif (!error)\n\t\tkernel_tp.tv_sec += rom_stealth_get_boottime_off_for_clock(which_clock);\n\n\tif (!error && put_timespec64(&kernel_tp, tp))",
                ),
                (
                    "linux-5.10..6.12-clock_gettime",
                    "\terror = kc->clock_get_timespec(which_clock, &kernel_tp);\n\n\tif (!error && put_timespec64(&kernel_tp, tp))",
                    "\terror = kc->clock_get_timespec(which_clock, &kernel_tp);\n\tif (!error)\n\t\tkernel_tp.tv_sec += rom_stealth_get_boottime_off_for_clock(which_clock);\n\n\tif (!error && put_timespec64(&kernel_tp, tp))",
                ),
            ],
            dry_run=dry_run,
        ))
        if "put_old_timespec32(&kernel_tp, tp)" in ptimers_c.read_text(encoding="utf-8", errors="ignore"):
            res.append(apply_anchor_variants(
                ptimers_c,
                "kernel.posix_timers.boottime32",
                "/* rom_stealth_boottime32 */",
                [
                    (
                        "linux-5.4..6.12-clock_gettime32",
                        "\terror = kc->clock_get_timespec(which_clock, &kernel_tp);\n\n\tif (!error && put_old_timespec32(&kernel_tp, tp))",
                        "\terror = kc->clock_get_timespec(which_clock, &kernel_tp);\n\tif (!error) /* rom_stealth_boottime32 */\n\t\tkernel_tp.tv_sec += rom_stealth_get_boottime_off_for_clock(which_clock);\n\n\tif (!error && put_old_timespec32(&kernel_tp, tp))",
                    ),
                ],
                dry_run=dry_run,
            ))

    # 25. net/ipv4/tcp_ipv4.c: hide Frida/ADB local TCP ports in /proc/net/tcp from HIDE_DEV apps
    tcp4_c = kdir / "net/ipv4/tcp_ipv4.c"
    if tcp4_c.is_file():
        res.append(_add_include(tcp4_c, "kernel.proc_net_tcp", "#include <linux/rom_stealth.h>", ["#include <net/tcp.h>"], dry_run))
        res.append(apply_anchor_variants(
            tcp4_c,
            "kernel.proc_net_tcp",
            "/* rom_stealth_hide_tcp4 */",
            [
                (
                    "linux-4.4..6.12-tcp4_seq_show",
                    "\tif (v == SEQ_START_TOKEN) {\n\t\tseq_puts(seq, \"  sl  local_address rem_address   st tx_queue \"\n\t\t\t   \"rx_queue tr tm->when retrnsmt   uid  timeout \"\n\t\t\t   \"inode\");\n\t\tgoto out;\n\t}",
                    "\tif (v == SEQ_START_TOKEN) {\n\t\tseq_puts(seq, \"  sl  local_address rem_address   st tx_queue \"\n\t\t\t   \"rx_queue tr tm->when retrnsmt   uid  timeout \"\n\t\t\t   \"inode\");\n\t\tgoto out;\n\t}\n\t/* rom_stealth_hide_tcp4 */\n\tif (rom_stealth_is_hide_dev_current() && sk->sk_state != TCP_TIME_WAIT && sk->sk_state != TCP_NEW_SYN_RECV) {\n\t\tu16 _rs_sp = inet_sk(sk)->inet_num;\n\t\tu16 _rs_dp = ntohs(inet_sk(sk)->inet_dport);\n\t\tif (_rs_sp == 27042 || _rs_dp == 27042 || _rs_sp == 27043 || _rs_dp == 27043 || _rs_sp == 5555 || _rs_dp == 5555)\n\t\t\treturn SEQ_SKIP;\n\t}",
                ),
            ],
            dry_run=dry_run,
        ))

    # 26. fs/xattr.c: block getxattr/lgetxattr/listxattr on hidden paths & sanitize security.selinux
    xattr_c = kdir / "fs/xattr.c"
    if xattr_c.is_file() and "vfs_getxattr(" in xattr_c.read_text(encoding="utf-8", errors="ignore"):
        res.append(_add_include(xattr_c, "kernel.xattr_stealth", "#include <linux/rom_stealth.h>", ["#include <linux/xattr.h>"], dry_run))
        res.append(apply_anchor_variants(
            xattr_c,
            "kernel.xattr_stealth",
            "rom_stealth_sanitize_selinux_xattr",
            [
                (
                    "linux-4.4..6.1-getxattr",
                    "\terror = vfs_getxattr(d, kname, kvalue, size);\n\tif (error > 0) {",
                    "\terror = vfs_getxattr(d, kname, kvalue, size);\n\tif (error > 0 && strcmp(kname, \"security.selinux\") == 0) {\n\t\tif (size == 0) {\n\t\t\tchar rs_tmp[128];\n\t\t\tssize_t rs_n = vfs_getxattr(d, kname, rs_tmp, sizeof(rs_tmp));\n\t\t\tif (rs_n > 0 && rom_stealth_is_suspicious_selinux_label(rs_tmp, (size_t)rs_n))\n\t\t\t\terror = sizeof(\"u:object_r:system_file:s0\");\n\t\t} else if (kvalue) {\n\t\t\terror = rom_stealth_sanitize_selinux_xattr(kvalue, error, size);\n\t\t}\n\t}\n\tif (error > 0) {",
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            xattr_c,
            "kernel.xattr_path",
            "rom_stealth_is_blocked_name(pathname)",
            [
                (
                    "linux-4.4..6.1-path_getxattr",
                    "\tstruct path path;\n\tssize_t error;\nretry:\n\terror = user_path_at(AT_FDCWD, pathname, lookup_flags, &path);",
                    "\tstruct path path;\n\tssize_t error;\n\tif (rom_stealth_is_blocked_name(pathname))\n\t\treturn -ENOENT;\nretry:\n\terror = user_path_at(AT_FDCWD, pathname, lookup_flags, &path);",
                ),
            ],
            dry_run=dry_run,
        ))

    # 27. fs/notify/inotify/inotify_user.c: block inotify_add_watch on hidden/SUSFS paths
    ino_c = kdir / "fs/notify/inotify/inotify_user.c"
    if ino_c.is_file() and "inotify_find_inode(" in ino_c.read_text(encoding="utf-8", errors="ignore"):
        res.append(_add_include(ino_c, "kernel.inotify_stealth", "#include <linux/rom_stealth.h>", ["#include <linux/inotify.h>"], dry_run))
        res.append(apply_anchor_variants(
            ino_c,
            "kernel.inotify_stealth",
            "rom_stealth_is_blocked_name(pathname)",
            [
                (
                    "linux-4.4..6.1-inotify_add_watch",
                    "\tret = inotify_find_inode(pathname, &path, flags);",
                    "\tif (rom_stealth_is_blocked_name(pathname)) {\n\t\tret = -ENOENT;\n\t\tgoto fput_and_out;\n\t}\n\tret = inotify_find_inode(pathname, &path, flags);",
                ),
            ],
            dry_run=dry_run,
        ))

    # 28. net/unix/af_unix.c: hide adbd/magisk/ksu/frida/stealth UNIX sockets in /proc/net/unix
    unix_c = kdir / "net/unix/af_unix.c"
    if unix_c.is_file() and "unix_seq_show(" in unix_c.read_text(encoding="utf-8", errors="ignore"):
        res.append(_add_include(unix_c, "kernel.proc_net_unix", "#include <linux/rom_stealth.h>", ["#include <linux/seq_file.h>"], dry_run))
        res.append(apply_anchor_variants(
            unix_c,
            "kernel.proc_net_unix",
            "rom_stealth_is_hidden_unix_name",
            [
                (
                    "linux-4.4..6.1-unix_seq_show",
                    "\t\tstruct unix_sock *u = unix_sk(s);\n\t\tunix_state_lock(s);\n\n\t\tseq_printf(seq,",
                    "\t\tstruct unix_sock *u = unix_sk(s);\n\t\tunix_state_lock(s);\n\t\tif (u->addr) {\n\t\t\tint rs_len = u->addr->len - sizeof(short);\n\t\t\tint rs_off = UNIX_ABSTRACT(s) ? 1 : 0;\n\t\t\tif (!UNIX_ABSTRACT(s) && rs_len > 0) rs_len--;\n\t\t\tif (rs_len > rs_off && rom_stealth_is_hidden_unix_name(u->addr->name->sun_path + rs_off, rs_len - rs_off)) {\n\t\t\t\tunix_state_unlock(s);\n\t\t\t\treturn 0;\n\t\t\t}\n\t\t}\n\t\tseq_printf(seq,",
                ),
            ],
            dry_run=dry_run,
        ))

    # 29. net/ipv6/tcp_ipv6.c: hide ADB/Frida ports in /proc/net/tcp6
    tcp6_c = kdir / "net/ipv6/tcp_ipv6.c"
    if tcp6_c.is_file() and "tcp6_seq_show(" in tcp6_c.read_text(encoding="utf-8", errors="ignore"):
        res.append(_add_include(tcp6_c, "kernel.proc_net_tcp6", "#include <linux/rom_stealth.h>", ["#include <linux/seq_file.h>"], dry_run))
        res.append(apply_anchor_variants(
            tcp6_c,
            "kernel.proc_net_tcp6",
            "rom_stealth_is_hidden_tcp_port",
            [
                (
                    "linux-4.4..6.1-tcp6_seq_show",
                    "\tst = seq->private;\n\n\tif (sk->sk_state == TCP_TIME_WAIT)\n\t\tget_timewait6_sock(seq, v, st->num);",
                    "\tst = seq->private;\n\tif (sk->sk_state != TCP_TIME_WAIT && sk->sk_state != TCP_NEW_SYN_RECV && rom_stealth_is_hidden_tcp_port(ntohs(inet_sk(sk)->inet_sport), ntohs(inet_sk(sk)->inet_dport)))\n\t\treturn 0;\n\tif (sk->sk_state == TCP_TIME_WAIT)\n\t\tget_timewait6_sock(seq, v, st->num);",
                ),
            ],
            dry_run=dry_run,
        ))

    # 30. kernel/sys.c: align sysinfo(2) uptime & totalram/freeram with spoofed /proc/uptime & /proc/meminfo
    sys_c = kdir / "kernel/sys.c"
    if sys_c.is_file() and "si_meminfo(info);" in sys_c.read_text(encoding="utf-8", errors="ignore"):
        res.append(apply_anchor_variants(
            sys_c,
            "kernel.sysinfo_stealth",
            "rom_stealth_adjust_sysinfo",
            [
                (
                    "linux-4.4..6.1-do_sysinfo",
                    "\tsi_meminfo(info);\n\tsi_swapinfo(info);",
                    "\tsi_meminfo(info);\n\tsi_swapinfo(info);\n\trom_stealth_adjust_sysinfo(info);",
                ),
            ],
            dry_run=dry_run,
        ))

    # 31. fs/proc/base.c: sanitize /proc/%d/attr/prev and current against root/stealth domains
    base_c = kdir / "fs/proc/base.c"
    if base_c.is_file() and "proc_pid_attr_read(" in base_c.read_text(encoding="utf-8", errors="ignore"):
        res.append(apply_anchor_variants(
            base_c,
            "kernel.proc_attr_stealth",
            "rom_stealth_sanitize_proc_attr",
            [
                (
                    "linux-4.4..6.1-proc_pid_attr_read",
                    "\tput_task_struct(task);\n\tif (length > 0)\n\t\tlength = simple_read_from_buffer(buf, count, ppos, p, length);",
                    "\tput_task_struct(task);\n\tif (length > 0)\n\t\tlength = rom_stealth_sanitize_proc_attr(file->f_path.dentry->d_name.name, p, length);\n\tif (length > 0)\n\t\tlength = simple_read_from_buffer(buf, count, ppos, p, length);",
                ),
            ],
            dry_run=dry_run,
        ))

    # 32. fs/namei.c: differential errno-oracle hardening for mknodat & unlinkat (v39.5, Tokopedia liboecsec_ov.so)
    namei_c = kdir / "fs/namei.c"
    if namei_c.is_file():
        res.append(_add_include(namei_c, "kernel.fs_namei", "#include <linux/rom_stealth.h>", ["#include <linux/fs.h>", "#include <linux/namei.h>"], dry_run))
        res.append(apply_anchor_variants(
            namei_c,
            "kernel.fs_namei.mknodat",
            "rom_stealth_mknodat",
            [
                (
                    "linux-4.4..5.10-mknodat",
                    "\tdentry = user_path_create(dfd, filename, &path, lookup_flags);\n\tif (IS_ERR(dentry))\n\t\treturn PTR_ERR(dentry);",
                    "\tdentry = user_path_create(dfd, filename, &path, lookup_flags);\n\tif (IS_ERR(dentry)) {\n\t\t/* rom_stealth_mknodat */\n\t\tif (PTR_ERR(dentry) == -EEXIST && rom_stealth_is_blocked_name(filename))\n\t\t\treturn -EACCES;\n\t\treturn PTR_ERR(dentry);\n\t}",
                ),
                (
                    "linux-5.15..6.12-do_mknodat",
                    "\tdentry = filename_create(dfd, name, &path, lookup_flags);\n\tif (IS_ERR(dentry)) {\n\t\terror = PTR_ERR(dentry);\n\t\tgoto out_putname;\n\t}",
                    "\tdentry = filename_create(dfd, name, &path, lookup_flags);\n\tif (IS_ERR(dentry)) {\n\t\terror = PTR_ERR(dentry);\n\t\t/* rom_stealth_mknodat */\n\t\tif (error == -EEXIST && rom_stealth_is_blocked_kpath(name->name))\n\t\t\terror = -EACCES;\n\t\tgoto out_putname;\n\t}",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/fs_namei.c.patch",
        ))
        namei_txt = namei_c.read_text(encoding="utf-8", errors="ignore")
        unlink_check = (
            "rom_stealth_is_blocked_kpath(name->name)"
            if "do_unlinkat(int dfd, struct filename *name)" in namei_txt
            else "rom_stealth_is_blocked_name(pathname)"
        )
        res.append(apply_anchor_variants(
            namei_c,
            "kernel.fs_namei.unlinkat",
            "rom_stealth_unlinkat",
            [
                (
                    "linux-4.4..6.12-do_unlinkat",
                    "\t\tinode = dentry->d_inode;\n\t\tif (d_is_negative(dentry))\n\t\t\tgoto slashes;\n\t\tihold(inode);",
                    f"\t\tinode = dentry->d_inode;\n\t\tif (d_is_negative(dentry))\n\t\t\tgoto slashes;\n\t\t/* rom_stealth_unlinkat */\n\t\tif ({unlink_check} ||\n\t\t    rom_stealth_is_hidden_app_inode(inode)) {{\n\t\t\tinode = NULL;\n\t\t\tgoto slashes;\n\t\t}}\n\t\tihold(inode);",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/fs_namei.c.patch",
        ))

    # 33. fs/readdir.c & fs/proc/task_mmu.c: per-UID deterministic inode isolation with SUSFS sus_kstat precedence (v40.0)
    if rdir_c.is_file() and "buf->sb" in rdir_c.read_text(encoding="utf-8", errors="ignore"):
        if "#include <linux/susfs_def.h>" in rdir_c.read_text(encoding="utf-8", errors="ignore"):
            res.append(apply_anchor_variants(
                rdir_c,
                "kernel.fs_readdir.sus_kstat_extern",
                "susfs_is_inode_sus_kstat",
                [
                    (
                        "linux-4.4..6.12-readdir-susfs-extern",
                        "#ifdef CONFIG_KSU_SUSFS\n#include <linux/susfs_def.h>\n#endif // #ifdef CONFIG_KSU_SUSFS",
                        "#ifdef CONFIG_KSU_SUSFS\n#include <linux/susfs_def.h>\n#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT\nextern bool susfs_is_inode_sus_kstat(struct inode *inode, bool *out_is_fuse);\n#endif\n#endif // #ifdef CONFIG_KSU_SUSFS",
                    ),
                ],
                dry_run=dry_run,
                reference_patch=f"{REF_DIR}/fs_readdir.c.patch",
            ))
        res.append(apply_anchor_variants(
            rdir_c,
            "kernel.fs_readdir.adjust_inode",
            "d_ino = (unsigned long)rom_stealth_adjust_inode(buf->sb, ino);",
            [
                (
                    "linux-4.4..6.12-susfs-filldir-upgrade-v40",
                    "#ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\tinode = ilookup(buf->sb, ino);\n\tif (!inode) {\n\t\tgoto orig_flow;\n\t}\n\tif (susfs_is_inode_sus_path(inode)) {\n\t\tiput(inode);\n\t\treturn 0;\n\t}\n\tiput(inode);\norig_flow:\n#endif // #ifdef CONFIG_KSU_SUSFS_SUS_PATH\n#ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\td_ino = (unsigned long)rom_stealth_adjust_inode(buf->sb, ino);\n#endif\n\tdirent = buf->current_dir;\n\tif (__put_user(d_ino, &dirent->d_ino))",
                    "\t{\n\t\tbool rs_skip_ino = false;\n#if defined(CONFIG_KSU_SUSFS_SUS_PATH) || defined(CONFIG_KSU_SUSFS_SUS_KSTAT)\n\t\tinode = ilookup(buf->sb, ino);\n\t\tif (!inode) {\n\t\t\tgoto orig_flow;\n\t\t}\n#ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\t\tif (susfs_is_inode_sus_path(inode)) {\n\t\t\tiput(inode);\n\t\t\treturn 0;\n\t\t}\n#endif\n#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT\n\t\t{\n\t\t\tbool is_fuse = false;\n\t\t\tif (susfs_is_current_app_uid() && susfs_is_inode_sus_kstat(inode, &is_fuse))\n\t\t\t\trs_skip_ino = true;\n\t\t}\n#endif\n\t\tiput(inode);\norig_flow:\n#endif\n\t\tif (!rs_skip_ino)\n\t\t\td_ino = (unsigned long)rom_stealth_adjust_inode(buf->sb, ino);\n\t}\n\tdirent = buf->current_dir;\n\tif (__put_user(d_ino, &dirent->d_ino))",
                ),
                (
                    "linux-4.4..6.12-susfs-filldir-adjust_inode",
                    "#ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\tinode = ilookup(buf->sb, ino);\n\tif (!inode) {\n\t\tgoto orig_flow;\n\t}\n\tif (susfs_is_inode_sus_path(inode)) {\n\t\tiput(inode);\n\t\treturn 0;\n\t}\n\tiput(inode);\norig_flow:\n#endif // #ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\tdirent = buf->current_dir;\n\tif (__put_user(d_ino, &dirent->d_ino))",
                    "\t{\n\t\tbool rs_skip_ino = false;\n#if defined(CONFIG_KSU_SUSFS_SUS_PATH) || defined(CONFIG_KSU_SUSFS_SUS_KSTAT)\n\t\tinode = ilookup(buf->sb, ino);\n\t\tif (!inode) {\n\t\t\tgoto orig_flow;\n\t\t}\n#ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\t\tif (susfs_is_inode_sus_path(inode)) {\n\t\t\tiput(inode);\n\t\t\treturn 0;\n\t\t}\n#endif\n#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT\n\t\t{\n\t\t\tbool is_fuse = false;\n\t\t\tif (susfs_is_current_app_uid() && susfs_is_inode_sus_kstat(inode, &is_fuse))\n\t\t\t\trs_skip_ino = true;\n\t\t}\n#endif\n\t\tiput(inode);\norig_flow:\n#endif\n\t\tif (!rs_skip_ino)\n\t\t\td_ino = (unsigned long)rom_stealth_adjust_inode(buf->sb, ino);\n\t}\n\tdirent = buf->current_dir;\n\tif (__put_user(d_ino, &dirent->d_ino))",
                ),
                (
                    "linux-4.4..6.12-susfs-filldir-origflow-fallback",
                    "orig_flow:\n#endif // #ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\tdirent = buf->current_dir;\n\tif (__put_user(d_ino, &dirent->d_ino))",
                    "orig_flow:\n#endif // #ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\td_ino = (unsigned long)rom_stealth_adjust_inode(buf->sb, ino);\n\tdirent = buf->current_dir;\n\tif (__put_user(d_ino, &dirent->d_ino))",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/fs_readdir.c.patch",
        ))
        res.append(apply_anchor_variants(
            rdir_c,
            "kernel.fs_readdir.adjust_inode64",
            "ino = rom_stealth_adjust_inode(buf->sb, ino);",
            [
                (
                    "linux-4.4..6.12-susfs-filldir64-upgrade-v40",
                    "#ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\tinode = ilookup(buf->sb, ino);\n\tif (!inode) {\n\t\tgoto orig_flow;\n\t}\n\tif (susfs_is_inode_sus_path(inode)) {\n\t\tiput(inode);\n\t\treturn 0;\n\t}\n\tiput(inode);\norig_flow:\n#endif // #ifdef CONFIG_KSU_SUSFS_SUS_PATH\n#ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\tino = rom_stealth_adjust_inode(buf->sb, ino);\n#endif\n\tdirent = buf->current_dir;\n\tif (__put_user(ino, &dirent->d_ino))",
                    "\t{\n\t\tbool rs_skip_ino = false;\n#if defined(CONFIG_KSU_SUSFS_SUS_PATH) || defined(CONFIG_KSU_SUSFS_SUS_KSTAT)\n\t\tinode = ilookup(buf->sb, ino);\n\t\tif (!inode) {\n\t\t\tgoto orig_flow;\n\t\t}\n#ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\t\tif (susfs_is_inode_sus_path(inode)) {\n\t\t\tiput(inode);\n\t\t\treturn 0;\n\t\t}\n#endif\n#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT\n\t\t{\n\t\t\tbool is_fuse = false;\n\t\t\tif (susfs_is_current_app_uid() && susfs_is_inode_sus_kstat(inode, &is_fuse))\n\t\t\t\trs_skip_ino = true;\n\t\t}\n#endif\n\t\tiput(inode);\norig_flow:\n#endif\n\t\tif (!rs_skip_ino)\n\t\t\tino = rom_stealth_adjust_inode(buf->sb, ino);\n\t}\n\tdirent = buf->current_dir;\n\tif (__put_user(ino, &dirent->d_ino))",
                ),
                (
                    "linux-4.4..6.12-susfs-filldir64-adjust_inode",
                    "#ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\tinode = ilookup(buf->sb, ino);\n\tif (!inode) {\n\t\tgoto orig_flow;\n\t}\n\tif (susfs_is_inode_sus_path(inode)) {\n\t\tiput(inode);\n\t\treturn 0;\n\t}\n\tiput(inode);\norig_flow:\n#endif // #ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\tdirent = buf->current_dir;\n\tif (__put_user(ino, &dirent->d_ino))",
                    "\t{\n\t\tbool rs_skip_ino = false;\n#if defined(CONFIG_KSU_SUSFS_SUS_PATH) || defined(CONFIG_KSU_SUSFS_SUS_KSTAT)\n\t\tinode = ilookup(buf->sb, ino);\n\t\tif (!inode) {\n\t\t\tgoto orig_flow;\n\t\t}\n#ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\t\tif (susfs_is_inode_sus_path(inode)) {\n\t\t\tiput(inode);\n\t\t\treturn 0;\n\t\t}\n#endif\n#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT\n\t\t{\n\t\t\tbool is_fuse = false;\n\t\t\tif (susfs_is_current_app_uid() && susfs_is_inode_sus_kstat(inode, &is_fuse))\n\t\t\t\trs_skip_ino = true;\n\t\t}\n#endif\n\t\tiput(inode);\norig_flow:\n#endif\n\t\tif (!rs_skip_ino)\n\t\t\tino = rom_stealth_adjust_inode(buf->sb, ino);\n\t}\n\tdirent = buf->current_dir;\n\tif (__put_user(ino, &dirent->d_ino))",
                ),
                (
                    "linux-4.4..6.12-susfs-filldir64-origflow-fallback",
                    "orig_flow:\n#endif // #ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\tdirent = buf->current_dir;\n\tif (__put_user(ino, &dirent->d_ino))",
                    "orig_flow:\n#endif // #ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\tino = rom_stealth_adjust_inode(buf->sb, ino);\n\tdirent = buf->current_dir;\n\tif (__put_user(ino, &dirent->d_ino))",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/fs_readdir.c.patch",
        ))

    if tmmu_c.is_file():
        tmmu_txt = tmmu_c.read_text(encoding="utf-8", errors="ignore")
        if "susfs_sus_kstat_spoof_show_map_vma" in tmmu_txt:
            res.append(apply_anchor_variants(
                tmmu_c,
                "kernel.proc_maps.sus_kstat_extern",
                "extern bool susfs_is_inode_sus_kstat",
                [
                    (
                        "linux-4.4..6.12-task_mmu-sus_kstat-extern",
                        "#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT\nextern void susfs_sus_kstat_spoof_show_map_vma(struct inode *inode, dev_t *out_dev, unsigned long *out_ino);",
                        "#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT\nextern bool susfs_is_inode_sus_kstat(struct inode *inode, bool *out_is_fuse);\nextern void susfs_sus_kstat_spoof_show_map_vma(struct inode *inode, dev_t *out_dev, unsigned long *out_ino);",
                    ),
                ],
                dry_run=dry_run,
                reference_patch=f"{REF_DIR}/fs_proc_task_mmu.c.patch",
            ))
        if "susfs_sus_kstat_spoof_show_map_vma" in tmmu_txt or "ino = inode->i_ino;" in tmmu_txt or "rom_stealth_adjust_inode" in tmmu_txt:
            res.append(apply_anchor_variants(
                tmmu_c,
                "kernel.proc_maps.adjust_inode",
                "rs_kstat_spoofed",
                [
                    (
                        "linux-4.4..6.12-show_map_vma-susfs-upgrade-v40",
                        "#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT\n\t\tsusfs_sus_kstat_spoof_show_map_vma(inode, &dev, &ino);\n#endif\n\t\tif (!is_rs_prop)\n\t\t\tino = rom_stealth_adjust_inode(inode->i_sb, ino);",
                        "#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT\n\t\t{\n\t\t\tbool rs_kstat_spoofed = false;\n\t\t\tbool is_fuse = false;\n\t\t\tif (susfs_is_current_app_uid() && susfs_is_inode_sus_kstat(inode, &is_fuse))\n\t\t\t\trs_kstat_spoofed = true;\n\t\t\tsusfs_sus_kstat_spoof_show_map_vma(inode, &dev, &ino);\n\t\t\tif (!is_rs_prop && !rs_kstat_spoofed)\n\t\t\t\tino = rom_stealth_adjust_inode(inode->i_sb, ino);\n\t\t}\n#else\n\t\tif (!is_rs_prop)\n\t\t\tino = rom_stealth_adjust_inode(inode->i_sb, ino);\n#endif",
                    ),
                    (
                        "linux-4.4..6.12-show_map_vma-susfs-adjust_inode",
                        "#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT\n\t\tsusfs_sus_kstat_spoof_show_map_vma(inode, &dev, &ino);\n#endif",
                        "#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT\n\t\t{\n\t\t\tbool rs_kstat_spoofed = false;\n\t\t\tbool is_fuse = false;\n\t\t\tif (susfs_is_current_app_uid() && susfs_is_inode_sus_kstat(inode, &is_fuse))\n\t\t\t\trs_kstat_spoofed = true;\n\t\t\tsusfs_sus_kstat_spoof_show_map_vma(inode, &dev, &ino);\n\t\t\tif (!is_rs_prop && !rs_kstat_spoofed)\n\t\t\t\tino = rom_stealth_adjust_inode(inode->i_sb, ino);\n\t\t}\n#else\n\t\tif (!is_rs_prop)\n\t\t\tino = rom_stealth_adjust_inode(inode->i_sb, ino);\n#endif",
                    ),
                    (
                        "linux-4.4..6.12-show_map_vma-adjust_inode",
                        "\t\tdev = inode->i_sb->s_dev;\n\t\tino = inode->i_ino;",
                        "\t\tdev = inode->i_sb->s_dev;\n\t\tino = rom_stealth_adjust_inode(inode->i_sb, inode->i_ino); /* rs_kstat_spoofed n/a */",
                    ),
                ],
                dry_run=dry_run,
                reference_patch=f"{REF_DIR}/fs_proc_task_mmu.c.patch",
            ))

    # 34. drivers/mmc/core/mmc.c & sd.c: per-UID 128-bit eMMC/SD CID isolation (v39.6, Grab libpsec.so)
    mmc_cid_replacement = (
        "static ssize_t mmc_cid_show(struct device *dev, struct device_attribute *attr, char *buf)\n"
        "{\n"
        "\tstruct mmc_card *card = mmc_dev_to_card(dev);\n"
        "\tu32 cid[4];\n\n"
        "\tif (rom_stealth_get_mmc_cid(from_kuid(&init_user_ns, current_uid()), cid))\n"
        "\t\treturn snprintf(buf, PAGE_SIZE, \"%08x%08x%08x%08x\\n\", cid[0], cid[1], cid[2], cid[3]);\n"
        "\treturn snprintf(buf, PAGE_SIZE, \"%08x%08x%08x%08x\\n\", card->raw_cid[0], card->raw_cid[1],\n"
        "\t\tcard->raw_cid[2], card->raw_cid[3]);\n"
        "}\n"
        "static DEVICE_ATTR(cid, S_IRUGO, mmc_cid_show, NULL);"
    )
    for rel_mmc, comp_mmc, ref_mmc in [
        ("drivers/mmc/core/mmc.c", "kernel.mmc_cid", "drivers_mmc_core_mmc.c.patch"),
        ("drivers/mmc/core/sd.c", "kernel.sd_cid", "drivers_mmc_core_sd.c.patch"),
    ]:
        mmc_p = kdir / rel_mmc
        if mmc_p.is_file():
            res.append(_add_include(mmc_p, comp_mmc, "#include <linux/cred.h>", ["#include <linux/slab.h>", "#include <linux/err.h>"], dry_run))
            res.append(_add_include(mmc_p, comp_mmc, "#include <linux/rom_stealth.h>", ["#include <linux/cred.h>", "#include <linux/slab.h>"], dry_run))
            res.append(apply_anchor_variants(
                mmc_p,
                comp_mmc,
                "rom_stealth_get_mmc_cid",
                [
                    (
                        "linux-4.4..6.12-mmc_dev_attr_cid",
                        "MMC_DEV_ATTR(cid, \"%08x%08x%08x%08x\\n\", card->raw_cid[0], card->raw_cid[1],\n\tcard->raw_cid[2], card->raw_cid[3]);",
                        mmc_cid_replacement,
                    ),
                ],
                dry_run=dry_run,
                reference_patch=f"{REF_DIR}/{ref_mmc}",
            ))

    # 35. drivers/block/loop.c: hide suspicious loop backing_file paths (v39.6, Grab libpsec.so)
    loop_c = kdir / "drivers/block/loop.c"
    if loop_c.is_file():
        res.append(apply_anchor_variants(
            loop_c,
            "kernel.loop_backing_file",
            "rom_stealth_loop_backing",
            [
                (
                    "linux-4.4..5.10-loop_attr_backing_file_show",
                    "\tif (IS_ERR_OR_NULL(p))\n\t\tret = PTR_ERR(p);\n\telse {\n\t\tret = strlen(p);",
                    "\tif (IS_ERR_OR_NULL(p))\n\t\tret = PTR_ERR(p);\n\telse {\n\t\t/* rom_stealth_loop_backing */\n\t\tif ((from_kuid(&init_user_ns, current_uid()) % 100000U) >= 10000U &&\n\t\t    (strstr(p, \"/data/adb\") || strstr(p, \"magisk\") ||\n\t\t     strstr(p, \"kernelsu\") || strstr(p, \"bakasu\") || strstr(p, \"finasu\") || strstr(p, \"folkzygisk\") ||\n\t\t     strstr(p, \"apatch\") || strstr(p, \"modules\") ||\n\t\t     strstr(p, \"stealth\")))\n\t\t\treturn -ENOENT;\n\t\tret = strlen(p);",
                ),
                (
                    "linux-5.15..6.12-loop_attr_backing_file_show-sysfs_emit",
                    "\tif (IS_ERR_OR_NULL(p))\n\t\tret = PTR_ERR(p);\n\telse {\n\t\tret = sysfs_emit(buf, \"%s\\n\", p);",
                    "\tif (IS_ERR_OR_NULL(p))\n\t\tret = PTR_ERR(p);\n\telse {\n\t\t/* rom_stealth_loop_backing */\n\t\tif ((from_kuid(&init_user_ns, current_uid()) % 100000U) >= 10000U &&\n\t\t    (strstr(p, \"/data/adb\") || strstr(p, \"magisk\") ||\n\t\t     strstr(p, \"kernelsu\") || strstr(p, \"bakasu\") || strstr(p, \"finasu\") || strstr(p, \"folkzygisk\") ||\n\t\t     strstr(p, \"apatch\") || strstr(p, \"modules\") ||\n\t\t     strstr(p, \"stealth\")))\n\t\t\treturn -ENOENT;\n\t\tret = sysfs_emit(buf, \"%s\\n\", p);",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/drivers_block_loop.c.patch",
        ))

    # 36. fs/proc/array.c: hide PID 1 (init) zygisk* TracerPid from app UIDs >= 10000
    # Keeps stock TracerPid for all non-init processes so self-ptrace checks remain intact.
    if arr_c.is_file() and "ptrace_parent(p)" in arr_c.read_text(encoding="utf-8", errors="ignore"):
        res.append(apply_anchor_variants(
            arr_c,
            "kernel.proc_array.init_zygisk_tracer",
            "rom_stealth_hide_init_zygisk_tracer",
            [
                (
                    "linux-4.4..4.14-task_state-tpid",
                    "\t\ttracer = ptrace_parent(p);\n\t\tif (tracer)\n\t\t\ttpid = task_pid_nr_ns(tracer, ns);",
                    "\t\ttracer = ptrace_parent(p);\n\t\tif (tracer) {\n\t\t\ttpid = task_pid_nr_ns(tracer, ns);\n\t\t\t/* rom_stealth_hide_init_zygisk_tracer */\n\t\t\tif (task_pid_nr(p) == 1 &&\n\t\t\t    strncmp(tracer->comm, \"zygisk\", 6) == 0 &&\n\t\t\t    from_kuid(&init_user_ns, current_uid()) >= 10000U)\n\t\t\t\ttpid = 0;\n\t\t}",
                ),
                (
                    "linux-4.19..6.12-task_state-tpid",
                    "\t\ttracer = ptrace_parent(p);\n\t\tif (tracer) {\n\t\t\ttpid = task_pid_nr_ns(tracer, ns);",
                    "\t\ttracer = ptrace_parent(p);\n\t\tif (tracer) {\n\t\t\ttpid = task_pid_nr_ns(tracer, ns);\n\t\t\t/* rom_stealth_hide_init_zygisk_tracer */\n\t\t\tif (task_pid_nr(p) == 1 &&\n\t\t\t    strncmp(tracer->comm, \"zygisk\", 6) == 0 &&\n\t\t\t    from_kuid(&init_user_ns, current_uid()) >= 10000U)\n\t\t\t\ttpid = 0;",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/fs_proc_array.c.patch",
        ))

    # 37. fs/proc/task_mmu.c: handle 16KB-ELF alignment tail (<=16 kB) on r-xp webview.apk on 4KB kernels
    if tmmu_c.is_file() and 'Anonymous:      %8lu kB' in tmmu_c.read_text(encoding="utf-8", errors="ignore"):
        res.append(apply_anchor_variants(
            tmmu_c,
            "kernel.proc_smaps.webview_16k_align",
            'memcmp(qn->name, "webview.apk", 11)',
            [
                (
                    "linux-4.4..5.4-show_smap-webview-align",
                    '\tif (!rollup_mode || last_vma)\n\t\tseq_printf(m,\n\t\t\t   "Rss:            %8lu kB\\n"',
                    '\tif (!rollup_mode && vma->vm_file &&\n\t    (vma->vm_flags & (VM_EXEC | VM_WRITE)) == VM_EXEC &&\n\t    mss->anonymous > 0 && mss->anonymous <= (16UL << 10) &&\n\t    from_kuid(&init_user_ns, current_uid()) >= 10000U) {\n\t\tconst struct qstr *qn = &vma->vm_file->f_path.dentry->d_name;\n\t\tif (qn->len == 11 && memcmp(qn->name, "webview.apk", 11) == 0) {\n\t\t\tunsigned long adj = mss->anonymous;\n\t\t\tmss->anonymous = 0;\n\t\t\tif (mss->private_dirty >= adj) {\n\t\t\t\tmss->private_dirty -= adj;\n\t\t\t\tmss->private_clean += adj;\n\t\t\t}\n\t\t}\n\t}\n\n\tif (!rollup_mode || last_vma)\n\t\tseq_printf(m,\n\t\t\t   "Rss:            %8lu kB\\n"',
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/fs_proc_task_mmu.c.patch",
        ))

    # 38. FinaSU selinux_hide_auto.c hardening (constant-time post-lookup + dynamic policydb perm masking on <4.17)
    finasu_sh = None
    for cand in (
        kdir / "KernelSU/kernel/feature/selinux_hide/selinux_hide_auto.c",
        kdir / "drivers/kernelsu/feature/selinux_hide/selinux_hide_auto.c",
    ):
        if cand.is_file():
            finasu_sh = cand
            break
    if finasu_sh is not None:
        res.append(apply_anchor_variants(
            finasu_sh,
            "kernel.finasu.selinux_hide.helpers",
            "ksu_find_perm_bit",
            [
                (
                    "finasu-v2.2.3-selinux_hide-helpers",
                    "static ssize_t my_write_context(struct file *file, char *buf, size_t size)",
                    (
                        "static u32 ksu_find_perm_bit(struct policydb *p, u16 tclass, const char *perm_name)\n"
                        "{\n"
                        "    struct class_datum *cladatum;\n"
                        "    struct perm_datum *pd;\n"
                        "    if (!p || tclass == 0 || tclass > p->p_classes.nprim)\n"
                        "        return 0;\n"
                        "    cladatum = p->class_val_to_struct[tclass - 1];\n"
                        "    if (!cladatum)\n"
                        "        return 0;\n"
                        "    pd = hashtab_search(cladatum->permissions.table, (char *)perm_name);\n"
                        "    if (!pd && cladatum->comdatum)\n"
                        "        pd = hashtab_search(cladatum->comdatum->permissions.table, (char *)perm_name);\n"
                        "    if (!pd || pd->value == 0 || pd->value > 32)\n"
                        "        return 0;\n"
                        "    return 1U << (pd->value - 1);\n"
                        "}\n\n"
                        "static bool ksu_is_hidden_nonstock_ctx(const char *ctx, size_t len)\n"
                        "{\n"
                        "    if (!ctx || !len)\n"
                        "        return false;\n"
                        "    if (strnstr(ctx, \":adbroot:\", len) ||\n"
                        "        strnstr(ctx, \":adbroot_exec:\", len) ||\n"
                        "        strnstr(ctx, \":adbroot_service:\", len) ||\n"
                        "        strnstr(ctx, \":adbroot_data_file:\", len))\n"
                        "        return true;\n"
                        "    return false;\n"
                        "}\n\n"
                        "static ssize_t my_write_context(struct file *file, char *buf, size_t size)"
                    ),
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/finasu_selinux_hide_auto.c.patch",
        ))
        res.append(apply_anchor_variants(
            finasu_sh,
            "kernel.finasu.selinux_hide.context_adbroot",
            "if (ksu_is_hidden_nonstock_ctx(buf, size))",
            [
                (
                    "finasu-v2.2.3-my_write_context-post-lookup",
                    "    length = ksu_security_context_to_sid(backup_policydb, backup_sidtab, buf, size, &sid, SECSID_NULL, GFP_KERNEL, NULL,\n                                         NULL);\n    if (length)\n        goto out;",
                    "    length = ksu_security_context_to_sid(backup_policydb, backup_sidtab, buf, size, &sid, SECSID_NULL, GFP_KERNEL, NULL,\n                                         NULL);\n    if (length)\n        goto out;\n    if (ksu_is_hidden_nonstock_ctx(buf, size)) {\n        length = -EINVAL;\n        goto out;\n    }",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/finasu_selinux_hide_auto.c.patch",
        ))
        res.append(apply_anchor_variants(
            finasu_sh,
            "kernel.finasu.selinux_hide.dirty_sepolicy",
            'ksu_find_perm_bit(backup_policydb, tclass, "execmod")',
            [
                (
                    "finasu-v2.2.3-my_write_access-legacy-mask",
                    "    ksu_security_compute_av_user(backup_policydb, backup_sidtab, ssid, tsid, tclass, &avd);",
                    (
                        "    if (ksu_is_hidden_nonstock_ctx(scon, sconlen) || ksu_is_hidden_nonstock_ctx(tcon, tconlen)) {\n"
                        "        length = -EINVAL;\n"
                        "        goto out;\n"
                        "    }\n\n"
                        "    ksu_security_compute_av_user(backup_policydb, backup_sidtab, ssid, tsid, tclass, &avd);\n"
                        "    if (backup_policydb && tclass > 0 && tclass <= backup_policydb->p_classes.nprim) {\n"
                        "        const char *cname = sym_name(backup_policydb, SYM_CLASSES, tclass - 1);\n"
                        "        if (cname) {\n"
                        "            if (strcmp(cname, \"process\") == 0 &&\n"
                        "                strnstr(scon, \":system_server:\", sconlen) &&\n"
                        "                strnstr(tcon, \":system_server:\", tconlen)) {\n"
                        "                avd.allowed &= ~ksu_find_perm_bit(backup_policydb, tclass, \"execmem\");\n"
                        "            }\n"
                        "            if (strnstr(scon, \":zygote:\", sconlen)) {\n"
                        "                if (strnstr(tcon, \":adb_data_file:\", tconlen))\n"
                        "                    avd.allowed = 0;\n"
                        "                else if (strcmp(cname, \"file\") == 0 && strnstr(tcon, \":system_lib_file:\", tconlen))\n"
                        "                    avd.allowed &= ~ksu_find_perm_bit(backup_policydb, tclass, \"execmod\");\n"
                        "            }\n"
                        "        }\n"
                        "    }"
                    ),
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/finasu_selinux_hide_auto.c.patch",
        ))
        res.append(apply_anchor_variants(
            finasu_sh,
            "kernel.finasu.selinux_hide.setprocattr_adbroot",
            "if (ksu_is_hidden_nonstock_ctx((const char *)value, size))\n            return -EINVAL;",
            [
                (
                    "finasu-v2.2.3-setprocattr-post-lookup",
                    "        error = security_context_to_sid_live(value, size, &sid);\n        if (error) {\n            return error;\n        }",
                    "        error = security_context_to_sid_live(value, size, &sid);\n        if (error) {\n            return error;\n        }\n        if (ksu_is_hidden_nonstock_ctx((const char *)value, size))\n            return -EINVAL;",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/finasu_selinux_hide_auto.c.patch",
        ))
        res.append(apply_anchor_variants(
            finasu_sh,
            "kernel.finasu.selinux_hide.setxattr_adbroot",
            "if (!rc && value && size && ksu_is_hidden_nonstock_ctx((const char *)value, size))",
            [
                (
                    "finasu-v2.2.3-setxattr-post-lookup",
                    "    // Keep context parsing after native relabelfrom check\n    rc = security_context_to_sid_live(value, size, &newsid);",
                    "    // Keep context parsing after native relabelfrom check\n    rc = security_context_to_sid_live(value, size, &newsid);\n    if (!rc && value && size && ksu_is_hidden_nonstock_ctx((const char *)value, size))\n        rc = -EINVAL;",
                ),
            ],
            dry_run=dry_run,
            reference_patch=f"{REF_DIR}/finasu_selinux_hide_auto.c.patch",
        ))

    # 39. FinaSU avc_spoof.c deduplication under CONFIG_KSU_SUSFS
    finasu_avc = None
    for cand in (
        kdir / "KernelSU/kernel/feature/avc_spoof.c",
        kdir / "drivers/kernelsu/feature/avc_spoof.c",
    ):
        if cand.is_file():
            finasu_avc = cand
            break
    if finasu_avc is not None:
        res.append(apply_anchor_variants(
            finasu_avc,
            "kernel.finasu.avc_spoof.dedup_set",
            "delegated to inline SUSFS enable_avc_log_spoofing",
            [
                (
                    "finasu-v2.2.3-avc_spoof-set",
                    "    if (READ_ONCE(avc_spoof_enabled))\n        return 0;",
                    '    if (READ_ONCE(avc_spoof_enabled))\n        return 0;\n#ifdef CONFIG_KSU_SUSFS\n    /* SUSFS owns inline SELinux AVC log spoofing without kprobe overhead. */\n    pr_info("avc_spoof: delegated to inline SUSFS enable_avc_log_spoofing\\n");\n    return 0;\n#endif',
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            finasu_avc,
            "kernel.finasu.avc_spoof.dedup_init",
            "skipped kprobe (owned inline by SUSFS)",
            [
                (
                    "finasu-v2.2.3-avc_spoof-init",
                    'void __init ksu_avc_spoof_init(void)\n{\n    int ret = register_kprobe(&avc_spoof_probe);\n\n    if (ret) {\n        pr_warn("avc_spoof: probe unavailable: %d\\n", ret);\n        return;\n    }\n    ret = ksu_register_feature_handler(&avc_spoof_handler);\n    if (ret) {\n        unregister_kprobe(&avc_spoof_probe);\n        return;\n    }\n    avc_spoof_registered = true;\n}',
                    'void __init ksu_avc_spoof_init(void)\n{\n#ifdef CONFIG_KSU_SUSFS\n    int ret = ksu_register_feature_handler(&avc_spoof_handler);\n    if (!ret)\n        avc_spoof_registered = true;\n    pr_info("avc_spoof: skipped kprobe (owned inline by SUSFS)\\n");\n    return;\n#else\n    int ret = register_kprobe(&avc_spoof_probe);\n\n    if (ret) {\n        pr_warn("avc_spoof: probe unavailable: %d\\n", ret);\n        return;\n    }\n    ret = ksu_register_feature_handler(&avc_spoof_handler);\n    if (ret) {\n        unregister_kprobe(&avc_spoof_probe);\n        return;\n    }\n    avc_spoof_registered = true;\n#endif\n}',
                ),
            ],
            dry_run=dry_run,
        ))

    return res


def audit_kernel(env: AospEnvironment) -> List[PatchResult]:
    if not env.kernel_dir or not env.kernel_dir.is_dir():
        return [PatchResult("kernel", "kernel/", "MISSING", "Kernel directory not found")]
    kdir = env.kernel_dir
    res = [
        audit_marker(kdir / "include/linux/rom_stealth.h", "kernel.core", "rom_stealth_maybe_wrap_prop_file"),
        audit_marker(kdir / "mm/rom_stealth_prop.c", "kernel.core.uid", "file_inode(nf)->i_uid = GLOBAL_ROOT_UID"),
        audit_marker(kdir / "mm/rom_stealth_prop.c", "kernel.core.mode", "file_inode(nf)->i_mode = S_IFREG | 0444"),
        audit_marker(kdir / "mm/rom_stealth_prop.c", "kernel.core.buildprop_shadow", "rs_wrap_buildprop_shadow"),
        audit_marker(kdir / "mm/rom_stealth_prop.c", "kernel.core.prop_area_trie", "rs_patch_prop_area_trie"),
        audit_marker(kdir / "mm/rom_stealth_prop.c", "kernel.core.iso_storage", "rom_stealth_is_iso_storage_current"),
        audit_marker(kdir / "mm/rom_stealth_prop.c", "kernel.core.strict_applist", "rom_stealth_is_strict_applist_current"),
        audit_marker(kdir / "mm/rom_stealth_prop.c", "kernel.core.statfs_scale", "rom_stealth_adjust_statfs"),
        audit_marker(kdir / "mm/rom_stealth_prop.c", "kernel.core.hw_vfs_block", "rs_is_hw_fingerprint_kpath"),
        audit_marker(kdir / "mm/rom_stealth_prop.c", "kernel.core.oem_markers", "rom_stealth_fill_oem_kstat"),
        audit_marker(kdir / "mm/rom_stealth_prop.c", "kernel.core.net_mac", "stealth_lookup_net_mac"),
        audit_marker(kdir / "mm/rom_stealth_prop.c", "kernel.core.sprop_prctl", "rom_stealth_get_sprop_prctl"),
        audit_marker(kdir / "mm/rom_stealth_prop.c", "kernel.core.uptime_prctl", "rom_stealth_get_uptime_off_prctl"),
        audit_marker(kdir / "mm/rom_stealth_prop.c", "kernel.core.boottime_clock", "rom_stealth_get_boottime_off_for_clock"),
        audit_marker(kdir / "mm/rom_stealth_prop.c", "kernel.core.adjust_inode", "rom_stealth_adjust_inode"),
        audit_marker(kdir / "mm/rom_stealth_prop.c", "kernel.core.mmc_cid", "rom_stealth_get_mmc_cid"),
        audit_marker(kdir / "mm/Makefile", "kernel.core", "rom_stealth_prop.o"),
        audit_marker(kdir / "security/selinux/ss/services.c", "kernel.selinux_oracle", 'strcmp(scontextp, "ksu")'),
        audit_marker(kdir / "security/selinux/selinuxfs.c", "kernel.selinux_seqno", "avd.seqno = 1U;"),
        audit_marker(kdir / "fs/open.c", "kernel.fs_open", "rom_stealth_maybe_wrap_prop_file"),
        audit_marker(kdir / "fs/open.c", "kernel.fs_open.check_path", "rom_stealth_check_open_path"),
        audit_marker(kdir / "fs/stat.c", "kernel.fs_stat.tmp_inode", "stat->ino = 24;"),
        audit_marker(kdir / "fs/stat.c", "kernel.fs_stat.vfs_fstatat", "rom_stealth_is_blocked_"),
        audit_marker(kdir / "fs/stat.c", "kernel.fs_stat.readlinkat", "rom_stealth_is_blocked_name(pathname)"),
        audit_marker(kdir / "fs/statfs.c", "kernel.fs_statfs", "rom_stealth_is_blocked_name(pathname)"),
        audit_marker(kdir / "fs/proc/task_mmu.c", "kernel.proc_maps", "rom_stealth_is_hidden_map_file"),
        audit_marker(kdir / "fs/proc/base.c", "kernel.proc_map_files", "rom_stealth_is_hidden_map_file"),
        audit_marker(kdir / "fs/proc/uptime.c", "kernel.proc_uptime", "stealth_lookup_uptime_off"),
        PatchResult("kernel.proc_tracerpid", str(kdir / "fs/proc/array.c"), "FAIL" if (kdir / "fs/proc/array.c").is_file() and "rom_stealth_tracer_pid" in (kdir / "fs/proc/array.c").read_text(encoding="utf-8", errors="ignore") else "OK", "Stock TracerPid preserved (Promon/DexGuard safe)"),
        audit_marker(kdir / "net/unix/af_unix.c", "kernel.jdwp_socket", "jdwp-control"),
        audit_marker(kdir / "kernel/sys.c", "kernel.getpriority_uid", "rom_stealth_is_strict_applist_current()"),
        audit_marker(kdir / "kernel/sys.c", "kernel.prctl", "0x53544C54U"),
        audit_marker(kdir / "drivers/base/soc.c", "kernel.soc_identity", "stealth_lookup_hw"),
        audit_marker(kdir / "arch/arm64/kernel/cpuinfo.c", "kernel.arm64_cpuinfo", "stealth_lookup_hw"),
        audit_marker(kdir / "drivers/char/random.c", "kernel.boot_id", "stealth_lookup_boot_id"),
        audit_marker(kdir / "net/core/net-sysfs.c", "kernel.net_mac", "stealth_lookup_boot_id"),
        audit_marker(
            kdir / "net/core/dev.c" if (kdir / "net/core/dev_ioctl.c").is_file() and "dev_get_mac_address(" in (kdir / "net/core/dev_ioctl.c").read_text(encoding="utf-8", errors="ignore") else kdir / "net/core/dev_ioctl.c",
            "kernel.net_ioctl_mac",
            "stealth_lookup_boot_id",
        ),
        audit_marker(kdir / "fs/proc/stat.c", "kernel.proc_stat", "stealth_lookup_uptime_off"),
        audit_marker(kdir / "fs/proc/version.c", "kernel.proc_version", "rom_stealth_clean_version"),
        audit_marker(kdir / "kernel/sys.c", "kernel.newuname", "rom_stealth_clean_uname"),
        audit_marker(kdir / "drivers/soc/qcom/socinfo.c", "kernel.qcom_soc_serial", "stealth_lookup_soc_serial"),
        audit_marker(kdir / "fs/proc/meminfo.c", "kernel.proc_meminfo", "stealth_lookup_ram_mb"),
        audit_marker(kdir / "net/ipv4/arp.c", "kernel.proc_net_arp", "rom_stealth_hide_arp"),
        audit_marker(kdir / "fs/readdir.c", "kernel.fs_readdir", "rom_stealth_is_hidden_dirent"),
    ]
    if (kdir / "fs/statfs.c").is_file() and "vfs_statfs(&path, st);" in (kdir / "fs/statfs.c").read_text(encoding="utf-8", errors="ignore"):
        res.append(audit_marker(kdir / "fs/statfs.c", "kernel.fs_statfs.adjust", "rom_stealth_adjust_statfs"))
    if (kdir / "net/core/rtnetlink.c").is_file():
        res.append(audit_marker(kdir / "net/core/rtnetlink.c", "kernel.rtnetlink_mac", "rom_stealth_rtnl_mac"))
    if (kdir / "fs/proc_namespace.c").is_file():
        res.append(audit_marker(kdir / "fs/proc_namespace.c", "kernel.proc_namespace", "rom_stealth_hide_mount"))
    if (kdir / "kernel/time/posix-timers.c").is_file():
        res.append(audit_marker(kdir / "kernel/time/posix-timers.c", "kernel.posix_timers", "rom_stealth_get_boottime_off_for_clock"))
    if (kdir / "net/ipv4/tcp_ipv4.c").is_file():
        res.append(audit_marker(kdir / "net/ipv4/tcp_ipv4.c", "kernel.proc_net_tcp", "rom_stealth_hide_tcp4"))
    if (kdir / "fs/namei.c").is_file():
        res.append(audit_marker(kdir / "fs/namei.c", "kernel.fs_namei.mknodat", "rom_stealth_mknodat"))
        res.append(audit_marker(kdir / "fs/namei.c", "kernel.fs_namei.unlinkat", "rom_stealth_unlinkat"))
    if (kdir / "fs/stat.c").is_file():
        res.append(audit_marker(kdir / "fs/stat.c", "kernel.fs_stat.adjust_inode", "rom_stealth_adjust_inode"))
    if (kdir / "fs/readdir.c").is_file() and "buf->sb" in (kdir / "fs/readdir.c").read_text(encoding="utf-8", errors="ignore"):
        res.append(audit_marker(kdir / "fs/readdir.c", "kernel.fs_readdir.adjust_inode", "rom_stealth_adjust_inode"))
    if (kdir / "fs/proc/task_mmu.c").is_file():
        tmmu_audit_txt = (kdir / "fs/proc/task_mmu.c").read_text(encoding="utf-8", errors="ignore")
        if "susfs_sus_kstat_spoof_show_map_vma" in tmmu_audit_txt or "ino = inode->i_ino;" in tmmu_audit_txt or "rom_stealth_adjust_inode" in tmmu_audit_txt:
            res.append(audit_marker(kdir / "fs/proc/task_mmu.c", "kernel.proc_maps.adjust_inode", "rom_stealth_adjust_inode"))
    if (kdir / "drivers/mmc/core/mmc.c").is_file():
        res.append(audit_marker(kdir / "drivers/mmc/core/mmc.c", "kernel.mmc_cid", "rom_stealth_get_mmc_cid"))
    if (kdir / "drivers/mmc/core/sd.c").is_file():
        res.append(audit_marker(kdir / "drivers/mmc/core/sd.c", "kernel.sd_cid", "rom_stealth_get_mmc_cid"))
    if (kdir / "drivers/block/loop.c").is_file():
        res.append(audit_marker(kdir / "drivers/block/loop.c", "kernel.loop_backing_file", "rom_stealth_loop_backing"))
    if (kdir / "fs/proc/array.c").is_file() and "rom_stealth_hide_init_zygisk_tracer" in (kdir / "fs/proc/array.c").read_text(encoding="utf-8", errors="ignore"):
        res.append(audit_marker(kdir / "fs/proc/array.c", "kernel.proc_array.init_zygisk_tracer", "rom_stealth_hide_init_zygisk_tracer"))
    if (kdir / "fs/proc/task_mmu.c").is_file() and 'memcmp(qn->name, "webview.apk", 11)' in (kdir / "fs/proc/task_mmu.c").read_text(encoding="utf-8", errors="ignore"):
        res.append(audit_marker(kdir / "fs/proc/task_mmu.c", "kernel.proc_smaps.webview_16k_align", 'memcmp(qn->name, "webview.apk", 11)'))
    for finasu_cand in (
        kdir / "KernelSU/kernel/feature/selinux_hide/selinux_hide_auto.c",
        kdir / "drivers/kernelsu/feature/selinux_hide/selinux_hide_auto.c",
    ):
        if finasu_cand.is_file():
            res.append(audit_marker(finasu_cand, "kernel.finasu.selinux_hide", "ksu_find_perm_bit"))
            break
    for avc_cand in (
        kdir / "KernelSU/kernel/feature/avc_spoof.c",
        kdir / "drivers/kernelsu/feature/avc_spoof.c",
    ):
        if avc_cand.is_file():
            res.append(audit_marker(avc_cand, "kernel.finasu.avc_spoof.dedup", "skipped kprobe (owned inline by SUSFS)"))
            break
    if (kdir / "kernel/sys.c").is_file():
        sys_txt = (kdir / "kernel/sys.c").read_text(encoding="utf-8", errors="ignore")
        if "SYSCALL_DEFINE3(setpriority" in sys_txt:
            has_sp = ("rom_stealth_setpriority_uid" in sys_txt) or (sys_txt.count("rom_stealth_is_strict_applist_current()") >= 2)
            res.append(PatchResult("kernel.setpriority_uid", str(kdir / "kernel/sys.c"), "OK" if has_sp else "FAIL", "setpriority/getpriority PRIO_USER symmetry" if has_sp else "Missing setpriority mirror"))
    if (kdir / "fs/proc/version.c").is_file() and "susfs_spoof_uname" in (kdir / "fs/proc/version.c").read_text(encoding="utf-8", errors="ignore"):
        res.append(audit_marker(kdir / "fs/proc/version.c", "kernel.proc_version.susfs_uname", "susfs_spoof_uname"))
    if (kdir / "fs/readdir.c").is_file() and "rs_skip_ino" in (kdir / "fs/readdir.c").read_text(encoding="utf-8", errors="ignore"):
        res.append(audit_marker(kdir / "fs/readdir.c", "kernel.fs_readdir.sus_kstat_guard", "susfs_is_inode_sus_kstat"))
    if (kdir / "fs/proc/task_mmu.c").is_file() and "rs_kstat_spoofed" in (kdir / "fs/proc/task_mmu.c").read_text(encoding="utf-8", errors="ignore"):
        res.append(audit_marker(kdir / "fs/proc/task_mmu.c", "kernel.proc_maps.sus_kstat_guard", "rs_kstat_spoofed"))

    return res
