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
        "rom_stealth_maybe_wrap_prop_file(f)",
        [
            (
                "linux-4.4..5.4-do_sys_open",
                "\tif (fd)\n\t\treturn fd;\n\n\ttmp = getname(filename);\n\tif (IS_ERR(tmp))\n\t\treturn PTR_ERR(tmp);\n\n\tfd = get_unused_fd_flags(flags);\n\tif (fd >= 0) {\n\t\tstruct file *f = do_filp_open(dfd, tmp, &op);\n\t\tif (IS_ERR(f)) {\n\t\t\tput_unused_fd(fd);\n\t\t\tfd = PTR_ERR(f);\n\t\t} else {\n\t\t\tfsnotify_open(f);\n\t\t\tfd_install(fd, f);\n\t\t}\n\t}",
                "\tif (fd)\n\t\treturn fd;\n\n\tif (unlikely(rom_stealth_is_blocked_name(filename)))\n\t\treturn -ENOENT;\n\n\ttmp = getname(filename);\n\tif (IS_ERR(tmp))\n\t\treturn PTR_ERR(tmp);\n\n\tfd = get_unused_fd_flags(flags);\n\tif (fd >= 0) {\n\t\tstruct file *f = do_filp_open(dfd, tmp, &op);\n\t\tif (IS_ERR(f)) {\n\t\t\tput_unused_fd(fd);\n\t\t\tfd = PTR_ERR(f);\n\t\t} else {\n\t\t\tf = rom_stealth_maybe_wrap_prop_file(f);\n\t\t\tfsnotify_open(f);\n\t\t\tfd_install(fd, f);\n\t\t}\n\t}",
            ),
            (
                "linux-5.6+-do_sys_openat2",
                "\tfd = build_open_flags(how, &op);\n\tif (fd)\n\t\treturn fd;\n\n\ttmp = getname(filename);\n\tif (IS_ERR(tmp))\n\t\treturn PTR_ERR(tmp);\n\n\tfd = get_unused_fd_flags(how->flags);\n\tif (fd >= 0) {\n\t\tstruct file *f = do_filp_open(dfd, tmp, &op);\n\t\tif (IS_ERR(f)) {\n\t\t\tput_unused_fd(fd);\n\t\t\tfd = PTR_ERR(f);\n\t\t} else {\n\t\t\tfsnotify_open(f);\n\t\t\tfd_install(fd, f);\n\t\t}\n\t}",
                "\tfd = build_open_flags(how, &op);\n\tif (fd)\n\t\treturn fd;\n\n\tif (unlikely(rom_stealth_is_blocked_name(filename)))\n\t\treturn -ENOENT;\n\n\ttmp = getname(filename);\n\tif (IS_ERR(tmp))\n\t\treturn PTR_ERR(tmp);\n\n\tfd = get_unused_fd_flags(how->flags);\n\tif (fd >= 0) {\n\t\tstruct file *f = do_filp_open(dfd, tmp, &op);\n\t\tif (IS_ERR(f)) {\n\t\t\tput_unused_fd(fd);\n\t\t\tfd = PTR_ERR(f);\n\t\t} else {\n\t\t\tf = rom_stealth_maybe_wrap_prop_file(f);\n\t\t\tfsnotify_open(f);\n\t\t\tfd_install(fd, f);\n\t\t}\n\t}",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fs_open.c.patch",
    ))

    # 6. fs/stat.c: normalize /data/local/tmp inode + block stealth paths in vfs_fstatat/statx & readlinkat
    stat_c = kdir / "fs/stat.c"
    res.append(_add_include(stat_c, "kernel.fs_stat", "#include <linux/cred.h>", ["#include <linux/fs.h>"], dry_run))
    res.append(_add_include(stat_c, "kernel.fs_stat", "#include <linux/uidgid.h>", ["#include <linux/cred.h>", "#include <linux/fs.h>"], dry_run))
    res.append(_add_include(stat_c, "kernel.fs_stat", "#include <linux/rom_stealth.h>", ["#include <linux/uidgid.h>", "#include <linux/fs.h>"], dry_run))
    tmp_ino_fix = (
        '\tif (!ret && stat->ino > 10000 && path->dentry &&\n'
        '\t    from_kuid(&init_user_ns, current_uid()) >= 10000U &&\n'
        '\t    path->dentry->d_name.len == 3 &&\n'
        '\t    memcmp(path->dentry->d_name.name, "tmp", 3) == 0 &&\n'
        '\t    path->dentry->d_parent &&\n'
        '\t    path->dentry->d_parent->d_name.len == 5 &&\n'
        '\t    memcmp(path->dentry->d_parent->d_name.name, "local", 5) == 0) {\n'
        '\t\tstat->ino = 24;\n'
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
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fs_stat.c.patch",
    ))
    res.append(apply_anchor_variants(
        stat_c,
        "kernel.fs_stat.vfs_fstatat",
        "rom_stealth_is_blocked_name(filename)",
        [
            (
                "linux-4.4..4.14-vfs_fstatat",
                "\tif ((flag & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT |\n\t\t      AT_EMPTY_PATH)) != 0)\n\t\tgoto out;",
                "\tif ((flag & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT |\n\t\t      AT_EMPTY_PATH)) != 0)\n\t\tgoto out;\n\tif (unlikely(rom_stealth_is_blocked_name(filename)))\n\t\treturn -ENOENT;",
            ),
            (
                "linux-4.19..6.1-vfs_statx",
                "\tif ((flags & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT |\n\t\t       AT_EMPTY_PATH | KSTAT_QUERY_FLAGS)) != 0)\n\t\treturn -EINVAL;",
                "\tif ((flags & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT |\n\t\t       AT_EMPTY_PATH | KSTAT_QUERY_FLAGS)) != 0)\n\t\treturn -EINVAL;\n\tif (unlikely(rom_stealth_is_blocked_name(filename)))\n\t\treturn -ENOENT;",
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

    # 7. fs/statfs.c: block stealth paths in statfs / statfs64 (VD Infos statvfs /data/adb)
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

    # 8. fs/proc/task_mmu.c & fs/proc/base.c & fs/proc/array.c & fs/proc/uptime.c
    tmmu_c = kdir / "fs/proc/task_mmu.c"
    res.append(_add_include(tmmu_c, "kernel.proc_maps", "#include <linux/rom_stealth.h>", ["#include <linux/mm.h>"], dry_run))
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
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fs_proc_task_mmu.c.patch",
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

    arr_c = kdir / "fs/proc/array.c"
    res.append(apply_anchor_variants(
        arr_c,
        "kernel.proc_tracerpid",
        "rom_stealth_tracer_pid",
        [
            (
                "linux-4.4..4.14-task_state",
                "\t\ttgid, pid_nr_ns(pid, ns), ppid, tpid,",
                "\t\ttgid, pid_nr_ns(pid, ns), ppid, (from_kuid(&init_user_ns, current_uid()) >= 10000 ? 0 : tpid), /* rom_stealth_tracer_pid */",
            ),
            (
                "linux-4.19+-seq_put_decimal",
                "\tseq_put_decimal_ull(m, \"\\nTracerPid:\\t\", tpid);",
                "\tseq_put_decimal_ull(m, \"\\nTracerPid:\\t\", (from_kuid(&init_user_ns, current_uid()) >= 10000 ? 0 : tpid)); /* rom_stealth_tracer_pid */",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/fs_proc_array.c.patch",
    ))

    # 9. net/unix/af_unix.c: hide abstract @jdwp-control socket from uid >= 10000
    af_unix = kdir / "net/unix/af_unix.c"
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
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/net_unix_af_unix.c.patch",
    ))

    # 10. kernel/sys.c: prctl(0x53544C50U) bridge + getpriority(PRIO_USER) UID side-channel hide
    sys_c = kdir / "kernel/sys.c"
    res.append(_add_include(sys_c, "kernel.prctl", "#include <linux/rom_stealth.h>", ["#include <linux/syscalls.h>"], dry_run))
    res.append(apply_anchor_variants(
        sys_c,
        "kernel.getpriority_uid",
        "rom_stealth_is_hidden_pkg_appid((u32)who",
        [
            (
                "linux-4.4..6.12-getpriority",
                "\tif (which > PRIO_USER || which < PRIO_PROCESS)\n\t\treturn -EINVAL;",
                "\tif (which > PRIO_USER || which < PRIO_PROCESS)\n\t\treturn -EINVAL;\n\tif (which == PRIO_USER && who >= 10000 &&\n\t    rom_stealth_is_hide_applist_current() &&\n\t    ((u32)who % 100000U) != (from_kuid(&init_user_ns, current_uid()) % 100000U) &&\n\t    rom_stealth_is_hidden_pkg_appid((u32)who % 100000U))\n\t\treturn -ESRCH;",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/kernel_sys.c.patch",
    ))
    res.append(apply_anchor_variants(
        sys_c,
        "kernel.prctl",
        "0x53544C50U",
        [
            (
                "linux-4.4..6.1-prctl",
                "SYSCALL_DEFINE5(prctl, int, option, unsigned long, arg2, unsigned long, arg3,\n\t\tunsigned long, arg4, unsigned long, arg5)\n{",
                "SYSCALL_DEFINE5(prctl, int, option, unsigned long, arg2, unsigned long, arg3,\n\t\tunsigned long, arg4, unsigned long, arg5)\n{\n\tif (option == 0x53544C50U) {\n\t\tu32 ruid = from_kuid(&init_user_ns, current_uid());\n\t\tif (ruid == 0 || ruid == 1000)\n\t\t\treturn rom_stealth_dev_prctl(arg2, arg3);\n\t\treturn -EINVAL;\n\t}",
            ),
        ],
        dry_run=dry_run,
        reference_patch=f"{REF_DIR}/kernel_sys.c.patch",
    ))

    # 11. drivers/base/soc.c & arch/arm64/kernel/cpuinfo.c (per-UID hardware/SoC identity)
    soc_c = kdir / "drivers/base/soc.c"
    res.append(_add_include(soc_c, "kernel.soc_identity", "#include <linux/rom_stealth.h>", ["#include <linux/sys_soc.h>"], dry_run))
    res.append(apply_anchor_variants(
        soc_c,
        "kernel.soc_identity",
        "stealth_lookup_hw(",
        [
            (
                "linux-4.4..5.10-soc_info_get",
                "\tstruct soc_device *soc_dev = container_of(dev, struct soc_device, dev);\n\n\tif (attr == &dev_attr_machine)",
                '\tstruct soc_device *soc_dev = container_of(dev, struct soc_device, dev);\n'
                '\tu32 _suid = from_kuid(&init_user_ns, current_uid());\n'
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
                '\tif (attr == &dev_attr_machine)',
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

    # 14. net/core/dev_ioctl.c: per-UID SIOCGIFHWADDR MAC isolation (consistent with net-sysfs)
    dio_c = kdir / "net/core/dev_ioctl.c"
    if dio_c.is_file():
        res.append(_add_include(dio_c, "kernel.net_ioctl_mac", "#include <linux/rom_stealth.h>", ["#include <linux/netdevice.h>"], dry_run))
        res.append(apply_anchor_variants(
            dio_c,
            "kernel.net_ioctl_mac.siocgifhwaddr",
            "stealth_lookup_boot_id(_suid, _bid",
            [
                (
                    "linux-4.4..5.15-siocgifhwaddr",
                    "\tcase SIOCGIFHWADDR:\n\t\tif (!dev->addr_len)\n\t\t\tmemset(ifr->ifr_hwaddr.sa_data, 0,\n\t\t\t       sizeof(ifr->ifr_hwaddr.sa_data));\n\t\telse\n\t\t\tmemcpy(ifr->ifr_hwaddr.sa_data, dev->dev_addr,\n\t\t\t       min(sizeof(ifr->ifr_hwaddr.sa_data),\n\t\t\t\t   (size_t)dev->addr_len));",
                    "\tcase SIOCGIFHWADDR:\n\t\tif (!dev->addr_len)\n\t\t\tmemset(ifr->ifr_hwaddr.sa_data, 0,\n\t\t\t       sizeof(ifr->ifr_hwaddr.sa_data));\n\t\telse {\n\t\t\tu32 _suid = from_kuid(&init_user_ns, current_uid());\n\t\t\tchar _bid[48];\n\t\t\tif (_suid >= 10000 && dev->addr_len == 6 &&\n\t\t\t    (!strcmp(dev->name, \"wlan0\") || !strcmp(dev->name, \"eth0\")) &&\n\t\t\t    stealth_lookup_boot_id(_suid, _bid, sizeof(_bid)) && strlen(_bid) >= 12) {\n\t\t\t\tunsigned char _fmac[6];\n\t\t\t\tint _i;\n\t\t\t\tfor (_i = 0; _i < 6; _i++) {\n\t\t\t\t\tunsigned int _v = 0;\n\t\t\t\t\tsscanf(_bid + (_i * 2), \"%2x\", &_v);\n\t\t\t\t\t_fmac[_i] = (unsigned char)_v;\n\t\t\t\t}\n\t\t\t\t_fmac[0] = (_fmac[0] & 0xFC) | 0x02;\n\t\t\t\tmemcpy(ifr->ifr_hwaddr.sa_data, _fmac, 6);\n\t\t\t} else {\n\t\t\t\tmemcpy(ifr->ifr_hwaddr.sa_data, dev->dev_addr,\n\t\t\t\t       min(sizeof(ifr->ifr_hwaddr.sa_data),\n\t\t\t\t\t   (size_t)dev->addr_len));\n\t\t\t}\n\t\t}",
                ),
            ],
            dry_run=dry_run,
        ))

    # 15. fs/proc/stat.c: per-UID btime isolation (Shopee libshpssdk)
    pstat_c = kdir / "fs/proc/stat.c"
    if pstat_c.is_file():
        res.append(_add_include(pstat_c, "kernel.proc_stat", "#include <linux/rom_stealth.h>", ["#include <linux/proc_fs.h>", "#include <linux/fs.h>"], dry_run))
        res.append(apply_anchor_variants(
            pstat_c,
            "kernel.proc_stat.btime",
            "stealth_lookup_uptime_off(",
            [
                (
                    "linux-4.4..5.10-show_stat-btime",
                    '\tseq_printf(p,\n\t\t"\\nctxt %llu\\n"\n\t\t"btime %lu\\n"\n\t\t"processes %lu\\n"\n\t\t"procs_running %lu\\n"\n\t\t"procs_blocked %lu\\n",\n\t\tnr_context_switches(),\n\t\t(unsigned long)jif,',
                    '\t{\n\t\tunsigned long _bt = (unsigned long)jif;\n\t\tu32 _suid = from_kuid(&init_user_ns, current_uid());\n\t\tif (_suid >= 10000) {\n\t\t\tu64 _off = 0;\n\t\t\tif (stealth_lookup_uptime_off(_suid, &_off) && _off > 0 && _bt > (unsigned long)_off)\n\t\t\t\t_bt -= (unsigned long)_off;\n\t\t}\n\t\tseq_printf(p,\n\t\t\t"\\nctxt %llu\\n"\n\t\t\t"btime %lu\\n"\n\t\t\t"processes %lu\\n"\n\t\t\t"procs_running %lu\\n"\n\t\t\t"procs_blocked %lu\\n",\n\t\t\tnr_context_switches(),\n\t\t\t_bt,',
                ),
            ],
            dry_run=dry_run,
        ))
        res.append(apply_anchor_variants(
            pstat_c,
            "kernel.proc_stat.btime_close",
            "nr_iowait());\n\t}",
            [
                (
                    "linux-4.4..5.10-show_stat-close",
                    "\t\ttotal_forks,\n\t\tnr_running(),\n\t\tnr_iowait());",
                    "\t\t\ttotal_forks,\n\t\t\tnr_running(),\n\t\t\tnr_iowait());\n\t}",
                ),
            ],
            dry_run=dry_run,
        ))

    # 16. fs/proc/version.c: sanitize custom build host/user/compiler from /proc/version for uid >= 10000
    pver_c = kdir / "fs/proc/version.c"
    if pver_c.is_file():
        res.append(_add_include(pver_c, "kernel.proc_version", "#include <linux/cred.h>", ["#include <linux/utsname.h>", "#include <linux/fs.h>"], dry_run))
        res.append(_add_include(pver_c, "kernel.proc_version", "#include <linux/uidgid.h>", ["#include <linux/cred.h>", "#include <linux/utsname.h>"], dry_run))
        res.append(apply_anchor_variants(
            pver_c,
            "kernel.proc_version.show",
            "rom_stealth_clean_version",
            [
                (
                    "linux-4.4..6.1-version_proc_show",
                    "\tseq_printf(m, linux_proc_banner,\n\t\tutsname()->sysname,\n\t\tutsname()->release,\n\t\tutsname()->version);",
                    '\tif (from_kuid(&init_user_ns, current_uid()) >= 10000U) { /* rom_stealth_clean_version */\n'
                    '\t\tseq_puts(m, "Linux version 4.4.192-perf-g8a1b2c3 (builder@mi-server) "\n'
                    '\t\t\t"(gcc version 4.9.x 20150123 (prerelease) (GCC) ) "\n'
                    '\t\t\t"#1 SMP PREEMPT Thu Jan 14 14:22:18 CST 2021\\n");\n'
                    '\t\treturn 0;\n'
                    '\t}\n'
                    '\tseq_printf(m, linux_proc_banner,\n\t\tutsname()->sysname,\n\t\tutsname()->release,\n\t\tutsname()->version);',
                ),
            ],
            dry_run=dry_run,
        ))

    # 17. kernel/sys.c: sanitize newuname() release/version for uid >= 10000 (consistent with /proc/version)
    res.append(apply_anchor_variants(
        sys_c,
        "kernel.newuname",
        "rom_stealth_clean_uname",
        [
            (
                "linux-4.4..6.1-newuname",
                "SYSCALL_DEFINE1(newuname, struct new_utsname __user *, name)\n{\n\tstruct new_utsname tmp;\n\n\tdown_read(&uts_sem);\n\tmemcpy(&tmp, utsname(), sizeof(tmp));\n\tup_read(&uts_sem);",
                'SYSCALL_DEFINE1(newuname, struct new_utsname __user *, name)\n'
                '{\n'
                '\tstruct new_utsname tmp;\n\n'
                '\tdown_read(&uts_sem);\n'
                '\tmemcpy(&tmp, utsname(), sizeof(tmp));\n'
                '\tup_read(&uts_sem);\n'
                '\tif (from_kuid(&init_user_ns, current_uid()) >= 10000U) { /* rom_stealth_clean_uname */\n'
                '\t\tstrlcpy(tmp.release, "4.4.192-perf-g8a1b2c3", sizeof(tmp.release));\n'
                '\t\tstrlcpy(tmp.version, "#1 SMP PREEMPT Thu Jan 14 14:22:18 CST 2021", sizeof(tmp.version));\n'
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

    # 21. fs/readdir.c: hide stealth_uid_map & su entries from getdents / getdents64
    rdir_c = kdir / "fs/readdir.c"
    if rdir_c.is_file():
        res.append(_add_include(rdir_c, "kernel.fs_readdir", "#include <linux/rom_stealth.h>", ["#include <linux/fs.h>"], dry_run))
        res.append(apply_anchor_variants(
            rdir_c,
            "kernel.fs_readdir.filldir",
            "rom_stealth_is_hidden_dirent(NULL, name, namlen)",
            [
                (
                    "linux-4.4..5.10-filldir",
                    "\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn buf->error;\n\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn -EINVAL;\n\td_ino = ino;",
                    "\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn buf->error;\n\tif (unlikely(rom_stealth_is_hidden_dirent(NULL, name, namlen)))\n\t\treturn 0;\n\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn -EINVAL;\n\td_ino = ino;",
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
                    "linux-4.4..5.10-filldir64",
                    "\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn buf->error;\n\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn -EINVAL;\n\tdirent = buf->previous;",
                    "\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn buf->error;\n\tif (unlikely(rom_stealth_is_hidden_dirent(NULL, name, namlen))) /* filldir64 */\n\t\treturn 0;\n\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn -EINVAL;\n\tdirent = buf->previous;",
                ),
            ],
            dry_run=dry_run,
        ))

    return res


def audit_kernel(env: AospEnvironment) -> List[PatchResult]:
    if not env.kernel_dir or not env.kernel_dir.is_dir():
        return [PatchResult("kernel", "kernel/", "MISSING", "Kernel directory not found")]
    kdir = env.kernel_dir
    return [
        audit_marker(kdir / "include/linux/rom_stealth.h", "kernel.core", "rom_stealth_maybe_wrap_prop_file"),
        audit_marker(kdir / "mm/rom_stealth_prop.c", "kernel.core.uid", "file_inode(nf)->i_uid = GLOBAL_ROOT_UID"),
        audit_marker(kdir / "mm/rom_stealth_prop.c", "kernel.core.mode", "file_inode(nf)->i_mode = S_IFREG | 0444"),
        audit_marker(kdir / "mm/Makefile", "kernel.core", "rom_stealth_prop.o"),
        audit_marker(kdir / "security/selinux/ss/services.c", "kernel.selinux_oracle", 'strcmp(scontextp, "ksu")'),
        audit_marker(kdir / "security/selinux/selinuxfs.c", "kernel.selinux_seqno", "avd.seqno = 1U;"),
        audit_marker(kdir / "fs/open.c", "kernel.fs_open", "rom_stealth_maybe_wrap_prop_file"),
        audit_marker(kdir / "fs/stat.c", "kernel.fs_stat.tmp_inode", "stat->ino = 24;"),
        audit_marker(kdir / "fs/stat.c", "kernel.fs_stat.vfs_fstatat", "rom_stealth_is_blocked_name(filename)"),
        audit_marker(kdir / "fs/stat.c", "kernel.fs_stat.readlinkat", "rom_stealth_is_blocked_name(pathname)"),
        audit_marker(kdir / "fs/statfs.c", "kernel.fs_statfs", "rom_stealth_is_blocked_name(pathname)"),
        audit_marker(kdir / "fs/proc/task_mmu.c", "kernel.proc_maps", "rom_stealth_is_hidden_map_file"),
        audit_marker(kdir / "fs/proc/base.c", "kernel.proc_map_files", "rom_stealth_is_hidden_map_file"),
        audit_marker(kdir / "fs/proc/uptime.c", "kernel.proc_uptime", "stealth_lookup_uptime_off"),
        audit_marker(kdir / "fs/proc/array.c", "kernel.proc_tracerpid", "rom_stealth_tracer_pid"),
        audit_marker(kdir / "net/unix/af_unix.c", "kernel.jdwp_socket", "jdwp-control"),
        audit_marker(kdir / "kernel/sys.c", "kernel.getpriority_uid", "rom_stealth_is_hidden_pkg_appid((u32)who"),
        audit_marker(kdir / "kernel/sys.c", "kernel.prctl", "0x53544C50U"),
        audit_marker(kdir / "drivers/base/soc.c", "kernel.soc_identity", "stealth_lookup_hw"),
        audit_marker(kdir / "arch/arm64/kernel/cpuinfo.c", "kernel.arm64_cpuinfo", "stealth_lookup_hw"),
        audit_marker(kdir / "drivers/char/random.c", "kernel.boot_id", "stealth_lookup_boot_id"),
        audit_marker(kdir / "net/core/net-sysfs.c", "kernel.net_mac", "stealth_lookup_boot_id"),
        audit_marker(kdir / "net/core/dev_ioctl.c", "kernel.net_ioctl_mac", "stealth_lookup_boot_id"),
        audit_marker(kdir / "fs/proc/stat.c", "kernel.proc_stat", "stealth_lookup_uptime_off"),
        audit_marker(kdir / "fs/proc/version.c", "kernel.proc_version", "rom_stealth_clean_version"),
        audit_marker(kdir / "kernel/sys.c", "kernel.newuname", "rom_stealth_clean_uname"),
        audit_marker(kdir / "drivers/soc/qcom/socinfo.c", "kernel.qcom_soc_serial", "stealth_lookup_soc_serial"),
        audit_marker(kdir / "fs/proc/meminfo.c", "kernel.proc_meminfo", "stealth_lookup_ram_mb"),
        audit_marker(kdir / "net/ipv4/arp.c", "kernel.proc_net_arp", "rom_stealth_hide_arp"),
        audit_marker(kdir / "fs/readdir.c", "kernel.fs_readdir", "rom_stealth_is_hidden_dirent"),
    ]
