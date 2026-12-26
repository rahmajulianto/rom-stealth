#!/usr/bin/env python3
"""Isolated unit and integration tests for the modular ROM Stealth repository."""

import json
import py_compile
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import stealthctl
from tools_common import detect_aosp_env
from kernel.hooks.kernel_patcher import apply_kernel, audit_kernel
from userspace.bionic.patch_bionic import apply_bionic, audit_bionic
from userspace.init.patch_init import apply_init, audit_init
from userspace.servicemanager.patch_servicemanager import apply_servicemanager, audit_servicemanager
from userspace.framework.patch_framework import apply_framework, audit_framework
from userspace.services.patch_services import apply_services
from userspace.settings_ui.patch_settings import apply_settings_ui, audit_settings_ui


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _create_synthetic_a10_k44_tree(root: Path) -> Path:
    kdir = root / "kernel/xiaomi/sdm660"
    _write(root / "build/make/core/version_defaults.mk", "PLATFORM_SDK_VERSION := 29\nPLATFORM_VERSION.QP1A := 10\n")
    _write(kdir / "Makefile", "VERSION = 4\nPATCHLEVEL = 4\nSUBLEVEL = 247\n")
    _write(kdir / "mm/Makefile", "obj-y += util.o\n")
    _write(
        kdir / "security/selinux/ss/services.c",
        "#include <linux/kernel.h>\n"
        "int string_to_context_struct(void) {\n"
        "\ttypdatum = hashtab_search(pol->p_types.table, scontextp);\n"
        "\tif (!typdatum || typdatum->attribute)\n"
        "\t\tgoto out;\n"
        "out:\n\treturn 0;\n}\n",
    )
    _write(
        kdir / "security/selinux/selinuxfs.c",
        "#include <linux/kernel.h>\n"
        "ssize_t sel_write_access(void) {\n"
        "\tsecurity_compute_av_user(ssid, tsid, tclass, &avd);\n\n"
        "\tlength = scnprintf(buf, SIMPLE_TRANSACTION_LIMIT, \"%x\", avd.seqno);\n"
        "\treturn length;\n}\n",
    )
    _write(
        kdir / "fs/open.c",
        "#include <linux/fs.h>\n"
        "long sys_faccessat(int dfd, const char __user *filename, int mode) {\n"
        "\tif (mode & ~S_IRWXO)\t/* where's F_OK, X_OK, W_OK, R_OK? */\n"
        "\t\treturn -EINVAL;\n"
        "\treturn 0;\n}\n"
        "long do_sys_open(int dfd, const char __user *filename, int flags, umode_t mode) {\n"
        "\tif (fd)\n\t\treturn fd;\n\n"
        "\ttmp = getname(filename);\n\tif (IS_ERR(tmp))\n\t\treturn PTR_ERR(tmp);\n\n"
        "\tfd = get_unused_fd_flags(flags);\n\tif (fd >= 0) {\n"
        "\t\tstruct file *f = do_filp_open(dfd, tmp, &op);\n"
        "\t\tif (IS_ERR(f)) {\n\t\t\tput_unused_fd(fd);\n\t\t\tfd = PTR_ERR(f);\n"
        "\t\t} else {\n\t\t\tfsnotify_open(f);\n\t\t\tfd_install(fd, f);\n\t\t}\n\t}\n"
        "\treturn fd;\n}\n",
    )
    _write(
        kdir / "fs/stat.c",
        "#include <linux/fs.h>\n"
        "int vfs_getattr_nosec(struct path *path, struct kstat *stat)\n{\n"
        "\tstruct inode *inode = d_backing_inode(path->dentry);\n\n"
        "\tif (inode->i_op->getattr)\n\t\treturn inode->i_op->getattr(path->mnt, path->dentry, stat);\n\n"
        "\tgeneric_fillattr(inode, stat);\n\treturn 0;\n}\n"
        "int vfs_fstatat(int dfd, const char __user *filename, struct kstat *stat, int flag) {\n"
        "\tif ((flag & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT |\n\t\t      AT_EMPTY_PATH)) != 0)\n\t\tgoto out;\n"
        "out:\n\treturn 0;\n}\n"
        "long sys_readlinkat(int dfd, const char __user *pathname, char __user *buf, int bufsiz) {\n"
        "\tif (bufsiz <= 0)\n\t\treturn -EINVAL;\n\n"
        "retry:\n\terror = user_path_at_empty(dfd, pathname, lookup_flags, &path, &empty);\n"
        "\treturn error;\n}\n",
    )
    _write(
        kdir / "fs/statfs.c",
        "#include <linux/fs.h>\n"
        "int user_statfs(const char __user *pathname, struct kstatfs *st)\n{\n\tstruct path path;\n\treturn 0;\n}\n",
    )
    _write(
        kdir / "fs/proc/task_mmu.c",
        "#include <linux/mm.h>\n"
        "void show_map_vma(void) {\n"
        "\tif (file) {\n\t\tstruct inode *inode = file_inode(vma->vm_file);\n\t}\n}\n",
    )
    _write(
        kdir / "fs/proc/base.c",
        "#include <linux/proc_fs.h>\n"
        "void proc_map_files_lookup(void) {\n"
        "\tif (vma->vm_file)\n\t\tresult = proc_map_files_instantiate(dir, dentry, task,\n\t\t\t0);\n}\n",
    )
    _write(
        kdir / "fs/proc/uptime.c",
        "#include <linux/fs.h>\n"
        "int uptime_proc_show(void) {\n\tget_monotonic_boottime(&uptime);\n\treturn 0;\n}\n",
    )
    _write(
        kdir / "fs/proc/array.c",
        "void task_state(void) {\n\tseq_printf(m, \"%d\", \n\t\ttgid, pid_nr_ns(pid, ns), ppid, tpid,\n\t\t0);\n}\n",
    )
    _write(
        kdir / "net/unix/af_unix.c",
        "static struct sock *unix_find_other(struct net *net,\n"
        "\t\t\t\t    struct sockaddr_un *sunname, int len,\n"
        "\t\t\t\t    int type, unsigned int hash, int *error)\n{\n\treturn NULL;\n}\n",
    )
    _write(
        kdir / "kernel/sys.c",
        "#include <linux/syscalls.h>\n"
        "SYSCALL_DEFINE2(getpriority, int, which, int, who)\n{\n"
        "\tif (which > PRIO_USER || which < PRIO_PROCESS)\n\t\treturn -EINVAL;\n\treturn 0;\n}\n"
        "SYSCALL_DEFINE5(prctl, int, option, unsigned long, arg2, unsigned long, arg3,\n"
        "\t\tunsigned long, arg4, unsigned long, arg5)\n{\n\treturn 0;\n}\n"
        "SYSCALL_DEFINE1(newuname, struct new_utsname __user *, name)\n{\n"
        "\tstruct new_utsname tmp;\n\n"
        "\tdown_read(&uts_sem);\n\tmemcpy(&tmp, utsname(), sizeof(tmp));\n\tup_read(&uts_sem);\n\treturn 0;\n}\n",
    )
    _write(
        kdir / "drivers/base/soc.c",
        "#include <linux/sys_soc.h>\n"
        "ssize_t soc_info_get(void) {\n"
        "\tstruct soc_device *soc_dev = container_of(dev, struct soc_device, dev);\n\n"
        "\tif (attr == &dev_attr_machine)\n\t\treturn 0;\n}\n",
    )
    _write(
        kdir / "arch/arm64/kernel/cpuinfo.c",
        "#include <linux/cpu.h>\n"
        "int c_show(void) {\n"
        "\tif (!arch_read_hardware_id)\n\t\tseq_printf(m, \"Hardware\\t: %s\\n\", machine_name);\n"
        "\telse\n\t\tseq_printf(m, \"Hardware\\t: %s\\n\", arch_read_hardware_id());\n\treturn 0;\n}\n",
    )
    _write(
        kdir / "drivers/char/random.c",
        "#include <linux/random.h>\n"
        "static int proc_do_uuid(struct ctl_table *table, int write, void __user *buffer, size_t *lenp, loff_t *ppos) {\n"
        "\tuuid = table->data;\n\tif (!uuid) {\n\t\tuuid = tmp_uuid;\n\t}\n\treturn 0;\n}\n",
    )
    _write(
        kdir / "net/core/net-sysfs.c",
        "#include <linux/netdevice.h>\n"
        "static ssize_t address_show(struct device *dev, struct device_attribute *attr, char *buf) {\n"
        "\tread_lock(&dev_base_lock);\n\tif (dev_isalive(ndev))\n\t\tret = sysfs_format_mac(buf, ndev->dev_addr, ndev->addr_len);\n"
        "\treturn ret;\n}\n",
    )
    _write(
        kdir / "net/core/dev_ioctl.c",
        "#include <linux/netdevice.h>\n"
        "int dev_ioctl(void) {\n"
        "\tcase SIOCGIFHWADDR:\n"
        "\t\tif (!dev->addr_len)\n"
        "\t\t\tmemset(ifr->ifr_hwaddr.sa_data, 0,\n"
        "\t\t\t       sizeof(ifr->ifr_hwaddr.sa_data));\n"
        "\t\telse\n"
        "\t\t\tmemcpy(ifr->ifr_hwaddr.sa_data, dev->dev_addr,\n"
        "\t\t\t       min(sizeof(ifr->ifr_hwaddr.sa_data),\n"
        "\t\t\t\t   (size_t)dev->addr_len));\n"
        "\treturn 0;\n}\n",
    )
    _write(
        kdir / "fs/proc/stat.c",
        "#include <linux/proc_fs.h>\n"
        "static int show_stat(struct seq_file *p, void *v) {\n"
        "\tseq_printf(p,\n"
        '\t\t"\\nctxt %llu\\n"\n'
        '\t\t"btime %lu\\n"\n'
        '\t\t"processes %lu\\n"\n'
        '\t\t"procs_running %lu\\n"\n'
        '\t\t"procs_blocked %lu\\n",\n'
        "\t\tnr_context_switches(),\n"
        "\t\t(unsigned long)jif,\n"
        "\t\ttotal_forks,\n"
        "\t\tnr_running(),\n"
        "\t\tnr_iowait());\n"
        "\treturn 0;\n}\n",
    )
    _write(
        kdir / "fs/proc/version.c",
        "#include <linux/utsname.h>\n"
        "static int version_proc_show(struct seq_file *m, void *v) {\n"
        "\tseq_printf(m, linux_proc_banner,\n\t\tutsname()->sysname,\n\t\tutsname()->release,\n\t\tutsname()->version);\n"
        "\treturn 0;\n}\n",
    )
    _write(
        kdir / "drivers/soc/qcom/socinfo.c",
        "#include <linux/sys_soc.h>\n"
        "static ssize_t\n"
        "msm_get_serial_number(struct device *dev,\n\t\t\tstruct device_attribute *attr,\n\t\t\tchar *buf)\n{\n"
        '\treturn snprintf(buf, PAGE_SIZE, "%u\\n",\n\t\tsocinfo_get_serial_number());\n}\n',
    )
    _write(
        kdir / "fs/proc/meminfo.c",
        "#include <linux/proc_fs.h>\n"
        "static int meminfo_proc_show(struct seq_file *m, void *v) {\n"
        "\tavailable = si_mem_available();\n"
        "\treturn 0;\n}\n",
    )
    _write(
        kdir / "net/ipv4/arp.c",
        "#include <linux/proc_fs.h>\n"
        "static int arp_seq_show(struct seq_file *seq, void *v) {\n"
        "\tif (v == SEQ_START_TOKEN) {\n\t\treturn 0;\n"
        "\t} else {\n\t\tstruct neigh_seq_state *state = seq->private;\n"
        "\t\tif (state->flags & NEIGH_SEQ_IS_PNEIGH)\n\t\t\tarp_format_pneigh_entry(seq, v);\n\t\telse\n\t\t\tarp_format_neigh_entry(seq, v);\n"
        "\t}\n\treturn 0;\n}\n",
    )
    _write(
        kdir / "fs/readdir.c",
        "#include <linux/fs.h>\n"
        "static int filldir(void) {\n"
        "\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn buf->error;\n"
        "\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn -EINVAL;\n\td_ino = ino;\n\treturn 0;\n}\n"
        "static int filldir64(void) {\n"
        "\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn buf->error;\n"
        "\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn -EINVAL;\n\tdirent = buf->previous;\n\treturn 0;\n}\n",
    )

    # Userspace fixtures
    _write(
        root / "bionic/libc/system_properties/system_properties.cpp",
        "#define SERIAL_DIRTY(serial) ((serial)&1)\n"
        "#define SERIAL_VALUE_LEN(serial) ((serial) >> 24)\n"
        "const prop_info* SystemProperties::Find(const char* name) {\n  if (!initialized_) {\n    return nullptr;\n  }\n  return nullptr;\n}\n"
        "int SystemProperties::Read(const prop_info* pi, char* name, char* value) {\n  while (true) { break; }\n  return 0;\n}\n"
        "void SystemProperties::ReadCallback(const prop_info* pi,\n"
        "                                    void (*callback)(void* cookie, const char* name,\n"
        "                                                     const char* value, uint32_t serial),\n"
        "                                    void* cookie) {\n"
        "  // Read only properties don't need to copy the value to a temporary buffer, since it can never\n"
        "  // change.\n"
        "  if (is_read_only(pi->name)) { return; }\n}\n"
        "int SystemProperties::Get(const char* name, char* value) {\n  const prop_info* pi = Find(name);\n  return 0;\n}\n"
        "int SystemProperties::Foreach(void (*propfn)(const prop_info* pi, void* cookie), void* cookie) {\n"
        "  if (!initialized_) {\n    return -1;\n  }\n\n"
        "  contexts_->ForEach(propfn, cookie);\n\n"
        "  return 0;\n}\n",
    )
    _write(
        root / "system/core/init/property_service.cpp",
        'static const char *snet_prop_key[] = {\n\t"ro.system.build.tags",\n\t"ro.build.selinux",\n\tNULL\n};\n\n'
        'static const char *snet_prop_value[] = {\n\t"locked",\n\t"green",\n\t"1",\n\t"enforcing",\n\t"enforcing",\n\t"0",\n\t"0",\n\t"0",\n\t"1",\n\t"user",\n\t"release-keys",\n\t"release-keys",\n\t"release-keys",\n\t"0",\n\tNULL\n};\n\n'
        'static void workaround_snet_properties() {\n\tLOG(INFO) << "snet: Hiding sensitive props";\n\n\t// Hide all sensitive props\n\tfor (int i = 0; snet_prop_key[i]; ++i) {\n\t\tproperty_set(snet_prop_key[i], snet_prop_value[i]);\n\t}\n}\n',
    )
    _write(
        root / "frameworks/native/cmds/servicemanager/service_manager.c",
        "        si = svclist;\n"
        "        // walk through the list of services n times skipping services that\n"
        "        // do not support the requested priority\n"
        "        while (si) {\n"
        "            if (si->dumpsys_priority & req_dumpsys_priority) {\n"
        "                if (n == 0) break;\n"
        "                n--;\n"
        "            }\n"
        "            si = si->next;\n"
        "        }\n",
    )

    fwb = root / "frameworks/base"
    _write(
        fwb / "core/java/android/app/ActivityThread.java",
        "        Process.setStartTimes(SystemClock.elapsedRealtime(), SystemClock.uptimeMillis());\n\n        mBoundApplication = data;\n"
        "        @Override\n        public boolean access(String path, int mode) throws ErrnoException {\n"
        "            if (path != null && path.startsWith(DEPRECATE_DATA_PREFIX)) {\n        }\n",
    )
    _write(
        fwb / "core/java/android/app/ApplicationPackageManager.java",
        "            PackageInfo pi = mPM.getPackageInfo(packageName,\n                    updateFlagsForPackage(flags, userId), userId);\n"
        "            if (pi != null) {\n                return pi;\n            }\n"
        "    public String getInstallerPackageName(String packageName) {\n        try {\n            return mPM.getInstallerPackageName(packageName);\n        } catch (RemoteException e) { throw e.rethrowFromSystemServer(); }\n    }\n",
    )
    _write(
        fwb / "core/java/android/os/Build.java",
        "    public static String getSerial() {\n        IDeviceIdentifiersPolicyService service = null;\n    }\n"
        "    public static String getRadioVersion() {\n        String propVal = SystemProperties.get(TelephonyProperties.PROPERTY_BASEBAND_VERSION);\n        return propVal;\n    }\n",
    )
    _write(
        fwb / "core/java/android/os/SystemProperties.java",
        "    public static String get(@NonNull String key) {\n        if (TRACK_KEY_ACCESS) onKeyAccess(key);\n        return native_get(key);\n    }\n"
        "    public static String get(@NonNull String key, @Nullable String def) {\n        if (TRACK_KEY_ACCESS) onKeyAccess(key);\n        return native_get(key, def);\n    }\n",
    )
    _write(
        fwb / "core/java/android/provider/Settings.java",
        '                        throw new SecurityException("Settings.Secure." + name\n'
        '                                + " is deprecated and no longer accessible."\n'
        '                                + " See API documentation for potential replacements.");\n'
        "                    }\n                }\n            }\n\n"
        "            return sNameValueCache.getStringForUser(resolver, name, userHandle);\n",
    )
    _write(
        fwb / "telephony/java/android/telephony/TelephonyManager.java",
        "    public String getImei(int slotIndex) {\n        ITelephony telephony = getITelephony();\n    }\n"
        "    public String getMeid(int slotIndex) {\n        try {\n            return telephony.getMeidForSlot(slotIndex, getOpPackageName());\n        } catch (Exception e) { return null; }\n    }\n"
        "    public List<CellInfo> getAllCellInfo() {\n        try {\n            return null;\n        } catch (Exception e) { return null; }\n    }\n",
    )
    _write(
        fwb / "core/java/android/accounts/AccountManager.java",
        "return mService.getAccountsForPackage(packageName, uid, mContext.getOpPackageName());\n",
    )
    _write(
        fwb / "wifi/java/android/net/wifi/WifiInfo.java",
        "public class WifiInfo {\n    public String getSSID() {\n        if (mWifiSsid != null) {\n            return mWifiSsid.toString();\n        }\n        return null;\n    }\n    public String getBSSID() {\n        return mBSSID;\n    }\n    public String getMacAddress() {\n        return mMacAddress;\n    }\n}\n",
    )
    _write(
        fwb / "wifi/java/android/net/wifi/WifiManager.java",
        "public class WifiManager {\n    public List<ScanResult> getScanResults() {\n        android.util.SeempLog.record(55);\n        return null;\n    }\n}\n",
    )
    _write(
        fwb / "core/java/android/app/KeyguardManager.java",
        "public class KeyguardManager {\n    public boolean isDeviceSecure() {\n        return isDeviceSecure(mContext.getUserId());\n    }\n"
        "    public boolean isKeyguardSecure() {\n        try {\n            return mWM.isKeyguardSecure(mContext.getUserId());\n        } catch (Exception e) { return false; }\n    }\n}\n",
    )
    _write(
        fwb / "core/java/android/hardware/Sensor.java",
        "public class Sensor {\n    public String getVendor() {\n        return mVendor;\n    }\n}\n",
    )
    _write(
        fwb / "media/java/android/media/MediaDrm.java",
        "public class MediaDrm {\n    public native String getPropertyString(@NonNull String propertyName);\n    public native byte[] getPropertyByteArray(String propertyName);\n}\n",
    )
    _write(
        fwb / "media/jni/android_media_MediaDrm.cpp",
        'static const JNINativeMethod gMethods[] = {\n    { "getPropertyString", "(Ljava/lang/String;)Ljava/lang/String;",\n      (void *)android_media_MediaDrm_getPropertyString },\n    { "getPropertyByteArray", "(Ljava/lang/String;)[B",\n      (void *)android_media_MediaDrm_getPropertyByteArray },\n};\n',
    )
    _write(
        fwb / "core/java/android/os/Debug.java",
        "public final class Debug {\n    public static boolean isDebuggerConnected() {\n        return VMDebug.isDebuggerConnected();\n    }\n}\n",
    )
    _write(
        fwb / "core/java/android/content/ContentResolver.java",
        "public abstract class ContentResolver {\n"
        "    public final @Nullable Cursor query(@RequiresPermission.Read @NonNull Uri uri,\n"
        "            @Nullable String[] projection, @Nullable String selection,\n"
        "            @Nullable String[] selectionArgs, @Nullable String sortOrder,\n"
        "            @Nullable CancellationSignal cancellationSignal) {\n"
        "        Bundle queryArgs = createSqlQueryBundle(selection, selectionArgs, sortOrder);\n"
        "        return null;\n"
        "    }\n}\n",
    )
    _write(
        fwb / "packages/SettingsProvider/src/com/android/providers/settings/SettingsProvider.java",
        "        final SettingsState ssaidSettings = mSettingsRegistry.getSettingsLocked(\n                SETTINGS_TYPE_SSAID, owningUserId);\n\n        if (instantSsaid != null) {\n",
    )
    _write(
        fwb / "services/core/java/com/android/server/pm/PackageManagerService.java",
        "        // if the target and caller are the same application, don't filter\n        if (isCallerSameApp(ps.name, callingUid)) {\n            return false;\n        }\n"
        "        for (int i = resolveInfos.size() - 1; i >= 0; i--) {\n"
        "            final ResolveInfo info = resolveInfos.get(i);\n"
        "            // remove locally resolved instant app web results when disabled\n"
        "        }\n",
    )
    sdir = root / "packages/apps/Settings"
    _write(
        sdir / "src/com/android/settings/Settings.java",
        "public class Settings {\n    public static class SecurityDashboardActivity extends SettingsActivity { /* empty */ }\n}\n",
    )
    _write(sdir / "AndroidManifest.xml", "<manifest>\n    <application>\n    </application>\n</manifest>\n")
    _write(
        sdir / "src/com/android/settings/core/gateway/SettingsGateway.java",
        "package com.android.settings.core.gateway;\npublic class SettingsGateway {\n    public static final String[] ENTRY_FRAGMENTS = {\n    };\n}\n",
    )
    return kdir


def _create_synthetic_a13_k510_tree(root: Path) -> Path:
    kdir = root / "kernel/google/gs101"
    _write(root / "build/make/core/version_defaults.mk", "PLATFORM_SDK_VERSION := 33\nPLATFORM_VERSION.TP1A := 13\n")
    _write(kdir / "Makefile", "VERSION = 5\nPATCHLEVEL = 10\nSUBLEVEL = 198\n")
    _write(kdir / "mm/Makefile", "obj-y += util.o\n")
    _write(
        kdir / "security/selinux/ss/services.c",
        "#include <linux/kernel.h>\n"
        "int string_to_context_struct(void) {\n"
        "\ttypdatum = symtab_search(&pol->p_types, scontextp);\n"
        "\tif (!typdatum || typdatum->attribute)\n"
        "\t\tgoto out;\n"
        "out:\n\treturn 0;\n}\n",
    )
    _write(
        kdir / "security/selinux/selinuxfs.c",
        "#include <linux/kernel.h>\n"
        "ssize_t sel_write_access(void) {\n"
        "\tsecurity_compute_av_user(fsi->state, ssid, tsid, tclass, &avd);\n\n"
        "\tlength = scnprintf(buf, SIMPLE_TRANSACTION_LIMIT, \"%x\", avd.seqno);\n"
        "\treturn length;\n}\n",
    )
    _write(
        kdir / "fs/open.c",
        "#include <linux/fs.h>\n"
        "long do_faccessat(int dfd, const char __user *filename, int mode) {\n"
        "\tif (mode & ~S_IRWXO)\t/* where's F_OK, X_OK, W_OK, R_OK? */\n"
        "\t\treturn -EINVAL;\n"
        "\treturn 0;\n}\n"
        "long do_sys_openat2(int dfd, const char __user *filename, struct open_how *how) {\n"
        "\tfd = build_open_flags(how, &op);\n\tif (fd)\n\t\treturn fd;\n\n"
        "\ttmp = getname(filename);\n\tif (IS_ERR(tmp))\n\t\treturn PTR_ERR(tmp);\n\n"
        "\tfd = get_unused_fd_flags(how->flags);\n\tif (fd >= 0) {\n"
        "\t\tstruct file *f = do_filp_open(dfd, tmp, &op);\n"
        "\t\tif (IS_ERR(f)) {\n\t\t\tput_unused_fd(fd);\n\t\t\tfd = PTR_ERR(f);\n"
        "\t\t} else {\n\t\t\tfsnotify_open(f);\n\t\t\tfd_install(fd, f);\n\t\t}\n\t}\n"
        "\treturn fd;\n}\n",
    )
    _write(
        kdir / "fs/stat.c",
        "#include <linux/fs.h>\n"
        "int vfs_getattr_nosec(const struct path *path, struct kstat *stat, u32 request_mask, unsigned int query_flags) {\n"
        "\tif (inode->i_op->getattr)\n\t\treturn inode->i_op->getattr(path, stat, request_mask,\n\t\t\t\t\t    query_flags);\n\n"
        "\tgeneric_fillattr(inode, stat);\n\treturn 0;\n}\n"
        "int vfs_statx(int dfd, const char __user *filename, int flags) {\n"
        "\tif ((flags & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT |\n\t\t       AT_EMPTY_PATH | KSTAT_QUERY_FLAGS)) != 0)\n\t\treturn -EINVAL;\n"
        "\treturn 0;\n}\n"
        "int do_readlinkat(int dfd, const char __user *pathname, char __user *buf, int bufsiz) {\n"
        "\tif (bufsiz <= 0)\n\t\treturn -EINVAL;\n\n"
        "retry:\n\terror = user_path_at(dfd, pathname, lookup_flags, &path);\n\treturn error;\n}\n",
    )
    _write(
        kdir / "fs/statfs.c",
        "#include <linux/fs.h>\n"
        "int user_statfs(const char __user *pathname, struct kstatfs *st)\n{\n\tstruct path path;\n\treturn 0;\n}\n",
    )
    _write(
        kdir / "fs/proc/task_mmu.c",
        "#include <linux/mm.h>\nvoid show_map_vma(void) {\n\tif (file) {\n\t\tstruct inode *inode = file_inode(vma->vm_file);\n\t}\n}\n",
    )
    _write(
        kdir / "fs/proc/base.c",
        "#include <linux/proc_fs.h>\nvoid proc_map_files_lookup(void) {\n\tif (vma->vm_file)\n\t\tresult = proc_map_files_instantiate(dir, dentry, task, 0);\n}\n",
    )
    _write(
        kdir / "fs/proc/uptime.c",
        "#include <linux/fs.h>\nint uptime_proc_show(void) {\n\tktime_get_boottime_ts64(&uptime);\n\treturn 0;\n}\n",
    )
    _write(
        kdir / "fs/proc/array.c",
        "void task_state(void) {\n\tseq_put_decimal_ull(m, \"\\nTracerPid:\\t\", tpid);\n}\n",
    )
    _write(
        kdir / "net/unix/af_unix.c",
        "static struct sock *unix_find_other(struct net *net,\n"
        "\t\t\t\t    struct sockaddr_un *sunname, int len,\n"
        "\t\t\t\t    int type, unsigned int hash, int *error)\n{\n\treturn NULL;\n}\n",
    )
    _write(
        kdir / "kernel/sys.c",
        "#include <linux/syscalls.h>\n"
        "SYSCALL_DEFINE2(getpriority, int, which, int, who)\n{\n"
        "\tif (which > PRIO_USER || which < PRIO_PROCESS)\n\t\treturn -EINVAL;\n\treturn 0;\n}\n"
        "SYSCALL_DEFINE5(prctl, int, option, unsigned long, arg2, unsigned long, arg3,\n"
        "\t\tunsigned long, arg4, unsigned long, arg5)\n{\n\treturn 0;\n}\n"
        "SYSCALL_DEFINE1(newuname, struct new_utsname __user *, name)\n{\n"
        "\tstruct new_utsname tmp;\n\n"
        "\tdown_read(&uts_sem);\n\tmemcpy(&tmp, utsname(), sizeof(tmp));\n\tup_read(&uts_sem);\n\treturn 0;\n}\n",
    )
    _write(
        kdir / "drivers/base/soc.c",
        "#include <linux/sys_soc.h>\nssize_t soc_info_get(void) {\n"
        "\tstruct soc_device *soc_dev = container_of(dev, struct soc_device, dev);\n\n"
        "\tif (attr == &dev_attr_machine)\n\t\treturn 0;\n}\n",
    )
    _write(
        root / "frameworks/native/cmds/servicemanager/ServiceManager.cpp",
        "Status ServiceManager::listServices(int32_t dumpPriority) {\n"
        "    for (auto const& [name, service] : mNameToService) {\n"
        "        if ((service.dumpPriority & dumpPriority) == 0) continue;\n"
        "    }\n}\n",
    )
    _write(
        root / "frameworks/base/services/core/java/com/android/server/pm/ComputerEngine.java",
        "public class ComputerEngine {\n    public boolean shouldFilterApplicationInternal() { return false; }\n}\n",
    )
    return kdir


class RomStealthTests(unittest.TestCase):
    def test_config_json_files(self) -> None:
        profiles = json.loads((REPO_ROOT / "config/profiles.json").read_text(encoding="utf-8"))["profiles"]
        self.assertIn("full", profiles)
        self.assertIn("duck-zero", profiles)
        for name, cfg in profiles.items():
            for mod in cfg["modules"]:
                self.assertIn(mod, stealthctl.MODULE_APPLIERS, f"Unknown applier '{mod}' in profile '{name}'")
                self.assertIn(mod, stealthctl.MODULE_AUDITORS, f"Unknown auditor '{mod}' in profile '{name}'")

        hidden = json.loads((REPO_ROOT / "config/default_hidden_packages.json").read_text(encoding="utf-8"))
        self.assertNotIn("org.lineageos.snap", hidden["default_hidden_packages"])
        self.assertNotIn("com.eltavine.duckdetector", hidden["default_hidden_packages"])
        self.assertNotIn("ru.vd171.vdinfos.compat", hidden["default_hidden_packages"])

        signers = json.loads((REPO_ROOT / "config/oem_signers.json").read_text(encoding="utf-8"))["signers"]
        for brand in ("xiaomi", "oppo", "samsung", "google"):
            self.assertIn(brand, signers)
            self.assertIn("O", signers[brand])

    def test_duck_report_parser_synthetic(self) -> None:
        sep = "\n" + ("-" * 80) + "\n"
        sample = sep.join([
            "[✖ DANGER] Bootloader\nVerdict: 5 critical boot integrity signal(s)\nQuick Facts: State: Unlocked",
            "[✔ CLEAR] ADB Runtime\nVerdict: ADB state consistent\nQuick Facts: ADB: Not observed",
            "[ℹ INFO] System Properties\nVerdict: System property scan has reduced coverage\nQuick Facts: Critical: None",
        ])
        with tempfile.TemporaryDirectory() as td:
            rp = Path(td) / "clean.txt"
            _write(rp, sample)
            res = stealthctl.parse_duck_report(rp)
            self.assertEqual(res["total_cards"], 3)
            self.assertEqual(res["danger_software"], 0)
            self.assertEqual(res["danger_hardware_tee"], 1)
            self.assertEqual(res["warning_total"], 0)
            self.assertTrue(res["software_clean"])

            dirty = sample + sep + "[▲ WARNING] SELinux\nVerdict: 1 policy warning\nQuick Facts: Policy: Dirty"
            rp2 = Path(td) / "dirty.txt"
            _write(rp2, dirty)
            res2 = stealthctl.parse_duck_report(rp2)
            self.assertFalse(res2["software_clean"])
            self.assertEqual(res2["warning_total"], 1)

    def test_linux44_android10_dryrun_apply_idempotent_and_audit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _create_synthetic_a10_k44_tree(root)
            env = detect_aosp_env(str(root))
            self.assertEqual(env.android_sdk, 29)
            self.assertEqual(env.kernel_version, (4, 4, 247))
            self.assertEqual(env.servicemanager_kind, "c-a10")
            self.assertEqual(env.pms_kind, "pms-a10-12")

            # Dry-run must not mutate kernel/fs/open.c
            open_before = (env.kernel_dir / "fs/open.c").read_text(encoding="utf-8")
            dry_res = apply_kernel(env, dry_run=True)
            self.assertTrue(all(r.status == "DRY_RUN" for r in dry_res), [r for r in dry_res if r.status != "DRY_RUN"])
            self.assertEqual((env.kernel_dir / "fs/open.c").read_text(encoding="utf-8"), open_before)

            # Real apply for all automated modules
            for fn in (
                apply_kernel,
                apply_bionic,
                apply_init,
                apply_servicemanager,
                apply_framework,
                apply_settings_ui,
                stealthctl.apply_native,
                stealthctl.apply_app,
            ):
                applied = fn(env, dry_run=False)
                bad = [r for r in applied if r.status not in ("APPLIED", "ALREADY")]
                self.assertEqual(bad, [], f"Unexpected statuses from {fn.__name__}: {bad}")

                # Idempotency check: second apply must be 100% ALREADY
                second = fn(env, dry_run=False)
                non_already = [r for r in second if r.status != "ALREADY"]
                self.assertEqual(non_already, [], f"Not idempotent in {fn.__name__}: {non_already}")

            # Verify Settings UI copy never leaks __pycache__ or .pyc files
            leaked_pyc = list((root / "packages/apps/Settings").rglob("*.pyc"))
            self.assertEqual(leaked_pyc, [], f"Leaked .pyc files into Settings: {leaked_pyc}")

            # Audit must pass 100%
            for audit_fn in (
                audit_kernel,
                audit_bionic,
                audit_init,
                audit_servicemanager,
                audit_framework,
                audit_settings_ui,
                stealthctl.audit_native,
                stealthctl.audit_app,
            ):
                results = audit_fn(env)
                fails = [r for r in results if r.status != "OK"]
                self.assertEqual(fails, [], f"Audit failures in {audit_fn.__name__}: {fails}")

    def test_linux510_android13_adaptive_patching_and_port_flagging(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _create_synthetic_a13_k510_tree(root)
            env = detect_aosp_env(str(root))
            self.assertEqual(env.android_sdk, 33)
            self.assertEqual(env.kernel_version, (5, 10, 198))
            self.assertEqual(env.servicemanager_kind, "cpp-a11+")
            self.assertEqual(env.pms_kind, "computer-a13+")

            # Kernel 5.10 adapts automatically on all files present (cpuinfo/random optional in minimal 5.10 fixture)
            k_res = apply_kernel(env, dry_run=False)
            non_opt = [r for r in k_res if "cpuinfo" not in r.component and "boot_id" not in r.component]
            bad = [r for r in non_opt if r.status not in ("APPLIED", "ALREADY")]
            self.assertEqual(bad, [], f"Kernel 5.10 adaptive failures: {bad}")

            # C++ ServiceManager.cpp adapts automatically
            sm_res = apply_servicemanager(env, dry_run=False)
            self.assertEqual([r.status for r in sm_res], ["APPLIED"])
            self.assertIn('name.rfind("lineage", 0) == 0', env.servicemanager_path.read_text(encoding="utf-8"))

            # Android 13 ComputerEngine is cleanly flagged NEEDS_PORT instead of corrupting the file
            svc_res = apply_services(env, dry_run=True)
            pms_item = [r for r in svc_res if r.component == "services.PMS.HideAppList"][0]
            self.assertEqual(pms_item.status, "NEEDS_PORT")

    def test_vendor_ro_build_selinux_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write(root / "vendor/custom/config/common.mk", "PRODUCT_PROPERTY_OVERRIDES += ro.build.selinux=1\n")
            env = detect_aosp_env(str(root))
            self.assertEqual(len(env.ro_build_selinux_hits), 1)

    def test_kernel_core_c_macros_and_ksu_decoupling(self) -> None:
        for rel in ("kernel/common/mm/rom_stealth_prop.c", "kernel/common/include/linux/rom_stealth.h"):
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("CONFIG_KSU", txt, f"{rel} must not depend on CONFIG_KSU")
            opens = len(re.findall(r"^\s*#\s*if(?:def|ndef)?\b", txt, re.M))
            closes = len(re.findall(r"^\s*#\s*endif\b", txt, re.M))
            self.assertEqual(opens, closes, f"Unbalanced #if/#endif in {rel}: {opens} vs {closes}")

    def test_all_python_sources_compile(self) -> None:
        for pyf in REPO_ROOT.rglob("*.py"):
            py_compile.compile(str(pyf), doraise=True)

    def test_shell_scripts_use_lf_only(self) -> None:
        for rel in ("native/sys_cfg_ctl", "native/sys_cfg_sync", "native/init.sys_cfg.rc"):
            raw = (REPO_ROOT / rel).read_bytes()
            self.assertNotIn(b"\r\n", raw, f"{rel} contains Windows CRLF line endings")

    def test_unified_no_hardcoded_device_identities(self) -> None:
        forbidden = ("mi 6x", "mi6x", "wayne", "redmi note 7", "lavender", "ceos 11")
        scan_globs = [
            "app/StealthProfiles/src/**/*.java",
            "native/sys_cfg_ctl",
            "native/sys_cfg_sync",
            "native/libstealth_prop.c",
            "userspace/framework/*.java",
            "userspace/bionic/*.py",
            "userspace/init/*.py",
            "userspace/services/*.py",
            "userspace/servicemanager/*.py",
            "userspace/settings_ui/src/**/*.java",
            "userspace/settings_ui/res/**/*.xml",
        ]
        for pattern in scan_globs:
            for p in REPO_ROOT.glob(pattern):
                if not p.is_file():
                    continue
                low = p.read_text(encoding="utf-8", errors="ignore").lower()
                for token in forbidden:
                    self.assertNotIn(token, low, f"Hardcoded device/ROM token '{token}' found in {p.relative_to(REPO_ROOT)}")

        db_first_line = (REPO_ROOT / "native/stealth_devices.db").read_text(encoding="utf-8").splitlines()[0]
        self.assertEqual(db_first_line, "Stock|Stock (Device Default)|AUTO|AUTO|AUTO|stock")


if __name__ == "__main__":
    unittest.main()
