#!/usr/bin/env python3
"""Isolated unit and integration tests for the modular ROM Stealth repository."""

import json
import py_compile
import re
import sqlite3
import struct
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
from userspace.services.patch_services import apply_services, audit_services
from userspace.settings_ui.patch_settings import apply_settings_ui, audit_settings_ui
from userspace.sepolicy.patch_sepolicy import apply_sepolicy, audit_sepolicy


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
        "int user_statfs(const char __user *pathname, struct kstatfs *st)\n{\n\tstruct path path;\n"
        "\tif (!error) {\n\t\terror = vfs_statfs(&path, st);\n\t\tpath_put(&path);\n\t}\n\treturn 0;\n}\n",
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
        "#include <linux/types.h>\n"
        "void task_state(void) {\n\tseq_printf(m, \"%d\", \n\t\ttgid, pid_nr_ns(pid, ns), ppid, tpid,\n\t\t0);\n}\n",
    )
    _write(
        kdir / "net/unix/af_unix.c",
        "#include <linux/module.h>\n"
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
        kdir / "net/core/rtnetlink.c",
        "#include <linux/netdevice.h>\n"
        "static int rtnl_fill_ifinfo(struct sk_buff *skb, struct net_device *dev) {\n"
        "\tif (dev->addr_len) {\n"
        "\t\tif (nla_put(skb, IFLA_ADDRESS, dev->addr_len, dev->dev_addr) ||\n"
        "\t\t    nla_put(skb, IFLA_BROADCAST, dev->addr_len, dev->broadcast))\n"
        "\t\t\tgoto nla_put_failure;\n\t}\n"
        "nla_put_failure:\n\treturn -EMSGSIZE;\n}\n",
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
        kdir / "kernel/time/posix-timers.c",
        "#include <linux/syscalls.h>\n"
        "SYSCALL_DEFINE2(clock_gettime, const clockid_t, which_clock, struct timespec __user *, tp)\n{\n"
        "\terror = kc->clock_get(which_clock, &kernel_tp);\n\n"
        "\tif (!error && copy_to_user(tp, &kernel_tp, sizeof (kernel_tp)))\n"
        "\t\terror = -EFAULT;\n\treturn error;\n}\n",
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
        "            if (path != null && path.startsWith(DEPRECATE_DATA_PREFIX)) {\n        }\n"
        "        @Override\n        public FileDescriptor open(String path, int flags, int mode) throws ErrnoException {\n"
        "            if (path != null && path.startsWith(DEPRECATE_DATA_PREFIX)) {\n        }\n"
        "        @Override\n        public StructStat stat(String path) throws ErrnoException {\n"
        "            if (path != null && path.startsWith(DEPRECATE_DATA_PREFIX)) {\n        }\n",
    )
    _write(
        fwb / "core/java/android/app/ApplicationPackageManager.java",
        "            PackageInfo pi = mPM.getPackageInfo(packageName,\n                    updateFlagsForPackage(flags, userId), userId);\n"
        "            if (pi != null) {\n                return pi;\n            }\n"
        "    public String getInstallerPackageName(String packageName) {\n        try {\n            return mPM.getInstallerPackageName(packageName);\n        } catch (RemoteException e) { throw e.rethrowFromSystemServer(); }\n    }\n"
        "    public List<ResolveInfo> queryIntentServicesAsUser(Intent intent, int flags, int userId) {\n        try {\n            return Collections.emptyList();\n        } catch (RemoteException e) { throw e.rethrowFromSystemServer(); }\n    }\n",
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
        "                return Global.getStringForUser(resolver, name, userHandle);\n            }\n"
        "            return sNameValueCache.getStringForUser(resolver, name, userHandle);\n"
        '                        throw new SecurityException("Settings.Secure." + name\n'
        '                                + " is deprecated and no longer accessible."\n'
        '                                + " See API documentation for potential replacements.");\n'
        "                    }\n                }\n            }\n\n"
        "            return sNameValueCache.getStringForUser(resolver, name, userHandle);\n"
        "                return Secure.getStringForUser(resolver, name, userHandle);\n            }\n"
        "            return sNameValueCache.getStringForUser(resolver, name, userHandle);\n",
    )
    _write(
        fwb / "telephony/java/android/telephony/TelephonyManager.java",
        "    public String getDeviceId() {\n        try {\n            ITelephony telephony = getITelephony();\n            return null;\n        } catch (Exception e) { return null; }\n    }\n"
        "    public String getDeviceId(int slotIndex) {\n        // FIXME this assumes phoneId == slotIndex\n        try {\n            return null;\n        } catch (Exception e) { return null; }\n    }\n"
        "    public String getImei(int slotIndex) {\n        ITelephony telephony = getITelephony();\n    }\n"
        "    public String getMeid(int slotIndex) {\n        try {\n            return telephony.getMeidForSlot(slotIndex, getOpPackageName());\n        } catch (Exception e) { return null; }\n    }\n"
        "    public String getSimSerialNumber(int subId) {\n        try {\n            return null;\n        } catch (Exception e) { return null; }\n    }\n"
        "    public String getSubscriberId(int subId) {\n        try {\n            return null;\n        } catch (Exception e) { return null; }\n    }\n"
        "    public String getLine1Number(int subId) {\n        String number = null;\n        try {\n            return number;\n        } catch (Exception e) { return null; }\n    }\n"
        "    public List<CellInfo> getAllCellInfo() {\n        try {\n            return null;\n        } catch (Exception e) { return null; }\n    }\n",
    )
    _write(
        fwb / "core/jni/android_os_SystemClock.cpp",
        "#include <string.h>\n"
        "/*\n * JNI registration.\n */\n"
        "static const JNINativeMethod gMethods[] = {\n"
        '    { "uptimeMillis", "()J", (void*) uptimeMillis },\n'
        '    { "elapsedRealtime", "()J", (void*) elapsedRealtime },\n'
        '    { "elapsedRealtimeNanos", "()J", (void*) elapsedRealtimeNano },\n};\n',
    )
    _write(
        fwb / "core/java/android/app/AlarmManager.java",
        "public class AlarmManager {\n"
        "    private void setImpl(@AlarmType int type, long triggerAtMillis, long windowMillis,\n"
        "            long intervalMillis, int flags, PendingIntent operation, final OnAlarmListener listener,\n"
        "            String listenerTag, Handler targetHandler, WorkSource workSource,\n"
        "            AlarmClockInfo alarmClock) {\n"
        "        if (triggerAtMillis < 0) {\n            triggerAtMillis = 0;\n        }\n    }\n}\n",
    )
    _write(
        fwb / "core/java/android/bluetooth/BluetoothAdapter.java",
        "public final class BluetoothAdapter {\n"
        "    public String getAddress() {\n        try { return null; } catch (Exception e) { return null; }\n    }\n"
        "    public String getName() {\n        try { return null; } catch (Exception e) { return null; }\n    }\n"
        "    public Set<BluetoothDevice> getBondedDevices() {\n        if (getState() != STATE_ON) {\n            return Collections.emptySet();\n        }\n        return Collections.emptySet();\n    }\n}\n",
    )
    _write(
        fwb / "core/java/android/accounts/AccountManager.java",
        "public class AccountManager {\n"
        "    public Account[] getAccounts() {\n        return mService.getAccounts(null, mContext.getOpPackageName());\n    }\n"
        "    public Account[] getAccountsAsUser(int userId) {\n        return mService.getAccountsAsUser(null, userId, mContext.getOpPackageName());\n    }\n"
        "    public Account[] getAccountsByTypeAsUser(String type, UserHandle userHandle) {\n"
        "        return mService.getAccountsAsUser(type, userHandle.getIdentifier(),\n                    mContext.getOpPackageName());\n    }\n"
        "    public Account[] getAccountsByTypeForPackage(String type, String packageName) {\n"
        "        return mService.getAccountsByTypeForPackage(type, packageName,\n                    mContext.getOpPackageName());\n    }\n"
        "    public Account[] getAccountsForPackage(String packageName, int uid) {\n"
        "        return mService.getAccountsForPackage(packageName, uid, mContext.getOpPackageName());\n    }\n}\n",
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
        "    }\n"
        "    public final @Nullable Cursor query(final @RequiresPermission.Read @NonNull Uri uri,\n"
        "            @Nullable String[] projection, @Nullable Bundle queryArgs,\n"
        "            @Nullable CancellationSignal cancellationSignal) {\n"
        "        Preconditions.checkNotNull(uri, \"uri\");\n"
        "        return null;\n"
        "    }\n}\n",
    )
    _write(
        fwb / "core/java/android/content/ContentProviderClient.java",
        "public class ContentProviderClient {\n"
        "    public @Nullable Cursor query(@NonNull Uri uri, @Nullable String[] projection,\n"
        "            Bundle queryArgs, @Nullable CancellationSignal cancellationSignal)\n"
        "                    throws RemoteException {\n"
        "        Preconditions.checkNotNull(uri, \"url\");\n"
        "        return null;\n"
        "    }\n}\n",
    )
    _write(
        fwb / "core/java/android/os/BinderProxy.java",
        "public final class BinderProxy {\n"
        "    public boolean transact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {\n"
        "        Binder.checkParcel(this, code, data, \"Unreasonably large binder buffer\");\n"
        "        return transactNative(code, data, reply, flags);\n"
        "    }\n}\n",
    )
    _write(
        fwb / "core/java/android/os/Binder.java",
        "public class Binder {\n"
        "    private boolean execTransactInternal(int code, Parcel data, Parcel reply, int flags) {\n"
        "        boolean res;\n"
        "        try {\n"
        "            res = onTransact(code, data, reply, flags);\n"
        "        } catch (RemoteException e) { res = false; }\n"
        "        return res;\n"
        "    }\n}\n",
    )
    _write(
        fwb / "location/java/android/location/Location.java",
        "public class Location {\n"
        "    public boolean isFromMockProvider() {\n        return (mFieldsMask & HAS_MOCK_PROVIDER_MASK) != 0;\n    }\n"
        "    public void setIsFromMockProvider(boolean isFromMockProvider) {\n"
        "        if (isFromMockProvider) {\n            mFieldsMask |= HAS_MOCK_PROVIDER_MASK;\n"
        "        } else {\n            mFieldsMask &= ~HAS_MOCK_PROVIDER_MASK;\n        }\n    }\n"
        "    public Bundle getExtras() {\n        return mExtras;\n    }\n"
        "    static Location createFromParcel(Parcel in) {\n"
        "            l.mExtras = Bundle.setDefusable(in.readBundle(), true);\n            return l;\n    }\n}\n",
    )
    _write(
        fwb / "packages/SettingsProvider/src/com/android/providers/settings/SettingsProvider.java",
        "public class SettingsProvider {\n"
        "            case Settings.CALL_METHOD_GET_GLOBAL: {\n"
        "                Setting setting = getGlobalSetting(name);\n"
        "                return packageValueForCallResult(setting, isTrackingGeneration(args));\n"
        "            }\n\n"
        "            case Settings.CALL_METHOD_GET_SECURE: {\n"
        "                Setting setting = getSecureSetting(name, requestingUserId,\n"
        "                        /*enableOverride=*/ true);\n"
        "                return packageValueForCallResult(setting, isTrackingGeneration(args));\n"
        "            }\n"
        "    private Cursor getAllGlobalSettings(String[] projection) { return null; }\n"
        "        // Get the value.\n        synchronized (mLock) {\n"
        "            return mSettingsRegistry.getSettingLocked(SETTINGS_TYPE_GLOBAL,\n                    UserHandle.USER_SYSTEM, name);\n        }\n"
        "        // Not the SSAID; do a straight lookup\n        synchronized (mLock) {\n"
        "            return mSettingsRegistry.getSettingLocked(SETTINGS_TYPE_SECURE,\n                    owningUserId, name);\n        }\n"
        "        final SettingsState ssaidSettings = mSettingsRegistry.getSettingsLocked(\n                SETTINGS_TYPE_SSAID, owningUserId);\n\n        if (instantSsaid != null) {\n}\n",
    )
    _write(
        fwb / "services/core/java/com/android/server/pm/PackageManagerService.java",
        "public class PackageManagerService {\n"
        "    volatile boolean mSystemReady;\n"
        "        // if the target and caller are the same application, don't filter\n        if (isCallerSameApp(ps.name, callingUid)) {\n            return false;\n        }\n"
        "        for (int i = resolveInfos.size() - 1; i >= 0; i--) {\n"
        "            final ResolveInfo info = resolveInfos.get(i);\n"
        "            // remove locally resolved instant app web results when disabled\n"
        "        }\n"
        "        mSystemReady = true;\n        final ContentResolver resolver = mContext.getContentResolver();\n}\n",
    )
    _write(
        fwb / "services/core/java/com/android/server/location/LocationManagerService.java",
        "public class LocationManagerService {\n"
        "    public void setTestProviderLocation(String provider, Location loc, String opPackageName) {\n"
        "        Location location = new Location(loc);\n        location.setIsFromMockProvider(true);\n    }\n"
        "    public void addTestProvider(String name) {\n"
        "        ProviderProperties properties = new ProviderProperties(\n"
        "                requiresNetwork, requiresSatellite, requiresCell, hasMonetaryCost,\n"
        "                supportsAltitude, supportsSpeed, supportsBearing, powerRequirement, accuracy);\n    }\n"
        "    public List<String> getAllProviders() {\n"
        "            for (LocationProvider p : mProviders) {\n                out.add(p.getName());\n            }\n    }\n}\n",
    )
    _write(
        fwb / "services/core/java/com/android/server/appop/AppOpsService.java",
        "public class AppOpsService {\n"
        "    int checkOperation() {\n"
        "        if (isOpRestrictedDueToSuspend(code, packageName, uid)) {\n            return AppOpsManager.MODE_IGNORED;\n        }\n"
        "        return 0;\n    }\n}\n",
    )
    _write(
        fwb / "services/core/java/com/android/server/am/ActivityManagerService.java",
        "public class ActivityManagerService {\n"
        "    void systemReady() {\n            mAppOpsService.systemReady();\n            mSystemReady = true;\n        }\n    }\n"
        "    void registerReceiver() {\n"
        "        // The first sticky in the list is returned directly back to the client.\n"
        "        Intent sticky = allSticky != null ? allSticky.get(0) : null;\n    }\n}\n",
    )
    _write(
        fwb / "services/core/java/com/android/server/am/ProcessList.java",
        "public final class ProcessList {\n"
        "    void addProcessLocked(ProcessRecord proc) {\n"
        "        if (proc.isolated) {\n            mIsolatedProcesses.put(proc.uid, proc);\n        }\n    }\n"
        "    void removeProcessLocked(int uid) {\n"
        "        mIsolatedProcesses.remove(uid);\n    }\n}\n",
    )
    _write(
        fwb / "core/java/android/net/NetworkCapabilities.java",
        "public final class NetworkCapabilities {\n"
        "    public boolean hasTransport(@Transport int transportType) {\n"
        "        return isValidTransport(transportType) && ((mTransportTypes & (1 << transportType)) != 0);\n"
        "    }\n}\n",
    )
    _write(
        kdir / "net/ipv4/tcp_ipv4.c",
        "#include <net/tcp.h>\n"
        "static int tcp4_seq_show(struct seq_file *seq, void *v)\n{\n"
        "\tif (v == SEQ_START_TOKEN) {\n"
        "\t\tseq_puts(seq, \"  sl  local_address rem_address   st tx_queue \"\n"
        "\t\t\t   \"rx_queue tr tm->when retrnsmt   uid  timeout \"\n"
        "\t\t\t   \"inode\");\n"
        "\t\tgoto out;\n"
        "\t}\n"
        "out:\n\treturn 0;\n}\n",
    )
    _write(
        root / "system/sepolicy/public/app.te",
        "neverallow { domain -appdomain -installd -system_server } app_data_file:file write;\n",
    )
    _write(
        root / "system/sepolicy/public/keystore.te",
        "neverallow { domain -keystore -init } keystore_data_file:dir *;\n",
    )
    _write(
        root / "system/sepolicy/public/domain.te",
        "define(`dac_override_allowed', `{\n  init\n  installd\n}')\n"
        "neverallow { domain -appdomain -installd } { app_data_file privapp_data_file }:lnk_file read;\n"
        "neverallow { domain -init -keystore } keystore_data_file:file write;\n"
        "neverallow { domain -init -system_server } system_data_file:file write;\n"
        "neverallow { domain -init } self:capability { dac_override };\n",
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
        "int user_statfs(const char __user *pathname, struct kstatfs *st)\n{\n\tstruct path path;\n"
        "\tif (!error) {\n\t\terror = vfs_statfs(&path, st);\n\t\tpath_put(&path);\n\t}\n\treturn 0;\n}\n",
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
        "#include <linux/types.h>\nvoid task_state(void) {\n\tseq_put_decimal_ull(m, \"\\nTracerPid:\\t\", tpid);\n}\n",
    )
    _write(
        kdir / "net/unix/af_unix.c",
        "#include <linux/module.h>\n"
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
                apply_sepolicy,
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

            # Verify services automated hooks (SettingsProvider, PMS, LocationManagerService, AppOpsService, AMS) apply cleanly
            svc_res = apply_services(env, dry_run=False)
            svc_auto = [r for r in svc_res if not r.component.startswith(("services.A11y", "services.Adb"))]
            bad_svc = [r for r in svc_auto if r.status not in ("APPLIED", "ALREADY")]
            self.assertEqual(bad_svc, [], f"Unexpected statuses in services auto hooks: {bad_svc}")
            svc_res2 = apply_services(env, dry_run=False)
            svc_auto2 = [r for r in svc_res2 if not r.component.startswith(("services.A11y", "services.Adb"))]
            self.assertTrue(all(r.status == "ALREADY" for r in svc_auto2), svc_auto2)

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
                audit_sepolicy,
                stealthctl.audit_native,
                stealthctl.audit_app,
            ):
                results = audit_fn(env)
                fails = [r for r in results if r.status != "OK"]
                self.assertEqual(fails, [], f"Audit failures in {audit_fn.__name__}: {fails}")

            # Verify v39.1 7-app hardening hooks landed in synthetic A10 + K4.4 tree
            self.assertIn("rom_stealth_get_conf_data_prctl", (env.kernel_dir / "kernel/sys.c").read_text(encoding="utf-8"))
            self.assertIn("rom_stealth_hide_tcp4", (env.kernel_dir / "net/ipv4/tcp_ipv4.c").read_text(encoding="utf-8"))
            self.assertIn("shouldHideVpn()", (root / "frameworks/base/core/java/android/net/NetworkCapabilities.java").read_text(encoding="utf-8"))
            self.assertIn("rom_stealth_isolated_add", (root / "frameworks/base/services/core/java/com/android/server/am/ProcessList.java").read_text(encoding="utf-8"))
            self.assertIn("0x53544C53U", (root / "bionic/libc/system_properties/system_properties.cpp").read_text(encoding="utf-8"))

    def test_linux61_android14_universal_and_mock_location_stack(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            kdir = root / "kernel/google/zuma"
            _write(root / "build/make/core/version_defaults.mk", "PLATFORM_SDK_VERSION := 34\nPLATFORM_VERSION.UP1A := 14\n")
            _write(kdir / "Makefile", "VERSION = 6\nPATCHLEVEL = 1\nSUBLEVEL = 75\n")
            _write(kdir / "mm/Makefile", "obj-y += util.o\n")
            _write(
                kdir / "security/selinux/ss/services.c",
                "#include <linux/kernel.h>\nint string_to_context_struct(void) {\n"
                "\ttypdatum = symtab_search(&policydb->p_types, scontextp);\n\tif (!typdatum || typdatum->attribute)\n\t\tgoto out;\nout:\n\treturn 0;\n}\n",
            )
            _write(
                kdir / "security/selinux/selinuxfs.c",
                "#include <linux/kernel.h>\nssize_t sel_write_access(void) {\n"
                "\tsecurity_compute_av_user(&selinux_state, ssid, tsid, tclass, &avd);\n\n"
                "\tlength = scnprintf(buf, SIMPLE_TRANSACTION_LIMIT, \"%x\", avd.seqno);\n\treturn length;\n}\n",
            )
            _write(
                kdir / "fs/open.c",
                "#include <linux/fs.h>\n"
                "long do_faccessat(int dfd, const char __user *filename, int mode, int flags) {\n"
                "\tif (mode & ~S_IRWXO)\t/* where's F_OK, X_OK, W_OK, R_OK? */\n\t\treturn -EINVAL;\n\treturn 0;\n}\n"
                "static long do_sys_openat2(int dfd, const char __user *filename, struct open_how *how) {\n"
                "\tstruct open_flags op;\n"
                "\tint fd = build_open_flags(how, &op);\n"
                "\tstruct filename *tmp;\n\n"
                "\tif (fd)\n\t\treturn fd;\n\n"
                "\ttmp = getname(filename);\n\tif (IS_ERR(tmp))\n\t\treturn PTR_ERR(tmp);\n\n"
                "\tfd = get_unused_fd_flags(how->flags);\n\tif (fd >= 0) {\n"
                "\t\tstruct file *f = do_filp_open(dfd, tmp, &op);\n"
                "\t\tif (IS_ERR(f)) {\n\t\t\tput_unused_fd(fd);\n\t\t\tfd = PTR_ERR(f);\n"
                "\t\t} else {\n\t\t\tfsnotify_open(f);\n\t\t\tfd_install(fd, f);\n\t\t}\n\t}\n\treturn fd;\n}\n",
            )
            _write(
                kdir / "fs/stat.c",
                "#include <linux/fs.h>\nint vfs_getattr_nosec(void) {\n"
                "\tif (inode->i_op->getattr)\n\t\treturn inode->i_op->getattr(mnt_userns, path, stat,\n\t\t\t\t\t    request_mask, query_flags);\n\n"
                "\tgeneric_fillattr(mnt_userns, inode, stat);\n\treturn 0;\n}\n"
                "int vfs_statx(void) {\n\tif ((flags & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT |\n\t\t       AT_EMPTY_PATH | KSTAT_QUERY_FLAGS)) != 0)\n\t\treturn -EINVAL;\n\treturn 0;\n}\n"
                "int do_readlinkat(void) {\n\tif (bufsiz <= 0)\n\t\treturn -EINVAL;\n\nretry:\n\terror = user_path_at(dfd, pathname, lookup_flags, &path);\n\treturn error;\n}\n",
            )
            _write(
                kdir / "fs/proc/task_mmu.c",
                "#include <linux/mm.h>\nvoid show_map_vma(void) {\n\tif (file) {\n\t\tstruct inode *inode = file_inode(file);\n\t}\n}\n",
            )
            _write(
                kdir / "fs/proc/stat.c",
                "#include <linux/proc_fs.h>\nstatic int show_stat(struct seq_file *p, void *v) {\n"
                '\tseq_printf(p,\n\t\t"\\nctxt %llu\\n"\n\t\t"btime %llu\\n"\n\t\t"processes %lu\\n"\n\t\t"procs_running %u\\n"\n\t\t"procs_blocked %u\\n",\n'
                "\t\tnr_context_switches(),\n\t\t(unsigned long long)boottime.tv_sec,\n\t\ttotal_forks,\n\t\tnr_running(),\n\t\tnr_iowait());\n\treturn 0;\n}\n",
            )
            _write(
                kdir / "fs/proc/version.c",
                "#include <linux/utsname.h>\nstatic int version_proc_show(struct seq_file *m, void *v) {\n"
                "\tseq_printf(m, linux_proc_banner,\n\t\tutsname()->sysname,\n\t\tutsname()->release,\n\t\tutsname()->version);\n\treturn 0;\n}\n",
            )
            _write(
                kdir / "fs/readdir.c",
                "#include <linux/fs.h>\nstatic bool filldir(void) {\n"
                "\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn false;\n"
                "\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn false;\n\td_ino = ino;\n\treturn true;\n}\n"
                "static bool filldir64(void) {\n"
                "\tbuf->error = verify_dirent_name(name, namlen);\n\tif (unlikely(buf->error))\n\t\treturn false;\n"
                "\tbuf->error = -EINVAL;\t/* only used if we fail.. */\n\tif (reclen > buf->count)\n\t\treturn false;\n\tprev_reclen = buf->prev_reclen;\n\treturn true;\n}\n",
            )
            _write(
                kdir / "drivers/char/random.c",
                "#include <linux/random.h>\n"
                "static int proc_do_uuid(struct ctl_table *table, int write, void *buf, size_t *lenp, loff_t *ppos) {\n"
                "\tchar uuid_string[UUID_STRING_LEN + 1];\n"
                "\tuuid = table->data;\n\tif (!uuid) {\n\t\tuuid = tmp_uuid;\n\t\tgenerate_random_uuid(uuid);\n\t} else {\n\t}\n"
                "\treturn proc_dostring(&fake_table, 0, buf, lenp, ppos);\n}\n",
            )
            _write(
                kdir / "net/core/dev_ioctl.c",
                "#include <linux/netdevice.h>\n"
                "int dev_ioctl(void) {\n\tcase SIOCGIFHWADDR:\n\t\tret = dev_get_mac_address(&ifr->ifr_hwaddr, net, ifr->ifr_name);\n\t\treturn ret;\n}\n",
            )
            _write(
                kdir / "net/core/dev.c",
                "#include <linux/netdevice.h>\n"
                "int dev_get_mac_address(struct sockaddr *sa, struct net *net, char *dev_name) {\n"
                "\tif (!dev->addr_len)\n\t\tmemset(sa->sa_data, 0, size);\n"
                "\telse\n\t\tmemcpy(sa->sa_data, dev->dev_addr,\n\t\t       min_t(size_t, size, dev->addr_len));\n\treturn 0;\n}\n",
            )
            _write(
                kdir / "net/core/rtnetlink.c",
                "#include <linux/netdevice.h>\n"
                "static int rtnl_fill_ifinfo(struct sk_buff *skb, struct net_device *dev) {\n"
                "\tif (dev->addr_len) {\n"
                "\t\tif (nla_put(skb, IFLA_ADDRESS, dev->addr_len, dev->dev_addr) ||\n"
                "\t\t    nla_put(skb, IFLA_BROADCAST, dev->addr_len, dev->broadcast))\n"
                "\t\t\tgoto nla_put_failure;\n\t}\n"
                "\tif (memchr_inv(dev->perm_addr, '\\0', dev->addr_len) &&\n"
                "\t    nla_put(skb, IFLA_PERM_ADDRESS, dev->addr_len, dev->perm_addr))\n"
                "\t\tgoto nla_put_failure;\n"
                "nla_put_failure:\n\treturn -EMSGSIZE;\n}\n",
            )
            _write(
                kdir / "fs/statfs.c",
                "#include <linux/fs.h>\n"
                "int user_statfs(const char __user *pathname, struct kstatfs *st)\n{\n\tstruct path path;\n"
                "\tif (!error) {\n\t\terror = vfs_statfs(&path, st);\n\t\tpath_put(&path);\n\t}\n\treturn 0;\n}\n",
            )
            _write(
                kdir / "net/unix/af_unix.c",
                "#include <linux/module.h>\n"
                "static struct sock *unix_find_abstract(struct net *net,\n"
                "\t\t\t\t       struct sockaddr_un *sunaddr,\n"
                "\t\t\t\t       int addr_len, int type)\n{\n\treturn NULL;\n}\n",
            )
            _write(
                kdir / "kernel/sys.c",
                "#include <linux/syscalls.h>\n"
                "SYSCALL_DEFINE2(getpriority, int, which, int, who)\n{\n\tif (which > PRIO_USER || which < PRIO_PROCESS)\n\t\treturn -EINVAL;\n\treturn 0;\n}\n"
                "SYSCALL_DEFINE5(prctl, int, option, unsigned long, arg2, unsigned long, arg3,\n\t\tunsigned long, arg4, unsigned long, arg5)\n{\n\treturn 0;\n}\n"
                "SYSCALL_DEFINE1(newuname, struct new_utsname __user *, name)\n{\n\tstruct new_utsname tmp;\n\n\tdown_read(&uts_sem);\n\tmemcpy(&tmp, utsname(), sizeof(tmp));\n\tup_read(&uts_sem);\n\treturn 0;\n}\n",
            )
            _write(
                kdir / "drivers/base/soc.c",
                "#include <linux/sys_soc.h>\nstatic ssize_t soc_info_show(void) {\n"
                "\tstruct soc_device *soc_dev = container_of(dev, struct soc_device, dev);\n\tconst char *output;\n\n"
                "\tif (attr == &dev_attr_machine)\n\t\treturn 0;\n}\n",
            )

            fwb = root / "frameworks/base"
            _write(
                root / "bionic/libc/system_properties/system_properties.cpp",
                "#include <unistd.h>\n"
                "#define SERIAL_DIRTY(serial) ((serial)&1)\n"
                "#define SERIAL_VALUE_LEN(serial) ((serial) >> 24)\n"
                "const prop_info* SystemProperties::Find(const char* name) {\n  if (!initialized_) {\n    return nullptr;\n  }\n  return nullptr;\n}\n"
                "int SystemProperties::Read(const prop_info* pi, char* name, char* value) {\n"
                "  uint32_t serial = ReadMutablePropertyValue(pi, value);\n  return 0;\n}\n"
                "void SystemProperties::ReadCallback(const prop_info* pi,\n"
                "                                    void (*callback)(void* cookie, const char* name,\n"
                "                                                     const char* value, uint32_t serial),\n"
                "                                    void* cookie) {\n"
                "  // Read only properties don't need to copy the value to a temporary buffer, since it can never\n"
                "  // change.  We use relaxed memory order on the serial load for the same reason.\n"
                "  if (is_read_only(pi->name)) { return; }\n}\n"
                "int SystemProperties::Get(const char* name, char* value) {\n  const prop_info* pi = Find(name);\n  return 0;\n}\n"
                "int SystemProperties::Foreach(void (*propfn)(const prop_info* pi, void* cookie), void* cookie) {\n"
                "  if (!initialized_) {\n    return -1;\n  }\n\n"
                "  contexts_->ForEach(propfn, cookie);\n\n  return 0;\n}\n",
            )
            _write(
                fwb / "core/java/android/app/ActivityThread.java",
                "public final class ActivityThread {\n"
                "    private void handleBindApplication(AppBindData data) {\n"
                "        Process.setStartTimes(SystemClock.elapsedRealtime(), SystemClock.uptimeMillis(),\n"
                "                data.startRequestedElapsedTime, data.startRequestedUptime);\n"
                "        AppCompatCallbacks.install(data.disabledCompatChanges);\n"
                "    }\n"
                "    static class AndroidOs {\n"
                "        @Override\n        public boolean access(String path, int mode) throws ErrnoException {\n"
                "            if (path != null && path.startsWith(DEPRECATE_DATA_PREFIX)) {\n        }\n"
                "        @Override\n        public FileDescriptor open(String path, int flags, int mode) throws ErrnoException {\n"
                "            if (path != null && path.startsWith(DEPRECATE_DATA_PREFIX)) {\n        }\n"
                "        @Override\n        public StructStat stat(String path) throws ErrnoException {\n"
                "            if (path != null && path.startsWith(DEPRECATE_DATA_PREFIX)) {\n        }\n"
                "    }\n}\n",
            )
            _write(
                fwb / "core/java/android/location/Location.java",
                "public class Location {\n"
                "    public boolean isMock() {\n        return (mFieldsMask & HAS_MOCK_PROVIDER_MASK) != 0;\n    }\n"
                "    public void setMock(boolean mock) {\n        if (mock) {\n            mFieldsMask |= HAS_MOCK_PROVIDER_MASK;\n        } else {\n            mFieldsMask &= ~HAS_MOCK_PROVIDER_MASK;\n        }\n    }\n"
                "    public @Nullable Bundle getExtras() {\n        return mExtras;\n    }\n"
                "    static Location createFromParcel(Parcel in) {\n"
                "            l.mExtras = Bundle.setDefusable(in.readBundle(), true);\n            return l;\n    }\n}\n",
            )
            _write(
                fwb / "core/java/android/provider/Settings.java",
                "                return Global.getStringForUser(resolver, name, userHandle);\n            }\n\n"
                "            return sNameValueCache.getStringForUser(resolver, name, userHandle);\n"
                '                throw new SecurityException("Settings.Secure." + name + " is deprecated and no" +\n'
                '                        " longer accessible. See API documentation for potential replacements.");\n'
                "            }\n\n"
                "            return sNameValueCache.getStringForUser(resolver, name, userHandle);\n"
                "                return System.getStringForUser(resolver, name, userHandle);\n            }\n"
                "            return sNameValueCache.getStringForUser(resolver, name, userHandle);\n",
            )
            _write(
                fwb / "core/jni/android_os_SystemClock.cpp",
                "#include <string.h>\n"
                "/*\n * JNI registration.\n */\n"
                "static const JNINativeMethod gMethods[] = {\n"
                '    { "uptimeMillis", "()J", (void*) uptimeMillis },\n'
                '    { "uptimeNanos", "()J", (void*) uptimeNanos },\n'
                '    { "elapsedRealtime", "()J", (void*) elapsedRealtime },\n'
                '    { "elapsedRealtimeNanos", "()J", (void*) elapsedRealtimeNano },\n};\n',
            )
            _write(
                fwb / "apex/jobscheduler/framework/java/android/app/AlarmManager.java",
                "public class AlarmManager {\n"
                "    private void setImpl(@AlarmType int type, long triggerAtMillis, long windowMillis,\n"
                "            long intervalMillis, int flags, PendingIntent operation, final OnAlarmListener listener,\n"
                "            String listenerTag, Handler targetHandler, WorkSource workSource,\n"
                "            AlarmClockInfo alarmClock) {\n"
                "        final Handler handlerToUse = (targetHandler != null) ? targetHandler : mMainThreadHandler;\n    }\n}\n",
            )
            _write(
                root / "packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothAdapter.java",
                "public final class BluetoothAdapter {\n"
                "    public String getAddress() {\n        try { return null; } catch (Exception e) { return null; }\n    }\n"
                "    public String getName() {\n        try { return null; } catch (Exception e) { return null; }\n    }\n"
                "    public Set<BluetoothDevice> getBondedDevices() {\n        if (getState() != STATE_ON) {\n            return Collections.emptySet();\n        }\n        return Collections.emptySet();\n    }\n}\n",
            )
            _write(
                fwb / "core/java/android/app/ApplicationPackageManager.java",
                "            PackageInfo pi = mPM.getPackageInfo(packageName,\n                    updateFlagsForPackage(flags.getValue(), userId), userId);\n"
                "            if (pi != null) {\n                return pi;\n            }\n"
                "    public List<ResolveInfo> queryIntentServicesAsUser(Intent intent, ResolveInfoFlags flags,\n            int userId) {\n        try {\n            return Collections.emptyList();\n        } catch (RemoteException e) { throw e.rethrowFromSystemServer(); }\n    }\n",
            )
            _write(
                fwb / "core/java/android/accounts/AccountManager.java",
                "public class AccountManager {\n"
                "    public Account[] getAccountsAsUser(int userId) {\n        return mAccountsForUserCache.query(userAndPackage);\n    }\n"
                "    public Account[] getAccountsByTypeAsUser(String type, UserHandle userHandle) {\n"
                "        return mService.getAccountsAsUser(type, userHandle.getIdentifier(),\n                    mContext.getOpPackageName());\n    }\n"
                "    public Account[] getAccountsByTypeForPackage(String type, String packageName) {\n"
                "        return mService.getAccountsByTypeForPackage(type, packageName,\n                    mContext.getOpPackageName());\n    }\n"
                "    public Account[] getAccountsForPackage(String packageName, int uid) {\n"
                "        return mService.getAccountsForPackage(packageName, uid, mContext.getOpPackageName());\n    }\n}\n",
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
                "    }\n"
                "    public final @Nullable Cursor query(final @RequiresPermission.Read @NonNull Uri uri,\n"
                "            @Nullable String[] projection, @Nullable Bundle queryArgs,\n"
                "            @Nullable CancellationSignal cancellationSignal) {\n"
                "        Objects.requireNonNull(uri, \"uri\");\n"
                "        return null;\n"
                "    }\n}\n",
            )
            _write(
                fwb / "core/java/android/content/ContentProviderClient.java",
                "public class ContentProviderClient {\n"
                "    public @Nullable Cursor query(@NonNull Uri uri, @Nullable String[] projection,\n"
                "            Bundle queryArgs, @Nullable CancellationSignal cancellationSignal)\n"
                "                    throws RemoteException {\n"
                "        Objects.requireNonNull(uri, \"url\");\n"
                "        return null;\n"
                "    }\n}\n",
            )
            _write(
                fwb / "core/java/android/os/BinderProxy.java",
                "public final class BinderProxy {\n"
                "    public boolean transact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {\n"
                "        Binder.checkParcel(this, code, data, \"Unreasonably large binder buffer\");\n"
                "        return transactNative(code, data, reply, flags);\n"
                "    }\n}\n",
            )
            _write(
                fwb / "core/java/android/os/Binder.java",
                "public class Binder {\n"
                "    private boolean execTransactInternal(int code, Parcel data, Parcel reply, int flags) {\n"
                "        boolean res;\n"
                "        if ((flags & FLAG_COLLECT_NOTED_APP_OPS) != 0) {\n"
                "            res = onTransact(code, data, reply, flags);\n"
                "        } else {\n"
                "            res = onTransact(code, data, reply, flags);\n"
                "        }\n"
                "        return res;\n"
                "    }\n}\n",
            )
            _write(
                root / "packages/modules/Wifi/framework/java/android/net/wifi/WifiInfo.java",
                "public class WifiInfo {\n    public String getSSID() {\n        if (mWifiSsid != null) {\n            return mWifiSsid.toString();\n        }\n        return null;\n    }\n"
                "    public String getBSSID() {\n        return mBSSID;\n    }\n"
                "    public String getMacAddress() {\n        return mMacAddress;\n    }\n}\n",
            )
            _write(
                fwb / "services/core/java/com/android/server/pm/ComputerEngine.java",
                "public class ComputerEngine {\n"
                "    boolean shouldFilterApplication() {\n"
                "        // if the target and caller are the same application, don't filter\n"
                "        if (isCallerSameApp(ps.getPackageName(), callingUid)) {\n            return false;\n        }\n"
                "        return false;\n    }\n}\n",
            )
            _write(
                fwb / "services/core/java/com/android/server/location/provider/MockLocationProvider.java",
                "public class MockLocationProvider {\n    public void setProviderLocation(Location l) {\n"
                "        Location location = new Location(l);\n        location.setIsFromMockProvider(true);\n    }\n}\n",
            )
            _write(
                fwb / "services/core/java/com/android/server/location/LocationManagerService.java",
                "public class LocationManagerService {\n"
                "    public void addTestProvider(String provider, ProviderProperties properties) {\n"
                "        final LocationProviderManager manager = getOrAddLocationProviderManager(provider);\n"
                "        manager.setMockProvider(new MockLocationProvider(properties, identity));\n    }\n"
                "    public List<String> getAllProviders() {\n"
                "        for (LocationProviderManager manager : mProviderManagers) {\n"
                "            if (manager.isVisibleToCaller()) {\n"
                "                providers.add(manager.getName());\n            }\n        }\n    }\n}\n",
            )
            _write(
                fwb / "services/core/java/com/android/server/appop/AppOpsService.java",
                "public class AppOpsService {\n"
                "    int checkOperation() {\n"
                "        if (isOpRestrictedLocked(uid, code, packageName, attributionTag, 0)) {\n            return AppOpsManager.MODE_IGNORED;\n        }\n"
                "        return 0;\n    }\n}\n",
            )
            _write(
                fwb / "services/core/java/com/android/server/am/ActivityManagerService.java",
                "public class ActivityManagerService {\n"
                "    void systemReady() {\n            mAppOpsService.systemReady();\n            mProcessList.onSystemReady();\n            mAppRestrictionController.onSystemReady();\n            mSystemReady = true;\n            t.traceEnd();\n        }\n    }\n"
                "    void registerReceiver() {\n"
                "        // The first sticky in the list is returned directly back to the client.\n"
                "        Intent sticky = allSticky != null ? allSticky.get(0).intent : null;\n    }\n}\n",
            )
            _write(
                root / "system/sepolicy/private/domain.te",
                "neverallow {\n    domain\n    -appdomain\n    -installd\n} { privapp_data_file app_data_file }:dir_file_class_set { create unlink };\n",
            )

            env = detect_aosp_env(str(root))
            self.assertEqual(env.android_sdk, 34)
            self.assertEqual(env.kernel_version, (6, 1, 75))
            self.assertEqual(env.pms_kind, "computer-a13+")

            # Kernel 6.1 hooks must use `return true;` in bool filldir/filldir64, dynamic uname sanitizer, and prctl sprop lookup
            k_res = apply_kernel(env, dry_run=False)
            present_k = [r for r in k_res if r.status != "MISSING"]
            self.assertTrue(all(r.status in ("APPLIED", "ALREADY") for r in present_k), present_k)
            rdir_txt = (kdir / "fs/readdir.c").read_text(encoding="utf-8")
            self.assertIn("return true;", rdir_txt)
            self.assertNotIn("return 0;", rdir_txt)
            ver_txt = (kdir / "fs/proc/version.c").read_text(encoding="utf-8")
            self.assertIn("rom_stealth_format_proc_version", ver_txt)
            self.assertNotIn("4.4.192", ver_txt)
            sys_txt = (kdir / "kernel/sys.c").read_text(encoding="utf-8")
            self.assertIn("0x53544C51U", sys_txt)
            open_txt = (kdir / "fs/open.c").read_text(encoding="utf-8")
            self.assertIn("rom_stealth_check_open_path(filename, how->flags)", open_txt)
            self.assertIn("rom_stealth_maybe_wrap_prop_file(f)", open_txt)
            rand_txt = (kdir / "drivers/char/random.c").read_text(encoding="utf-8")
            self.assertIn("snprintf(uuid_string, sizeof(uuid_string)", rand_txt)
            self.assertIn("proc_dostring(&fake_table, 0, buf, lenp, ppos)", rand_txt)
            dev_txt = (kdir / "net/core/dev.c").read_text(encoding="utf-8")
            self.assertIn("stealth_lookup_boot_id(_suid, _bid", dev_txt)
            self.assertIn("char _crel[sizeof(tmp.release)] = {0};", sys_txt)
            self.assertIn("0x53544C52U", sys_txt)
            rtnl_txt = (kdir / "net/core/rtnetlink.c").read_text(encoding="utf-8")
            self.assertIn("rom_stealth_rtnl_mac", rtnl_txt)
            self.assertIn("rom_stealth_rtnl_perm_mac", rtnl_txt)
            statfs_txt = (kdir / "fs/statfs.c").read_text(encoding="utf-8")
            self.assertIn("rom_stealth_adjust_statfs(pathname, st);", statfs_txt)

            # Sepolicy private/domain.te multi-line neverallow must exempt -sys_cfg_sync
            se_res = apply_sepolicy(env, dry_run=False)
            self.assertTrue(all(r.status in ("APPLIED", "ALREADY", "SKIPPED") for r in se_res), se_res)
            self.assertIn("-sys_cfg_sync", (root / "system/sepolicy/private/domain.te").read_text(encoding="utf-8"))

            # Bionic A14: zero-trampoline per-profile loader + A12-14 Read/ReadCallback variants apply & audit cleanly
            bi_res = apply_bionic(env, dry_run=False)
            self.assertTrue(all(r.status in ("APPLIED", "ALREADY") for r in bi_res), bi_res)
            bi_res2 = apply_bionic(env, dry_run=False)
            self.assertTrue(all(r.status == "ALREADY" for r in bi_res2), bi_res2)
            self.assertTrue(all(r.status == "OK" for r in audit_bionic(env)), audit_bionic(env))

            # Framework A14: ActivityThread 4-arg setStartTimes + AndroidOs, core/java Location.java, Settings.java A14, PackageInfoFlags, Mainline Wifi, Binder/BinderProxy, ContentResolver/CPC, AccountManager all match
            fw_res = apply_framework(env, dry_run=False)
            present_fw = [
                r for r in fw_res
                if r.status != "MISSING"
                and not r.component.endswith("getInstallerPackageName")
                and r.component != "framework.AccountManager.getAccounts"
            ]
            self.assertTrue(all(r.status in ("APPLIED", "ALREADY") for r in present_fw), present_fw)
            loc_txt = (fwb / "core/java/android/location/Location.java").read_text(encoding="utf-8")
            self.assertIn("l.setMock(false);", loc_txt)
            self.assertIn("l.getElapsedRealtimeNanos()", loc_txt)
            self.assertNotIn("mElapsedRealtimeNanos", loc_txt)
            self.assertNotIn("setIsFromMockProvider", loc_txt)
            bi_txt = (fwb / "core/java/android/os/Binder.java").read_text(encoding="utf-8")
            self.assertEqual(bi_txt.count("maybeBuildIncomingBinderData("), 2)
            bp_txt = (fwb / "core/java/android/os/BinderProxy.java").read_text(encoding="utf-8")
            self.assertIn("maybeHandleBinderProxyTransact(", bp_txt)
            bt_txt = (root / "packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothAdapter.java").read_text(encoding="utf-8")
            self.assertIn("Class.forName(\"android.app.StealthProfileHook\")", bt_txt)
            self.assertNotIn("android.app.StealthProfileHook.getSpoofedBtAddress()", bt_txt)
            alm_txt = (fwb / "apex/jobscheduler/framework/java/android/app/AlarmManager.java").read_text(encoding="utf-8")
            self.assertIn("rom_stealth_alarm_boottime", alm_txt)
            sc_txt = (fwb / "core/jni/android_os_SystemClock.cpp").read_text(encoding="utf-8")
            self.assertIn("android_os_SystemClock_elapsedRealtimeNanos", sc_txt)
            # Second apply of framework must be 100% ALREADY on present files
            fw_res2 = apply_framework(env, dry_run=False)
            present_fw2 = [
                r for r in fw_res2
                if r.status != "MISSING"
                and not r.component.endswith("getInstallerPackageName")
                and r.component != "framework.AccountManager.getAccounts"
            ]
            self.assertTrue(all(r.status == "ALREADY" for r in present_fw2), present_fw2)

            # Services A14: ComputerEngine, MockLocationProvider, LocationManagerService, AppOpsService, AMS all apply cleanly
            svc_res = apply_services(env, dry_run=False)
            present_svc = [r for r in svc_res if r.status != "MISSING"]
            self.assertTrue(all(r.status in ("APPLIED", "ALREADY") for r in present_svc), present_svc)
            ams_txt = (fwb / "services/core/java/com/android/server/am/ActivityManagerService.java").read_text(encoding="utf-8")
            self.assertIn("KEY_ISO_STORAGE_APPS", ams_txt)
            self.assertIn('writeKernelStealthUidList("iso_storage"', ams_txt)
            # Idempotency check
            svc_res2 = apply_services(env, dry_run=False)
            present_svc2 = [r for r in svc_res2 if r.status != "MISSING"]
            self.assertTrue(all(r.status == "ALREADY" for r in present_svc2), present_svc2)

    def test_rootless_and_universal_invariants(self) -> None:
        init_rc = (REPO_ROOT / "native/init.sys_cfg.rc").read_text(encoding="utf-8")
        self.assertNotIn("u:r:ksu:s0", init_rc)
        self.assertIn("seclabel u:r:sys_cfg_sync:s0", init_rc)

        ctl = (REPO_ROOT / "native/sys_cfg_ctl").read_text(encoding="utf-8")
        self.assertIn('STORE="/data/misc/stealth_profiles"', ctl)
        self.assertIn("keystore2_export_uid", ctl)
        self.assertIn("GAID=", ctl)
        self.assertIn("APP_SET_ID=", ctl)
        self.assertIn("GSF_ID=", ctl)
        self.assertIn("ISOLATE_GOOGLE=", ctl)

        bp = (REPO_ROOT / "native/Android.bp").read_text(encoding="utf-8")
        self.assertIn('name: "privapp-permissions-stealth.xml"', bp)
        self.assertIn('compile_multilib: "both"', bp)

        mk = (REPO_ROOT / "device/rom_stealth.mk").read_text(encoding="utf-8")
        self.assertNotIn("init.sys_cfg.rc", mk)
        self.assertNotIn("BOARD_PLAT_PRIVATE_SEPOLICY_DIRS", mk)
        self.assertNotIn("SYSTEM_EXT_PRIVATE_SEPOLICY_DIRS", mk)
        self.assertIn("privapp-permissions-stealth.xml", mk)
        self.assertIn("sqlite3", mk)

        bmk = (REPO_ROOT / "device/BoardConfigStealth.mk").read_text(encoding="utf-8")
        self.assertIn("BOARD_PLAT_PRIVATE_SEPOLICY_DIRS", bmk)
        self.assertIn("SYSTEM_EXT_PRIVATE_SEPOLICY_DIRS", bmk)
        self.assertIn("BOARD_ROOT_EXTRA_FOLDERS", bmk)

        te = (REPO_ROOT / "sepolicy/private/sys_cfg_sync.te").read_text(encoding="utf-8")
        self.assertIn("mlstrustedsubject", te)
        self.assertNotIn("proc:file rw_file_perms", te)

        qs_java = (REPO_ROOT / "app/StealthProfiles/src/com/android/stealthprofiles/ProfileQuickSwitchActivity.java").read_text(encoding="utf-8")
        self.assertNotIn(" pixel6 ", qs_java)
        self.assertIn(" auto 1", qs_java)

        dt_java = (REPO_ROOT / "app/StealthProfiles/src/com/android/stealthprofiles/AppProfileDetailActivity.java").read_text(encoding="utf-8")
        self.assertNotIn('"pixel6"', dt_java)

        kpatch = (REPO_ROOT / "kernel/hooks/kernel_patcher.py").read_text(encoding="utf-8")
        self.assertNotIn("4.4.192", kpatch)
        self.assertNotIn("mi-server", kpatch)

        hook_java = (REPO_ROOT / "userspace/framework/StealthProfileHook.java").read_text(encoding="utf-8")
        self.assertNotIn("import android.content.pm.PackageParser;", hook_java)
        self.assertIn("maybeHandleBinderProxyTransact", hook_java)
        self.assertIn("maybeBuildIncomingBinderData", hook_java)
        self.assertIn("com.google.android.gms.ads.identifier.internal.IAdvertisingIdService", hook_java)
        self.assertIn("com.google.android.gms.appset.internal.IAppSetIdCallback", hook_java)
        # Ensure stock-mode profiles initialize Google/Widevine IDs before returning
        self.assertLess(hook_java.index("sGaid = "), hook_java.index("if (sStock) {"))
        self.assertLess(hook_java.index("sAppSetId = "), hook_java.index("if (sStock) {"))
        self.assertLess(hook_java.index("sWidevineId = "), hook_java.index("if (sStock) {"))

        lib_c = (REPO_ROOT / "native/libstealth_prop.c").read_text(encoding="utf-8")
        opens = len(re.findall(r"^\s*#\s*if(?:def|ndef)?\b", lib_c, re.M))
        closes = len(re.findall(r"^\s*#\s*endif\b", lib_c, re.M))
        self.assertEqual(opens, closes, f"Unbalanced #if/#endif in native/libstealth_prop.c: {opens} vs {closes}")

    def test_prop_area_trie_and_storage_isolation_invariants(self) -> None:
        kcore = (REPO_ROOT / "kernel/common/mm/rom_stealth_prop.c").read_text(encoding="utf-8")
        for tok in (
            "rs_patch_prop_area_trie",
            "RS_PROP_LONG_FLAG",
            "rom_stealth_is_iso_storage_current",
            "rom_stealth_check_open_path",
            "rs_has_dotdot_component",
            "StealthBackups",
            "KuySpoof",
            "iso_storage:",
        ):
            self.assertIn(tok, kcore)

        khdr = (REPO_ROOT / "kernel/common/include/linux/rom_stealth.h").read_text(encoding="utf-8")
        self.assertIn("rom_stealth_is_iso_storage_current", khdr)
        self.assertIn("rom_stealth_check_open_path", khdr)

        ctl = (REPO_ROOT / "native/sys_cfg_ctl").read_text(encoding="utf-8")
        for tok in (
            "apply_storage_isolation",
            "MANAGE_EXTERNAL_STORAGE",
            "READ_MEDIA_IMAGES",
            "rom_stealth_iso_storage_apps:iso_storage",
            "STORAGE_ISOLATION=",
        ):
            self.assertIn(tok, ctl)

        hook_java = (REPO_ROOT / "userspace/framework/StealthProfileHook.java").read_text(encoding="utf-8")
        for tok in ("sIsolateStorage", "STORAGE_ISOLATION", "StealthBackups", "KuySpoof", "hasDotDotComponent"):
            self.assertIn(tok, hook_java)

        lib_c = (REPO_ROOT / "native/libstealth_prop.c").read_text(encoding="utf-8")
        for tok in ("g_isolate_storage", "STORAGE_ISOLATION", "StealthBackups", "KuySpoof", "has_dotdot_rel"):
            self.assertIn(tok, lib_c)

        detail_java = (REPO_ROOT / "app/StealthProfiles/src/com/android/stealthprofiles/AppProfileDetailActivity.java").read_text(encoding="utf-8")
        self.assertIn("mSwStorage", detail_java)
        self.assertIn('"STORAGE_ISOLATION"', detail_java)

    def test_wave1_device_isolation_invariants(self) -> None:
        kcore = (REPO_ROOT / "kernel/common/mm/rom_stealth_prop.c").read_text(encoding="utf-8")
        for tok in (
            "RS_PRCTL_SET_STRICT_APPLIST",
            "rom_stealth_is_strict_applist_current",
            "rom_stealth_get_uptime_off_prctl",
            "rom_stealth_adjust_statfs",
            "div64_u64",
            "rs_is_hw_fingerprint_kpath",
            "stealth_lookup_net_mac",
            "strict_al:",
            "storage_gb",
        ):
            self.assertIn(tok, kcore)

        hook_java = (REPO_ROOT / "userspace/framework/StealthProfileHook.java").read_text(encoding="utf-8")
        for tok in (
            "sStrictApplist",
            "getUptimeOffsetMs",
            "getUptimeOffsetNanos",
            "getSpoofedBtAddress",
            "getSpoofedBtName",
            "shouldIsolateBluetooth",
            "getSpoofedLine1Number",
            "isOwnAccountType",
            "isProtectedGoogleSystemPkg",
            "isAospTestKeysSignature",
            "firstInstallTime",
            "INSTALL_TIME",
            "UPDATE_TIME",
        ):
            self.assertIn(tok, hook_java)
        self.assertLess(hook_java.index("sBtMac = "), hook_java.index("if (sStock) {"))
        self.assertLess(hook_java.index("sBtName = "), hook_java.index("if (sStock) {"))

        rs_java = (REPO_ROOT / "userspace/framework/RomStealth.java").read_text(encoding="utf-8")
        self.assertIn("KEY_STRICT_APPLIST_APPS", rs_java)
        self.assertIn("isStrictAppListUid", rs_java)

        lib_c = (REPO_ROOT / "native/libstealth_prop.c").read_text(encoding="utf-8")
        self.assertIn("hook_clock_gettime", lib_c)
        self.assertIn("CLOCK_BOOTTIME", lib_c)
        self.assertIn("UPTIME_OFF", lib_c)

        ctl = (REPO_ROOT / "native/sys_cfg_ctl").read_text(encoding="utf-8")
        for tok in (
            "rom_stealth_strict_applist_apps:strict_al",
            "STORAGE_GB=",
            "INSTALL_TIME=",
            "UPDATE_TIME=",
            "STRICT_APPLIST=",
            "rand_storage_gb",
            "gen_install_update_times",
            "is_protected_google_pkg",
        ):
            self.assertIn(tok, ctl)

        detail_java = (REPO_ROOT / "app/StealthProfiles/src/com/android/stealthprofiles/AppProfileDetailActivity.java").read_text(encoding="utf-8")
        self.assertIn("mSwStrictApps", detail_java)
        self.assertIn('"STRICT_APPLIST"', detail_java)

    def test_keystore2_sqlite_swap_and_collision_rebind(self) -> None:
        """Execute the exact Keystore 2.0 SQL from native/sys_cfg_ctl against a real SQLite DB."""
        ctl = (REPO_ROOT / "native/sys_cfg_ctl").read_text(encoding="utf-8")

        def extract_sql(fn_name: str) -> str:
            m = re.search(rf"{fn_name}\(\)\s*\{{[\s\S]*?<<SQL[^\n]*\n([\s\S]*?)\nSQL", ctl)
            self.assertIsNotNone(m, f"SQL heredoc not found in {fn_name}")
            return m.group(1)

        export_sql_tpl = extract_sql("keystore2_export_uid")
        delete_sql_tpl = extract_sql("keystore2_delete_uid")
        import_sql_tpl = extract_sql("keystore2_import_uid")

        with tempfile.TemporaryDirectory() as td:
            main_db = Path(td) / "persistent.sqlite"
            prof_a_db = Path(td) / "prof_a_keystore2.sqlite"
            con = sqlite3.connect(str(main_db))
            con.executescript("""
                CREATE TABLE keyentry (id INTEGER UNIQUE, key_type INTEGER, domain INTEGER, namespace INTEGER, alias BLOB, state INTEGER, km_uuid BLOB);
                CREATE TABLE blobentry (id INTEGER PRIMARY KEY, subcomponent_type INTEGER, keyentryid INTEGER, blob BLOB);
                CREATE TABLE blobmetadata (id INTEGER PRIMARY KEY, blobentryid INTEGER, tag INTEGER, data ANY, UNIQUE (blobentryid, tag));
                CREATE TABLE keyparameter (keyentryid INTEGER, tag INTEGER, data ANY, security_level INTEGER);
                CREATE TABLE keymetadata (keyentryid INTEGER, tag INTEGER, data ANY, UNIQUE (keyentryid, tag));
                CREATE TABLE grant (id INTEGER UNIQUE, grantee INTEGER, keyentryid INTEGER, access_vector INTEGER);
            """)
            # Seed: App UID 10117 (Profile A), unrelated App UID 10199, and SELINUX domain=2 key
            con.execute("INSERT INTO keyentry VALUES (101, 0, 0, 10117, ?, 2, ?)", (b"firebase_key", b"\xaa\xbb"))
            con.execute("INSERT INTO blobentry VALUES (501, 1, 101, ?)", (b"\x00\x01\xfe\xffsecret_blob_A",))
            con.execute("INSERT INTO blobmetadata VALUES (1, 501, 10, 42)")
            con.execute("INSERT INTO keyparameter VALUES (101, 268435458, 3, 1)")
            con.execute("INSERT INTO keymetadata VALUES (101, 1, 1700000000)")

            con.execute("INSERT INTO keyentry VALUES (202, 0, 0, 10199, ?, 2, ?)", (b"other_app_key", b"\xcc"))
            con.execute("INSERT INTO blobentry VALUES (601, 1, 202, ?)", (b"other_blob",))
            con.execute("INSERT INTO keyentry VALUES (303, 0, 2, 10117, ?, 2, ?)", (b"selinux_sys_key", b"\xdd"))
            con.commit()

            # 1. Export & delete UID 10117 (switching Profile A -> Profile B)
            con.executescript(export_sql_tpl.replace("$OUT_DB", str(prof_a_db).replace("\\", "/")).replace("$UID_NUM", "10117"))
            con.executescript(delete_sql_tpl.replace("$UID_NUM", "10117"))

            # Profile B sees 0 APP keys for UID 10117, while UID 10199 and SELINUX domain=2 remain intact
            self.assertEqual(con.execute("SELECT COUNT(*) FROM keyentry WHERE domain=0 AND namespace=10117").fetchone()[0], 0)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM keyentry WHERE domain=0 AND namespace=10199").fetchone()[0], 1)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM keyentry WHERE domain=2 AND namespace=10117").fetchone()[0], 1)

            # 2. Switch back Profile B -> Profile A: restores exact binary BLOB & metadata
            con.executescript(import_sql_tpl.replace("$SRC_DB", str(prof_a_db).replace("\\", "/")).replace("$UID_NUM", "10117"))
            restored_blob = con.execute(
                "SELECT b.blob FROM blobentry b INNER JOIN keyentry k ON b.keyentryid = k.id WHERE k.domain=0 AND k.namespace=10117"
            ).fetchone()[0]
            self.assertEqual(restored_blob, b"\x00\x01\xfe\xffsecret_blob_A")
            self.assertEqual(con.execute("SELECT COUNT(*) FROM blobmetadata WHERE blobentryid=501").fetchone()[0], 1)

            # 3. Restore onto DIFFERENT UID (10250) WITH deliberate keyentry.id/blobentry.id collision (101/501 still occupied!)
            con.executescript(import_sql_tpl.replace("$SRC_DB", str(prof_a_db).replace("\\", "/")).replace("$UID_NUM", "10250"))
            row = con.execute(
                "SELECT k.id, b.id, b.blob FROM keyentry k INNER JOIN blobentry b ON b.keyentryid = k.id WHERE k.domain=0 AND k.namespace=10250"
            ).fetchone()
            self.assertIsNotNone(row)
            new_kid, new_bid, new_blob = row
            self.assertNotEqual(new_kid, 101)
            self.assertNotEqual(new_bid, 501)
            self.assertEqual(new_blob, b"\x00\x01\xfe\xffsecret_blob_A")
            self.assertEqual(con.execute("SELECT data FROM blobmetadata WHERE blobentryid=?", (new_bid,)).fetchone()[0], 42)
            self.assertEqual(con.execute("SELECT data FROM keyparameter WHERE keyentryid=?", (new_kid,)).fetchone()[0], 3)
            self.assertEqual(con.execute("SELECT data FROM keymetadata WHERE keyentryid=?", (new_kid,)).fetchone()[0], 1700000000)
            con.close()

    def test_safeparcel_appset_wire_format_roundtrip(self) -> None:
        """Verify SafeParcelWriter encoding matches microG SafeParcelReader for Status + AppSetInfoParcel."""
        SAFE_PARCEL_OBJECT_MAGIC = 0x4F45
        buf = bytearray()

        def write_int(v: int) -> None:
            buf.extend(struct.pack("<I", v & 0xFFFFFFFF))

        def write_parcel_string(s: str) -> None:
            u16 = s.encode("utf-16-le")
            write_int(len(s))
            buf.extend(u16 + b"\x00\x00")
            while len(buf) % 4 != 0:
                buf.append(0)

        def sp_begin_obj() -> int:
            write_int(0xFFFF0000 | SAFE_PARCEL_OBJECT_MAGIC)
            write_int(0xFFFF)
            return len(buf)

        def sp_end_obj(start: int) -> None:
            end = len(buf)
            buf[start - 4:start] = struct.pack("<I", end - start)

        def sp_write_int(field_id: int, val: int) -> None:
            write_int((4 << 16) | (field_id & 0xFFFF))
            write_int(val)

        def sp_write_string(field_id: int, val: str) -> None:
            write_int(0xFFFF0000 | (field_id & 0xFFFF))
            write_int(0xFFFF)
            start = len(buf)
            write_parcel_string(val)
            sp_end_obj(start)

        test_uuid = "11223344-5566-4777-8888-99aabbccddee"
        st = sp_begin_obj()
        sp_write_string(1, test_uuid)
        sp_write_int(2, 1)
        sp_end_obj(st)

        # Decode using exact SafeParcelReader rules
        pos = 0
        hdr, = struct.unpack_from("<I", buf, pos); pos += 4
        self.assertEqual(hdr & 0xFFFF, SAFE_PARCEL_OBJECT_MAGIC)
        obj_size, = struct.unpack_from("<I", buf, pos); pos += 4
        obj_end = pos + obj_size
        self.assertEqual(obj_end, len(buf))
        parsed = {}
        while pos < obj_end:
            fh, = struct.unpack_from("<I", buf, pos); pos += 4
            fid = fh & 0xFFFF
            if (fh & 0xFFFF0000) == 0xFFFF0000:
                fsz, = struct.unpack_from("<I", buf, pos); pos += 4
            else:
                fsz = (fh >> 16) & 0xFFFF
            fstart = pos
            if fid == 1:
                slen, = struct.unpack_from("<I", buf, pos); pos += 4
                parsed["id"] = buf[pos:pos + slen * 2].decode("utf-16-le")
            elif fid == 2:
                self.assertEqual(fsz, 4)
                parsed["scope"], = struct.unpack_from("<I", buf, pos)
            pos = fstart + fsz
        self.assertEqual(parsed, {"id": test_uuid, "scope": 1})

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

    def test_legacy_gms_key_attestation_block_auto_cleaner(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _create_synthetic_a10_k44_tree(root)
            ks_java = root / "frameworks/base/keystore/java/android/security/KeyStore.java"
            ks_aaid = root / "system/security/keystore/keystore_attestation_id.cpp"
            ks_svc = root / "system/security/keystore/key_store_service.cpp"

            _write(
                ks_java,
                "public class KeyStore {\n"
                "    public int attestKey(String alias, KeymasterArguments params, KeymasterCertificateChain outChain) {\n"
                "        // Prevent Google Play Services from using key attestation for SafetyNet\n"
                "        if (mContext.getPackageName().equals(\"com.google.android.gms\")) {\n"
                "            return KeymasterDefs.KM_ERROR_UNIMPLEMENTED;\n"
                "        }\n"
                "        return mBinder.attestKey(null, alias, params);\n"
                "    }\n"
                "}\n",
            )
            _write(
                ks_aaid,
                "StatusOr<std::vector<uint8_t>> gather_attestation_application_id(uid_t uid) {\n"
                "    std::string package_name(\"test\");\n"
                "    // Prevent Google Play Services from using key attestation for SafetyNet\n"
                "    if (package_name == \"com.google.android.gms\") {\n"
                "        return KM_ERROR_UNIMPLEMENTED;\n"
                "    }\n"
                "    return {};\n"
                "}\n",
            )
            _write(
                ks_svc,
                "void updateParamsForAttestation() {\n"
                "    if (!asn1_attestation_id_result.isOk()) {\n"
                "        if (asn1_attestation_id_result.status() == KM_ERROR_UNIMPLEMENTED) {\n"
                "            return KeyStoreServiceReturnCode(KM_ERROR_UNIMPLEMENTED);\n"
                "        } else {\n"
                "            ALOGE(\"failed to gather attestation_id\");\n"
                "            // Couldn't get attestation ID; just use an empty one rather than failing.\n"
                "            asn1_attestation_id_result = std::vector<uint8_t>();\n"
                "        }\n"
                "    }\n"
                "}\n",
            )

            env = detect_aosp_env(str(root))

            # Before apply: audit must flag all 3 legacy GMS attestation blocks as FAIL
            pre_audit = {r.component: r.status for r in audit_framework(env)}
            self.assertEqual(pre_audit["framework.KeyStore.no_gms_attest_block"], "FAIL")
            self.assertEqual(pre_audit["keystore.aaid.no_gms_attest_block"], "FAIL")
            self.assertEqual(pre_audit["keystore.service.no_gms_attest_block"], "FAIL")

            # Dry-run must report DRY_RUN without mutating files
            dry_map = {r.component: r.status for r in apply_framework(env, dry_run=True)}
            self.assertEqual(dry_map["framework.KeyStore.gms_attest_unblock"], "DRY_RUN")
            self.assertEqual(dry_map["keystore.aaid.gms_attest_unblock"], "DRY_RUN")
            self.assertEqual(dry_map["keystore.service.gms_attest_unblock"], "DRY_RUN")
            self.assertIn("KM_ERROR_UNIMPLEMENTED", ks_java.read_text(encoding="utf-8"))

            # Apply removes all 3 blocks cleanly
            app_map = {r.component: r.status for r in apply_framework(env, dry_run=False)}
            self.assertEqual(app_map["framework.KeyStore.gms_attest_unblock"], "APPLIED")
            self.assertEqual(app_map["keystore.aaid.gms_attest_unblock"], "APPLIED")
            self.assertEqual(app_map["keystore.service.gms_attest_unblock"], "APPLIED")
            self.assertNotIn("com.google.android.gms", ks_java.read_text(encoding="utf-8"))
            self.assertIn("mBinder.attestKey", ks_java.read_text(encoding="utf-8"))
            self.assertNotIn("com.google.android.gms", ks_aaid.read_text(encoding="utf-8"))
            self.assertNotIn("KM_ERROR_UNIMPLEMENTED", ks_svc.read_text(encoding="utf-8"))
            self.assertIn('ALOGE("failed to gather attestation_id");', ks_svc.read_text(encoding="utf-8"))

            # Idempotent second apply -> ALREADY, audit -> OK
            app_map2 = {r.component: r.status for r in apply_framework(env, dry_run=False)}
            self.assertEqual(app_map2["framework.KeyStore.gms_attest_unblock"], "ALREADY")
            self.assertEqual(app_map2["keystore.aaid.gms_attest_unblock"], "ALREADY")
            self.assertEqual(app_map2["keystore.service.gms_attest_unblock"], "ALREADY")
            post_audit = {r.component: r.status for r in audit_framework(env)}
            self.assertEqual(post_audit["framework.KeyStore.no_gms_attest_block"], "OK")
            self.assertEqual(post_audit["keystore.aaid.no_gms_attest_block"], "OK")
            self.assertEqual(post_audit["keystore.service.no_gms_attest_block"], "OK")

    def test_wave2_java_privacy_and_oem_hardening(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _create_synthetic_a10_k44_tree(root)
            kdir = root / "kernel/xiaomi/sdm660"
            fwb = root / "frameworks/base"

            # Add Wave 2 kernel file: fs/proc_namespace.c (fs/open.c already includes sys_faccessat)
            open_c = kdir / "fs/open.c"
            _write(
                kdir / "fs/proc_namespace.c",
                '#include "internal.h"\n'
                "static int show_vfsmnt(struct seq_file *m, struct vfsmount *mnt) {\n"
                "\tstruct path mnt_path = { .dentry = mnt->mnt_root, .mnt = mnt };\n"
                "\tstruct super_block *sb = mnt_path.dentry->d_sb;\n\n"
                "\tif (sb->s_op->show_devname) { return 0; }\n\treturn 0;\n}\n"
                "static int show_mountinfo(struct seq_file *m, struct vfsmount *mnt) {\n"
                "\tstruct path mnt_path = { .dentry = mnt->mnt_root, .mnt = mnt };\n"
                "\tint err = 0;\n\treturn err;\n}\n",
            )

            # Add Wave 2 framework fixtures
            sp = fwb / "core/java/android/os/SystemProperties.java"
            sp.write_text(
                sp.read_text(encoding="utf-8")
                + "    public static int getInt(@NonNull String key, int def) {\n"
                + "        if (TRACK_KEY_ACCESS) onKeyAccess(key);\n"
                + "        return native_get_int(key, def);\n    }\n"
                + "    public static long getLong(@NonNull String key, long def) {\n"
                + "        if (TRACK_KEY_ACCESS) onKeyAccess(key);\n"
                + "        return native_get_long(key, def);\n    }\n"
                + "    public static boolean getBoolean(@NonNull String key, boolean def) {\n"
                + "        if (TRACK_KEY_ACCESS) onKeyAccess(key);\n"
                + "        return native_get_boolean(key, def);\n    }\n",
                encoding="utf-8",
            )
            apm = fwb / "core/java/android/app/ApplicationPackageManager.java"
            apm.write_text(
                apm.read_text(encoding="utf-8")
                + "    public InstallSourceInfo getInstallSourceInfo(String packageName) {\n"
                + "        InstallSourceInfo info;\n"
                + "        try {\n"
                + "            info = mPM.getInstallSourceInfo(packageName);\n"
                + "        } catch (RemoteException e) { throw e.rethrowFromSystemServer(); }\n"
                + "        return info;\n    }\n",
                encoding="utf-8",
            )
            wm = fwb / "wifi/java/android/net/wifi/WifiManager.java"
            _write(
                wm,
                "public class WifiManager {\n"
                "    public List<ScanResult> getScanResults() {\n"
                "        android.util.SeempLog.record(55);\n"
                "        return null;\n"
                "    }\n"
                "    public List<WifiConfiguration> getConfiguredNetworks() {\n"
                "        try {\n            return null;\n        } catch (Exception e) { return null; }\n    }\n"
                "}\n",
            )
            _write(
                fwb / "core/java/android/hardware/display/DisplayManager.java",
                "public final class DisplayManager {\n"
                "    public Display getDisplay(int displayId) {\n"
                "        synchronized (mLock) {\n"
                "            return getOrCreateDisplayLocked(displayId, false /*assumeValid*/);\n"
                "        }\n    }\n"
                "    public Display[] getDisplays(String category) {\n"
                "        synchronized (mLock) {\n"
                "            try {\n"
                "                return mTempDisplays.toArray(new Display[mTempDisplays.size()]);\n"
                "            } finally {}\n        }\n    }\n}\n",
            )
            _write(
                fwb / "core/java/android/hardware/display/DisplayManagerGlobal.java",
                "public final class DisplayManagerGlobal {\n"
                "    private void handleDisplayEvent(int displayId, int event) {\n"
                "        synchronized (mLock) {\n        }\n    }\n}\n",
            )
            _write(
                fwb / "core/java/android/content/ClipboardManager.java",
                "public class ClipboardManager {\n"
                "    public void setPrimaryClip(@NonNull ClipData clip) {\n        try {\n        } catch (Exception e) {}\n    }\n"
                "    public void clearPrimaryClip() {\n        try {\n        } catch (Exception e) {}\n    }\n"
                "    public @Nullable ClipData getPrimaryClip() {\n        try {\n            return null;\n        } catch (Exception e) { return null; }\n    }\n"
                "    public @Nullable ClipDescription getPrimaryClipDescription() {\n        try {\n            return null;\n        } catch (Exception e) { return null; }\n    }\n"
                "    public boolean hasPrimaryClip() {\n        try {\n            return false;\n        } catch (Exception e) { return false; }\n    }\n}\n",
            )
            _write(
                fwb / "core/java/android/app/ActivityManager.java",
                "public class ActivityManager {\n"
                "    public List<RunningTaskInfo> getRunningTasks(int maxNum) {\n"
                "        try {\n            return getTaskService().getTasks(maxNum);\n        } catch (Exception e) { return null; }\n    }\n"
                "    public List<RunningAppProcessInfo> getRunningAppProcesses() {\n"
                "        try {\n            return getService().getRunningAppProcesses();\n        } catch (Exception e) { return null; }\n    }\n}\n",
            )
            _write(
                fwb / "core/java/android/view/inputmethod/InputMethodManager.java",
                "public final class InputMethodManager {\n"
                "    public List<InputMethodInfo> getInputMethodList() {\n"
                "        try {\n            return mService.getInputMethodList(UserHandle.myUserId());\n        } catch (Exception e) { return null; }\n    }\n"
                "    public List<InputMethodInfo> getEnabledInputMethodList() {\n"
                "        try {\n            return mService.getEnabledInputMethodList(UserHandle.myUserId());\n        } catch (Exception e) { return null; }\n    }\n}\n",
            )
            _write(
                fwb / "core/java/android/hardware/usb/UsbManager.java",
                "public class UsbManager {\n"
                "    public HashMap<String,UsbDevice> getDeviceList() {\n"
                "        HashMap<String,UsbDevice> result = new HashMap<String,UsbDevice>();\n"
                "        return result;\n    }\n"
                "    public UsbAccessory[] getAccessoryList() {\n"
                "        if (mService == null) { return null; }\n"
                "        return null;\n    }\n}\n",
            )
            _write(
                fwb / "media/java/android/media/AudioManager.java",
                "public class AudioManager {\n"
                "    public AudioDeviceInfo[] getDevices(int flags) {\n"
                "        return getDevicesStatic(flags);\n    }\n}\n",
            )

            env = detect_aosp_env(str(root))
            k_res = {r.component: r.status for r in apply_kernel(env, dry_run=False)}
            self.assertEqual(k_res["kernel.fs_open.faccessat_oem"], "APPLIED")
            self.assertEqual(k_res["kernel.proc_namespace.show_vfsmnt"], "APPLIED")
            self.assertEqual(k_res["kernel.proc_namespace.show_mountinfo"], "APPLIED")
            self.assertIn("rom_stealth_open_oem_marker_file", open_c.read_text(encoding="utf-8"))

            f_res = {r.component: r.status for r in apply_framework(env, dry_run=False)}
            for comp in [
                "framework.APM.getInstallSourceInfo",
                "framework.SystemProperties.getInt",
                "framework.SystemProperties.getLong",
                "framework.SystemProperties.getBoolean",
                "framework.WifiManager.getConfiguredNetworks",
                "framework.DisplayManager.hide_virtual",
                "framework.DisplayManager.hide_virtual_single",
                "framework.DisplayManagerGlobal.suppress_virtual_events",
                "framework.ClipboardManager.setPrimaryClip",
                "framework.ClipboardManager.clearPrimaryClip",
                "framework.ClipboardManager.getPrimaryClip",
                "framework.ClipboardManager.getPrimaryClipDescription",
                "framework.ClipboardManager.hasPrimaryClip",
                "framework.ActivityManager.getRunningTasks",
                "framework.ActivityManager.getRunningAppProcesses",
                "framework.InputMethodManager.getInputMethodList",
                "framework.InputMethodManager.getEnabledInputMethodList",
                "framework.UsbManager.getDeviceList",
                "framework.UsbManager.getAccessoryList",
                "framework.AudioManager.getDevices",
            ]:
                self.assertEqual(f_res[comp], "APPLIED", f"{comp} got {f_res.get(comp)}")

            # Idempotent second pass -> ALREADY and audit -> all OK
            f_res2 = {r.component: r.status for r in apply_framework(env, dry_run=False)}
            self.assertEqual(f_res2["framework.ClipboardManager.getPrimaryClip"], "ALREADY")
            self.assertEqual(f_res2["framework.DisplayManagerGlobal.suppress_virtual_events"], "ALREADY")
            self.assertEqual(f_res2["framework.AudioManager.getDevices"], "ALREADY")

            k_aud = {r.component: r.status for r in audit_kernel(env)}
            self.assertEqual(k_aud["kernel.core.oem_markers"], "OK")
            self.assertEqual(k_aud["kernel.proc_namespace"], "OK")

            f_aud = {r.component: r.status for r in audit_framework(env)}
            for comp in [
                "framework.DisplayManager.hide_virtual",
                "framework.DisplayManager.hide_virtual_single",
                "framework.DisplayManagerGlobal.suppress_virtual_events",
                "framework.ClipboardManager.getPrimaryClip",
                "framework.ActivityManager.getRunningTasks",
                "framework.ActivityManager.getRunningAppProcesses",
                "framework.InputMethodManager.getInputMethodList",
                "framework.UsbManager.getDeviceList",
                "framework.AudioManager.getDevices",
            ]:
                self.assertEqual(f_aud[comp], "OK", f"audit {comp} got {f_aud.get(comp)}")

    def test_v39_battery_sticky_and_kernel_boottime_consistency(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            kdir = _create_synthetic_a13_k510_tree(root)
            _write(
                kdir / "kernel/time/posix-timers.c",
                "#include <linux/syscalls.h>\n"
                "SYSCALL_DEFINE2(clock_gettime, const clockid_t, which_clock, struct __kernel_timespec __user *, tp)\n{\n"
                "\terror = kc->clock_get_timespec(which_clock, &kernel_tp);\n\n"
                "\tif (!error && put_timespec64(&kernel_tp, tp))\n"
                "\t\terror = -EFAULT;\n\treturn error;\n}\n"
                "SYSCALL_DEFINE2(clock_gettime32, const clockid_t, which_clock, struct old_timespec32 __user *, tp)\n{\n"
                "\terror = kc->clock_get_timespec(which_clock, &kernel_tp);\n\n"
                "\tif (!error && put_old_timespec32(&kernel_tp, tp))\n"
                "\t\terror = -EFAULT;\n\treturn error;\n}\n",
            )
            fwb = root / "frameworks/base"
            _write(
                fwb / "services/core/java/com/android/server/am/ActivityManagerService.java",
                "public class ActivityManagerService {\n"
                "    void registerReceiver() {\n"
                "        // The first sticky in the list is returned directly back to the client.\n"
                "        Intent sticky = allSticky != null ? allSticky.get(0).intent : null;\n"
                "    }\n}\n",
            )
            _write(
                fwb / "core/jni/android_os_SystemClock.cpp",
                "#include <string.h>\n"
                "/*\n * JNI registration.\n */\n"
                "static const JNINativeMethod gMethods[] = {\n"
                '    { "elapsedRealtime", "()J", (void*) elapsedRealtime },\n'
                '    { "elapsedRealtimeNanos", "()J", (void*) elapsedRealtimeNano },\n};\n',
            )
            env = detect_aosp_env(str(root))
            k_res = {r.component: r.status for r in apply_kernel(env, dry_run=False)}
            self.assertEqual(k_res["kernel.posix_timers.boottime"], "APPLIED")
            self.assertEqual(k_res["kernel.posix_timers.flag"], "APPLIED")
            self.assertEqual(k_res["kernel.posix_timers.boottime32"], "APPLIED")
            self.assertEqual(k_res["kernel.prctl"], "APPLIED")
            pt_txt = (kdir / "kernel/time/posix-timers.c").read_text(encoding="utf-8")
            self.assertIn("int rom_stealth_boottime_hook_present = 1;", pt_txt)
            self.assertEqual(pt_txt.count("rom_stealth_get_boottime_off_for_clock("), 2)

            s_res = {r.component: r.status for r in apply_services(env, dry_run=False)}
            self.assertEqual(s_res["services.AMS.usb_sanitize"], "APPLIED")
            ams_txt = (fwb / "services/core/java/com/android/server/am/ActivityManagerService.java").read_text(encoding="utf-8")
            self.assertIn("android.intent.action.BATTERY_CHANGED", ams_txt)
            self.assertIn('clean.putExtra("plugged", 1);', ams_txt)

            f_res = {r.component: r.status for r in apply_framework(env, dry_run=False)}
            self.assertEqual(f_res["framework.SystemClock.jni.helpers"], "APPLIED")
            sc_txt = (fwb / "core/jni/android_os_SystemClock.cpp").read_text(encoding="utf-8")
            self.assertIn("g_rs_clock_flags", sc_txt)
            self.assertIn("(kflags & 1U) ? 0LL : off", sc_txt)

            # Second pass idempotency
            k_res2 = {r.component: r.status for r in apply_kernel(env, dry_run=False)}
            self.assertEqual(k_res2["kernel.posix_timers.boottime"], "ALREADY")
            self.assertEqual(k_res2["kernel.posix_timers.boottime32"], "ALREADY")
            s_res2 = {r.component: r.status for r in apply_services(env, dry_run=False)}
            self.assertEqual(s_res2["services.AMS.usb_sanitize"], "ALREADY")
            f_res2 = {r.component: r.status for r in apply_framework(env, dry_run=False)}
            self.assertEqual(f_res2["framework.SystemClock.jni.helpers"], "ALREADY")

            # Audit passes
            k_aud = {r.component: r.status for r in audit_kernel(env)}
            self.assertEqual(k_aud["kernel.posix_timers"], "OK")
            self.assertEqual(k_aud["kernel.core.boottime_clock"], "OK")
            s_aud = {r.component: r.status for r in audit_services(env)}
            self.assertEqual(s_aud["services.AMS.usb_sanitize"], "OK")

    def test_v39_3_zero_inline_hook_prop_sync(self) -> None:
        hook_src = (REPO_ROOT / "userspace/framework/StealthProfileHook.java").read_text(encoding="utf-8")
        self.assertNotIn('System.loadLibrary("android_prop_compat")', hook_src)
        self.assertIn("SystemProperties.readStealthKernelConf()", hook_src)
        self.assertIn("SystemProperties.setProcessNativeProps(", hook_src)
        self.assertNotIn('"ro.board.platform".equals(k)', hook_src)
        self.assertIn('putProp("ro.boot.cpuid", cpuidHex)', hook_src)
        self.assertIn('putProp("ro.ril.miui.imei0", sImei0)', hook_src)
        self.assertIn('putProp("ro.odm.build.version.incremental", inc)', hook_src)
        self.assertIn('putProp("ro.boot.bootreason", "cold")', hook_src)
        ctl_src = (REPO_ROOT / "native/sys_cfg_ctl").read_text(encoding="utf-8")
        self.assertIn("build_luhn_imei_ctl()", ctl_src)
        self.assertIn("ro.boot.cpuid=0x%s", ctl_src)
        self.assertIn("ro.ril.miui.imei0=%s", ctl_src)
        self.assertIn("ro.boot.bootreason=cold", ctl_src)
        self.assertIn('if [ "${DN_VAL:-1}" = "1" ]; then', ctl_src)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _create_synthetic_a10_k44_tree(root)
            fwb = root / "frameworks/base"
            _write(
                fwb / "core/java/android/os/SystemProperties.java",
                "public class SystemProperties {\n"
                "    private static native String native_get(String key);\n"
                "    private static native String native_get(String key, String def);\n"
                "    private static native void native_report_sysprop_change();\n"
                "    public static String get(@NonNull String key) {\n"
                "        if (TRACK_KEY_ACCESS) onKeyAccess(key);\n"
                "        return native_get(key);\n"
                "    }\n"
                "    public static String get(@NonNull String key, @Nullable String def) {\n"
                "        if (TRACK_KEY_ACCESS) onKeyAccess(key);\n"
                "        return native_get(key, def);\n"
                "    }\n"
                "}\n",
            )
            _write(
                fwb / "core/jni/android_os_SystemProperties.cpp",
                "#include <nativehelper/ScopedUtfChars.h>\n"
                "namespace android {\nnamespace {\n"
                "void SystemProperties_report_sysprop_change(JNIEnv /**env*/, jobject /*clazz*/)\n{\n"
                "    report_sysprop_change();\n}\n"
                "}  // namespace\n"
                "int register_android_os_SystemProperties(JNIEnv *env) {\n"
                "    const JNINativeMethod method_table[] = {\n"
                '        { "native_report_sysprop_change", "()V",\n'
                "          (void*) SystemProperties_report_sysprop_change },\n"
                "    };\n    return 0;\n}\n}\n",
            )
            env = detect_aosp_env(str(root))
            f_res = {r.component: r.status for r in apply_framework(env, dry_run=False)}
            self.assertEqual(f_res["framework.SystemProperties.stealth_kernel_conf"], "APPLIED")
            self.assertEqual(f_res["framework.SystemProperties.jni.headers"], "APPLIED")
            self.assertEqual(f_res["framework.SystemProperties.jni.stealth_kernel_conf"], "APPLIED")
            self.assertEqual(f_res["framework.SystemProperties.jni.register_stealth_conf"], "APPLIED")

            f_res2 = {r.component: r.status for r in apply_framework(env, dry_run=False)}
            self.assertEqual(f_res2["framework.SystemProperties.stealth_kernel_conf"], "ALREADY")
            self.assertEqual(f_res2["framework.SystemProperties.jni.stealth_kernel_conf"], "ALREADY")

            f_aud = {r.component: r.status for r in audit_framework(env)}
            self.assertEqual(f_aud["framework.SystemProperties.jni.stealth_kernel_conf"], "OK")

    def test_v39_3_zero_real_location_leak_helpers(self) -> None:
        hook_src = (REPO_ROOT / "userspace/framework/StealthProfileHook.java").read_text(encoding="utf-8")
        self.assertIn("public static boolean shouldExposeMockFlagToCaller()", hook_src)
        self.assertIn('"com.google.android.gms.unstable".equals(proc)', hook_src)
        self.assertIn("public static boolean shouldStripMockFlagsInApp()", hook_src)
        self.assertIn("public static boolean isStealthMockLocationActive()", hook_src)
        self.assertIn('"rom_stealth_loc_active"', hook_src)
        self.assertIn("public static boolean shouldIsolateLocationScans(String opPkg)", hook_src)
        self.assertIn('"com.qualcomm.location".equals(pkg)', hook_src)
        self.assertIn("if (!isUserAppProcess())", hook_src)
        self.assertIn('"com.android.systemui".equals(pkg)', hook_src)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _create_synthetic_a10_k44_tree(root)
            fwb = root / "frameworks/base"
            _write(
                fwb / "telephony/java/android/telephony/TelephonyManager.java",
                "public class TelephonyManager {\n"
                "    public String getImei(int slotIndex) {\n        ITelephony telephony = getITelephony();\n        return null;\n    }\n"
                "    public String getMeid(int slotIndex) {\n        try {\n            return telephony.getMeidForSlot(slotIndex, getOpPackageName());\n        } catch (Exception e) { return null; }\n    }\n"
                "    public List<CellInfo> getAllCellInfo() {\n        try {\n            return null;\n        } catch (Exception e) { return null; }\n    }\n"
                "    public CellLocation getCellLocation() {\n        android.util.SeempLog.record(49);\n        return null;\n    }\n"
                "    public List<NeighboringCellInfo> getNeighboringCellInfo() {\n        android.util.SeempLog.record(50);\n        return null;\n    }\n"
                "    public void requestCellInfoUpdate(\n            @NonNull @CallbackExecutor Executor executor, @NonNull CellInfoCallback callback) {\n        try {\n        } catch (Exception e) {}\n    }\n"
                "    public void requestCellInfoUpdate(@NonNull WorkSource workSource,\n            @NonNull @CallbackExecutor Executor executor, @NonNull CellInfoCallback callback) {\n        try {\n        } catch (Exception e) {}\n    }\n}\n",
            )
            _write(
                fwb / "wifi/java/android/net/wifi/WifiScanner.java",
                "public class WifiScanner {\n"
                "    public List<ScanResult> getSingleScanResults() {\n        validateChannel();\n        return null;\n    }\n"
                "    void handleMessage() {\n"
                "                case CMD_SCAN_RESULT :\n"
                "                    ((ScanListener) listener).onResults(\n"
                "                            ((ParcelableScanData) msg.obj).getResults());\n"
                "                    return;\n"
                "                case CMD_FULL_SCAN_RESULT :\n"
                "                    ScanResult result = (ScanResult) msg.obj;\n"
                "                    ((ScanListener) listener).onFullResult(result);\n"
                "                    return;\n"
                "                case CMD_SINGLE_SCAN_COMPLETED:\n"
                '                    if (DBG) Log.d(TAG, "removing listener for single scan");\n'
                "                    removeListener(msg.arg2);\n"
                "                    break;\n"
                "                case CMD_PNO_NETWORK_FOUND:\n"
                "                    ((PnoScanListener) listener).onPnoNetworkFound(\n"
                "                            ((ParcelableScanResults) msg.obj).getResults());\n"
                "                    return;\n    }\n}\n",
            )
            _write(
                fwb / "services/core/java/com/android/server/location/GnssLocationProvider.java",
                "public class GnssLocationProvider {\n"
                "    private void handleReportLocation(boolean hasLatLong, Location location) {\n        if (location.hasSpeed()) {}\n    }\n"
                "    private void handleReportSvStatus(SvStatusInfo info) {\n        mGnssStatusListenerHelper.onSvStatusChanged();\n    }\n"
                "    @NativeEntryPoint\n    private void reportNmea(long timestamp) {\n        if (!mItarSpeedLimitExceeded) {}\n    }\n"
                "    @NativeEntryPoint\n    private void reportMeasurementData(GnssMeasurementsEvent event) {\n        if (!mItarSpeedLimitExceeded) {}\n    }\n"
                "    @NativeEntryPoint\n    private void reportNavigationMessage(GnssNavigationMessage event) {\n        if (!mItarSpeedLimitExceeded) {}\n    }\n"
                "    @NativeEntryPoint\n    private void reportLocationBatch(Location[] locationArray) {\n        List<Location> locations = new ArrayList<>(Arrays.asList(locationArray));\n    }\n}\n",
            )
            _write(
                fwb / "services/core/java/com/android/server/TelephonyRegistry.java",
                "public class TelephonyRegistry {\n"
                "    private static class Record {\n"
                "        String callingPackage;\n"
                "        public String toString() {\n"
                '            return ""\n'
                '                    + " events=" + Integer.toHexString(events) + "}";\n'
                "        }\n    }\n\n"
                "    private final Context mContext;\n"
                "    void notifyCellInfo() {\n"
                "                            r.callback.onCellInfoChanged(cellInfo);\n"
                "    }\n"
                "    void notifyCellLocation() {\n"
                "                            r.callback.onCellLocationChanged(new Bundle(cellLocation));\n"
                "    }\n}\n",
            )
            env = detect_aosp_env(str(root))
            f_res = {r.component: r.status for r in apply_framework(env, dry_run=False)}
            for comp in (
                "framework.TelephonyManager.getAllCellInfo",
                "framework.TelephonyManager.getCellLocation",
                "framework.TelephonyManager.getNeighboringCellInfo",
                "framework.TelephonyManager.requestCellInfoUpdate",
                "framework.TelephonyManager.requestCellInfoUpdateWorkSource",
                "framework.WifiManager.getScanResults",
                "framework.WifiScanner.getSingleScanResults",
                "framework.WifiScanner.ServiceHandler",
                "framework.Location.isMock",
                "framework.Location.setMock",
                "framework.Location.parcel",
            ):
                self.assertEqual(f_res[comp], "APPLIED", f"{comp} -> {f_res.get(comp)}")

            s_res = {r.component: r.status for r in apply_services(env, dry_run=False)}
            for comp in (
                "services.GnssLocationProvider.reportLocation",
                "services.GnssLocationProvider.reportSvStatus",
                "services.GnssLocationProvider.reportNmea",
                "services.GnssLocationProvider.reportMeasurementData",
                "services.GnssLocationProvider.reportNavigationMessage",
                "services.GnssLocationProvider.reportLocationBatch",
                "services.TelephonyRegistry.stealth_cell_helper",
                "services.TelephonyRegistry.notifyCellInfo",
                "services.TelephonyRegistry.notifyCellLocation",
            ):
                self.assertEqual(s_res[comp], "APPLIED", f"{comp} -> {s_res.get(comp)}")

            # Idempotency pass
            f_res2 = {r.component: r.status for r in apply_framework(env, dry_run=False)}
            self.assertEqual(f_res2["framework.WifiScanner.ServiceHandler"], "ALREADY")
            self.assertEqual(f_res2["framework.TelephonyManager.getCellLocation"], "ALREADY")
            self.assertEqual(f_res2["framework.Location.isMock"], "ALREADY")
            s_res2 = {r.component: r.status for r in apply_services(env, dry_run=False)}
            self.assertEqual(s_res2["services.GnssLocationProvider.reportNmea"], "ALREADY")
            self.assertEqual(s_res2["services.TelephonyRegistry.notifyCellLocation"], "ALREADY")

            # Audit pass
            f_aud = {r.component: r.status for r in audit_framework(env)}
            self.assertEqual(f_aud["framework.WifiScanner.ServiceHandler"], "OK")
            self.assertEqual(f_aud["framework.Location.isMock"], "OK")
            s_aud = {r.component: r.status for r in audit_services(env)}
            self.assertEqual(s_aud["services.GnssLocationProvider.stealth_suppress"], "OK")
            self.assertEqual(s_aud["services.TelephonyRegistry.stealth_cell_suppress"], "OK")


    def test_v39_5_and_v39_6_tokopedia_grab_multiprofile_hooks(self):
        """Verify v39.5 (Tokopedia) and v39.6 (Grab/Credolab/Multi-Profile) auto-patcher hooks, idempotency, and audit."""
        def _w(p: Path, txt: str) -> None:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(txt, encoding="utf-8")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            kdir = root / "kernel/xiaomi/sdm660"
            fwb = root / "frameworks/base"

            # Minimal kernel tree with v39.5/v39.6 targets
            _w(kdir / "Makefile", "VERSION = 4\nPATCHLEVEL = 4\nSUBLEVEL = 247\n")
            _w(kdir / "mm/Makefile", "obj-y += util.o\n")
            _w(kdir / "fs/namei.c", (
                "#include <linux/fs.h>\n"
                "#include <linux/namei.h>\n"
                "SYSCALL_DEFINE4(mknodat, int, dfd, const char __user *, filename, umode_t, mode, unsigned, dev)\n{\n"
                "\tdentry = user_path_create(dfd, filename, &path, lookup_flags);\n"
                "\tif (IS_ERR(dentry))\n"
                "\t\treturn PTR_ERR(dentry);\n"
                "\treturn 0;\n}\n"
                "static long do_unlinkat(int dfd, const char __user *pathname)\n{\n"
                "\t\tinode = dentry->d_inode;\n"
                "\t\tif (d_is_negative(dentry))\n"
                "\t\t\tgoto slashes;\n"
                "\t\tihold(inode);\n"
                "slashes:\n\treturn 0;\n}\n"
            ))
            _w(kdir / "fs/stat.c", (
                "#include <linux/fs.h>\n"
                "int vfs_getattr_nosec(struct path *path, struct kstat *stat)\n{\n"
                "\tstruct inode *inode = d_backing_inode(path->dentry);\n\n"
                "\tif (inode->i_op->getattr)\n"
                "\t\treturn inode->i_op->getattr(path->mnt, path->dentry, stat);\n\n"
                "\tgeneric_fillattr(inode, stat);\n\treturn 0;\n}\n"
            ))
            _w(kdir / "fs/readdir.c", (
                "#include <linux/fs.h>\n"
                "static int filldir(struct dir_context *ctx, const char *name, int namlen, loff_t offset, u64 ino, unsigned int d_type)\n{\n"
                "\tstruct getdents_callback *buf = container_of(ctx, struct getdents_callback, ctx);\n"
                "\t(void)buf->sb;\n"
                "orig_flow:\n#endif // #ifdef CONFIG_KSU_SUSFS_SUS_PATH\n"
                "\tdirent = buf->current_dir;\n"
                "\tif (__put_user(d_ino, &dirent->d_ino))\n\t\tgoto efault;\n"
                "efault:\n\treturn 0;\n}\n"
                "static int filldir64(struct dir_context *ctx, const char *name, int namlen, loff_t offset, u64 ino, unsigned int d_type)\n{\n"
                "orig_flow:\n#endif // #ifdef CONFIG_KSU_SUSFS_SUS_PATH\n"
                "\tdirent = buf->current_dir;\n"
                "\tif (__put_user(ino, &dirent->d_ino))\n\t\tgoto efault;\n"
                "efault:\n\treturn 0;\n}\n"
            ))
            _w(kdir / "fs/proc/task_mmu.c", (
                "#include <linux/mm.h>\n"
                "static void show_map_vma(struct seq_file *m, struct vm_area_struct *vma, int is_pid)\n{\n"
                "\tif (file) {\n"
                "\t\tstruct inode *inode = file_inode(vma->vm_file);\n"
                "\t\tdev = inode->i_sb->s_dev;\n"
                "\t\tino = inode->i_ino;\n"
                "\t}\n}\n"
            ))
            _w(kdir / "drivers/mmc/core/mmc.c", (
                "#include <linux/slab.h>\n"
                'MMC_DEV_ATTR(cid, "%08x%08x%08x%08x\\n", card->raw_cid[0], card->raw_cid[1],\n'
                "\tcard->raw_cid[2], card->raw_cid[3]);\n"
            ))
            _w(kdir / "drivers/mmc/core/sd.c", (
                "#include <linux/slab.h>\n"
                'MMC_DEV_ATTR(cid, "%08x%08x%08x%08x\\n", card->raw_cid[0], card->raw_cid[1],\n'
                "\tcard->raw_cid[2], card->raw_cid[3]);\n"
            ))
            _w(kdir / "drivers/block/loop.c", (
                "static ssize_t loop_attr_backing_file_show(struct loop_device *lo, char *buf)\n{\n"
                "\tif (IS_ERR_OR_NULL(p))\n"
                "\t\tret = PTR_ERR(p);\n"
                "\telse {\n"
                "\t\tret = strlen(p);\n"
                "\t}\n\treturn ret;\n}\n"
            ))

            # Minimal framework/services targets for v39.5/v39.6
            _w(fwb / "wifi/java/android/net/wifi/WifiManager.java", (
                "public class WifiManager {\n"
                "    public DhcpInfo getDhcpInfo() {\n"
                "        try {\n"
                "            return mService.getDhcpInfo();\n"
                "        } catch (RemoteException e) { throw e.rethrowFromSystemServer(); }\n"
                "    }\n}\n"
            ))
            _w(fwb / "core/java/com/android/internal/os/PowerProfile.java", (
                "public class PowerProfile {\n"
                "    public double getAveragePowerOrDefault(String type, double defaultValue) {\n"
                "        if (sPowerItemMap.containsKey(type)) { return 0; }\n"
                "        return defaultValue;\n    }\n"
                "    public double getAveragePower(String type, int level) {\n"
                "        if (sPowerItemMap.containsKey(type)) { return 0; }\n"
                "        return 0;\n    }\n}\n"
            ))
            _w(fwb / "core/java/android/os/BatteryManager.java", (
                "public class BatteryManager {\n"
                "    public int getIntProperty(int id) {\n"
                "        long value = 0;\n"
                "        if (value == Long.MIN_VALUE) {\n"
                "            return Integer.MIN_VALUE;\n"
                "        }\n\n"
                "        return (int) value;\n    }\n}\n"
            ))
            _w(fwb / "core/java/android/accounts/AccountManager.java", (
                "public class AccountManager {\n"
                "    public String getUserData(final Account account, final String key) {\n"
                "        try {\n"
                "            return mService.getUserData(account, key);\n"
                "        } catch (RemoteException e) { throw e.rethrowFromSystemServer(); }\n"
                "    }\n"
                "    public void setUserData(final Account account, final String key, final String value) {\n"
                "        try {\n"
                "            mService.setUserData(account, key, value);\n"
                "        } catch (RemoteException e) { throw e.rethrowFromSystemServer(); }\n"
                "    }\n}\n"
            ))
            _w(fwb / "core/java/android/content/ContentResolver.java", (
                "public abstract class ContentResolver {\n"
                "    public Cursor query(Uri uri, String[] proj, Bundle queryArgs, CancellationSignal cs) {\n"
                "        Cursor stealthGsf = android.app.StealthProfileHook.maybeSpoofGsfCursor(uri, queryArgs);\n"
                "        if (stealthGsf != null) return stealthGsf;\n"
                "        return null;\n    }\n"
                "    public Bundle call(String authority, String method, String arg, Bundle extras) {\n"
                '        Preconditions.checkNotNull(authority, "authority");\n'
                '        Preconditions.checkNotNull(method, "method");\n'
                "        return null;\n    }\n}\n"
            ))
            _w(fwb / "services/backup/java/com/android/server/backup/utils/AppBackupUtils.java", (
                "public class AppBackupUtils {\n"
                "    public static boolean appIsEligibleForBackup(ApplicationInfo app) {\n"
                "        if ((app.flags & ApplicationInfo.FLAG_ALLOW_BACKUP) == 0) {\n"
                "            return false;\n"
                "        }\n\n"
                "        // 2. they run as a system-level uid\n"
                "        return true;\n    }\n}\n"
            ))

            env = detect_aosp_env(root, kernel_dir=kdir)
            k_res = {r.component: r.status for r in apply_kernel(env, dry_run=False)}
            for comp in (
                "kernel.fs_namei.mknodat",
                "kernel.fs_namei.unlinkat",
                "kernel.fs_stat.tmp_inode",
                "kernel.fs_readdir.adjust_inode",
                "kernel.fs_readdir.adjust_inode64",
                "kernel.proc_maps.adjust_inode",
                "kernel.mmc_cid",
                "kernel.sd_cid",
                "kernel.loop_backing_file",
            ):
                self.assertEqual(k_res.get(comp), "APPLIED", f"{comp} -> {k_res.get(comp)}")

            # Idempotency pass
            k_res2 = {r.component: r.status for r in apply_kernel(env, dry_run=False)}
            for comp in (
                "kernel.fs_namei.mknodat",
                "kernel.fs_namei.unlinkat",
                "kernel.fs_stat.adjust_inode",
                "kernel.fs_readdir.adjust_inode",
                "kernel.fs_readdir.adjust_inode64",
                "kernel.proc_maps.adjust_inode",
                "kernel.mmc_cid",
                "kernel.sd_cid",
                "kernel.loop_backing_file",
            ):
                self.assertEqual(k_res2.get(comp), "ALREADY", f"idempotent {comp} -> {k_res2.get(comp)}")

            ka = {r.component: r.status for r in audit_kernel(env)}
            for comp in (
                "kernel.core.adjust_inode",
                "kernel.core.mmc_cid",
                "kernel.fs_namei.mknodat",
                "kernel.fs_namei.unlinkat",
                "kernel.fs_stat.adjust_inode",
                "kernel.fs_readdir.adjust_inode",
                "kernel.proc_maps.adjust_inode",
                "kernel.mmc_cid",
                "kernel.sd_cid",
                "kernel.loop_backing_file",
            ):
                self.assertEqual(ka.get(comp), "OK", f"audit {comp} -> {ka.get(comp)}")

            fw_res = {r.component: r.status for r in apply_framework(env, dry_run=False)}
            for comp in (
                "framework.WifiManager.getDhcpInfo",
                "framework.PowerProfile.getAveragePowerOrDefault",
                "framework.PowerProfile.getAveragePower",
                "framework.BatteryManager.charge_counter",
                "framework.AccountManager.getUserData",
                "framework.AccountManager.setUserData",
                "framework.ContentResolver.cross_app_query",
                "framework.ContentResolver.cross_app_call",
            ):
                self.assertEqual(fw_res.get(comp), "APPLIED", f"{comp} -> {fw_res.get(comp)}")

            fw_res2 = {r.component: r.status for r in apply_framework(env, dry_run=False)}
            for comp in (
                "framework.WifiManager.getDhcpInfo",
                "framework.PowerProfile.getAveragePowerOrDefault",
                "framework.PowerProfile.getAveragePower",
                "framework.BatteryManager.charge_counter",
                "framework.AccountManager.getUserData",
                "framework.AccountManager.setUserData",
                "framework.ContentResolver.cross_app_query",
                "framework.ContentResolver.cross_app_call",
            ):
                self.assertEqual(fw_res2.get(comp), "ALREADY", f"idempotent {comp} -> {fw_res2.get(comp)}")

            fwa = {r.component: r.status for r in audit_framework(env)}
            for comp in (
                "framework.WifiManager.getDhcpInfo",
                "framework.PowerProfile.battery_capacity",
                "framework.BatteryManager.charge_counter",
                "framework.AccountManager.user_data_ns",
                "framework.ContentResolver.cross_app",
            ):
                self.assertEqual(fwa.get(comp), "OK", f"audit {comp} -> {fwa.get(comp)}")

            svc_res = {r.component: r.status for r in apply_services(env, dry_run=False)}
            self.assertEqual(svc_res.get("services.AppBackupUtils.exclude_stealth"), "APPLIED")
            svc_res2 = {r.component: r.status for r in apply_services(env, dry_run=False)}
            self.assertEqual(svc_res2.get("services.AppBackupUtils.exclude_stealth"), "ALREADY")
            svca = {r.component: r.status for r in audit_services(env)}
            self.assertEqual(svca.get("services.AppBackupUtils.exclude_stealth"), "OK")

        # Verify shipped Java hook and native/sys_cfg_ctl invariants
        hook_java = (REPO_ROOT / "userspace/framework/StealthProfileHook.java").read_text(encoding="utf-8")
        for sym in (
            "getSpoofedDhcpInfo",
            "getSpoofedBatteryCapacityMah",
            "adjustBatteryChargeCounter",
            "namespaceAccountKey",
            "shouldBlockCrossAppProvider",
        ):
            self.assertIn(sym, hook_java, f"Missing {sym} in StealthProfileHook.java")

        ctl = (REPO_ROOT / "native/sys_cfg_ctl").read_text(encoding="utf-8")
        for sym in ("cmd_deep_clean", "ext_media", "ext_obb", "deep-clean"):
            self.assertIn(sym, ctl, f"Missing {sym} in native/sys_cfg_ctl")
        self.assertNotIn('$BASE/apps/', ctl, "Regressed $BASE bug in sys_cfg_ctl")

    def test_v39_9_finasu_duck_hardening_and_uptime_change(self):
        """Verify v39.9 FinaSU Duck Detector 0/0 hardening and Global + Per-App Uptime Change."""
        prop_c = (REPO_ROOT / "kernel/rom_stealth_prop.c").read_text(encoding="utf-8")
        prop_c2 = (REPO_ROOT / "kernel/common/mm/rom_stealth_prop.c").read_text(encoding="utf-8")
        self.assertEqual(prop_c, prop_c2, "kernel/rom_stealth_prop.c out of sync with kernel/common/mm/")
        for sym in ("g_global_uptime_off", "global_uptime:", "finasu", "folkzygisk"):
            self.assertIn(sym, prop_c, f"Missing {sym} in rom_stealth_prop.c")
        self.assertIn('strcmp(cur_val, "none") == 0', prop_c)

        cfg = json.loads((REPO_ROOT / "config/default_hidden_packages.json").read_text(encoding="utf-8"))
        self.assertIn("me.yuki.fina", cfg["always_hidden_root_managers"])
        self.assertIn("me.yuki.fina", cfg["default_hidden_packages"])
        for rel in ("userspace/RomStealth.java", "userspace/framework/RomStealth.java"):
            rj = (REPO_ROOT / rel).read_text(encoding="utf-8")
            for sym in ('"me.yuki.fina"', "KEY_UPTIME_MODE", "KEY_UPTIME_OFFSET_SEC", "PROP_UPTIME_OFFSET"):
                self.assertIn(sym, rj)

        hook_java = (REPO_ROOT / "userspace/framework/StealthProfileHook.java").read_text(encoding="utf-8")
        self.assertNotIn('if ("securityLevel".equals(propertyName)) return "L1";', hook_java)
        self.assertIn('pkg.contains("finasu")', hook_java)

        sync_sh = (REPO_ROOT / "native/sys_cfg_sync").read_text(encoding="utf-8")
        for sym in ("me.yuki.fina", "sync_global_uptime_boot", "persist.sys.rom_stealth.uptime_off"):
            self.assertIn(sym, sync_sh)

        ctl_sh = (REPO_ROOT / "native/sys_cfg_ctl").read_text(encoding="utf-8")
        for sym in ("me.yuki.fina", "cmd_set_uptime", "cmd_set_global_uptime", "cmd_get_global_uptime", "set-uptime)"):
            self.assertIn(sym, ctl_sh)

        lib_c = (REPO_ROOT / "native/libstealth_prop.c").read_text(encoding="utf-8")
        self.assertIn('str_contains_ci(p, "finasu")', lib_c)
        self.assertIn('str_contains_ci(p, "folkzygisk")', lib_c)

        ui_ctrl = (REPO_ROOT / "userspace/md3_settings/RomStealthUiController.java").read_text(encoding="utf-8")
        for sym in ("Uptime Change", "showMd3UptimeDialog", "KEY_UPTIME_MODE", "PROP_UPTIME_OFFSET"):
            self.assertIn(sym, ui_ctrl)

        sp_act = (REPO_ROOT / "app/StealthProfiles/src/com/android/stealthprofiles/AppProfileDetailActivity.java").read_text(encoding="utf-8")
        for sym in ("Uptime Offset (Per-App)", "showUptimeDialog", "set-uptime "):
            self.assertIn(sym, sp_act)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            kdir = root / "kernel/test"
            (kdir / "fs/proc").mkdir(parents=True, exist_ok=True)
            (kdir / "Makefile").write_text("VERSION = 4\nPATCHLEVEL = 4\nSUBLEVEL = 302\n", encoding="utf-8")
            (kdir / "fs/stat.c").write_text(
                "#include <linux/fs.h>\n"
                "int vfs_getattr_nosec(struct path *path, struct kstat *stat)\n{\n"
                "\tstruct inode *inode = d_backing_inode(path->dentry);\n\n"
                "\tif (inode->i_op->getattr)\n"
                "\t\treturn inode->i_op->getattr(path->mnt, path->dentry, stat);\n\n"
                "\tgeneric_fillattr(inode, stat);\n\treturn 0;\n}\n",
                encoding="utf-8",
            )
            (kdir / "fs/proc/task_mmu.c").write_text("#include <linux/mm.h>\n", encoding="utf-8")
            (kdir / "fs/proc/array.c").write_text(
                "#include <linux/sched.h>\n"
                "static inline void task_state(struct seq_file *m, struct pid_namespace *ns, struct pid *pid, struct task_struct *p) {\n"
                "\tstruct task_struct *tracer;\n"
                "\tpid_t tpid = 0;\n"
                "\tif (pid) {\n"
                "\t\ttracer = ptrace_parent(p);\n"
                "\t\tif (tracer)\n"
                "\t\t\ttpid = task_pid_nr_ns(tracer, ns);\n"
                "\t}\n"
                "}\n",
                encoding="utf-8",
            )
            (kdir / "fs/proc/task_mmu.c").write_text(
                (kdir / "fs/proc/task_mmu.c").read_text(encoding="utf-8") +
                '\nstatic int show_smap(struct seq_file *m, void *v, int is_pid) {\n'
                '\tif (!rollup_mode || last_vma)\n'
                '\t\tseq_printf(m,\n'
                '\t\t\t   "Rss:            %8lu kB\\n"\n'
                '\t\t\t   "Anonymous:      %8lu kB\\n", 0UL, 0UL);\n'
                '\treturn 0;\n'
                '}\n',
                encoding="utf-8",
            )
            fsh = kdir / "KernelSU/kernel/feature/selinux_hide/selinux_hide_auto.c"
            fsh.parent.mkdir(parents=True, exist_ok=True)
            fsh.write_text(
                "static ssize_t my_write_context(struct file *file, char *buf, size_t size)\n{\n"
                "    length = ksu_security_context_to_sid(backup_policydb, backup_sidtab, buf, size, &sid, SECSID_NULL, GFP_KERNEL, NULL,\n"
                "                                         NULL);\n"
                "    if (length)\n"
                "        goto out;\n"
                "}\n"
                "static ssize_t my_write_access(struct file *file, char *buf, size_t size)\n{\n"
                "    ksu_security_compute_av_user(backup_policydb, backup_sidtab, ssid, tsid, tclass, &avd);\n"
                "}\n"
                "int ksu_handle_selinux_setprocattr(const char *name, void *value, size_t size)\n{\n"
                "        error = security_context_to_sid_live(value, size, &sid);\n"
                "        if (error) {\n"
                "            return error;\n"
                "        }\n"
                "}\n"
                "int ksu_handle_selinux_inode_setxattr(void)\n{\n"
                "    // Keep context parsing after native relabelfrom check\n"
                "    rc = security_context_to_sid_live(value, size, &newsid);\n"
                "}\n",
                encoding="utf-8",
            )
            env = detect_aosp_env(root, kdir)
            r1 = {r.component: r.status for r in apply_kernel(env, dry_run=False)}
            comps = (
                "kernel.proc_array.init_zygisk_tracer",
                "kernel.proc_smaps.webview_16k_align",
                "kernel.finasu.selinux_hide.helpers",
                "kernel.finasu.selinux_hide.context_adbroot",
                "kernel.finasu.selinux_hide.dirty_sepolicy",
                "kernel.finasu.selinux_hide.setprocattr_adbroot",
                "kernel.finasu.selinux_hide.setxattr_adbroot",
            )
            for comp in comps:
                self.assertEqual(r1.get(comp), "APPLIED", f"apply {comp} -> {r1.get(comp)}")
            r2 = {r.component: r.status for r in apply_kernel(env, dry_run=False)}
            for comp in comps:
                self.assertEqual(r2.get(comp), "ALREADY", f"idempotent {comp} -> {r2.get(comp)}")
            aud = {r.component: r.status for r in audit_kernel(env)}
            self.assertEqual(aud.get("kernel.proc_tracerpid"), "OK")
            self.assertEqual(aud.get("kernel.proc_array.init_zygisk_tracer"), "OK")
            self.assertEqual(aud.get("kernel.proc_smaps.webview_16k_align"), "OK")
            self.assertEqual(aud.get("kernel.finasu.selinux_hide"), "OK")

    def test_v40_finasu_dedup_and_consistency_hooks(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            kdir = root / "kernel/test/soc"
            (kdir / "fs/proc").mkdir(parents=True)
            (kdir / "kernel").mkdir(parents=True)
            (kdir / "KernelSU/kernel/feature").mkdir(parents=True)
            (kdir / "Makefile").write_text("VERSION = 4\nPATCHLEVEL = 4\nSUBLEVEL = 302\n", encoding="utf-8")
            (kdir / "kernel/sys.c").write_text(
                "#include <linux/syscalls.h>\n"
                "SYSCALL_DEFINE3(setpriority, int, which, int, who, int, niceval)\n{\n"
                "\t\t\tif (!user)\n\t\t\t\tgoto out_unlock;\t/* No processes for this user */\n"
                "#endif // #ifdef CONFIG_KSU_SUSFS_PRIORITY_UID_FILTER\n"
                "\t\t}\n\t\tdo_each_thread(g, p) {\n\t\t}\n}\n"
                "SYSCALL_DEFINE2(getpriority, int, which, int, who)\n{\n"
                "\tif (which > PRIO_USER || which < PRIO_PROCESS)\n\t\treturn -EINVAL;\n}\n",
                encoding="utf-8",
            )
            (kdir / "fs/proc/version.c").write_text(
                "#include <linux/fs.h>\n#include <linux/utsname.h>\n"
                "static int version_proc_show(struct seq_file *m, void *v)\n{\n"
                "\tseq_printf(m, linux_proc_banner,\n\t\tutsname()->sysname,\n\t\tutsname()->release,\n\t\tutsname()->version);\n"
                "\treturn 0;\n}\n",
                encoding="utf-8",
            )
            (kdir / "fs/readdir.c").write_text(
                "#include <linux/fs.h>\n"
                "#ifdef CONFIG_KSU_SUSFS\n#include <linux/susfs_def.h>\n#endif // #ifdef CONFIG_KSU_SUSFS\n"
                "static int filldir(struct dir_context *ctx, const char *name, int namlen, loff_t offset, u64 ino, unsigned int d_type) {\n"
                "#ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\tinode = ilookup(buf->sb, ino);\n\tif (!inode) {\n\t\tgoto orig_flow;\n\t}\n"
                "\tif (susfs_is_inode_sus_path(inode)) {\n\t\tiput(inode);\n\t\treturn 0;\n\t}\n\tiput(inode);\norig_flow:\n"
                "#endif // #ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\tdirent = buf->current_dir;\n\tif (__put_user(d_ino, &dirent->d_ino))\n\t\treturn -EFAULT;\n}\n"
                "static int filldir64(struct dir_context *ctx, const char *name, int namlen, loff_t offset, u64 ino, unsigned int d_type) {\n"
                "#ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\tinode = ilookup(buf->sb, ino);\n\tif (!inode) {\n\t\tgoto orig_flow;\n\t}\n"
                "\tif (susfs_is_inode_sus_path(inode)) {\n\t\tiput(inode);\n\t\treturn 0;\n\t}\n\tiput(inode);\norig_flow:\n"
                "#endif // #ifdef CONFIG_KSU_SUSFS_SUS_PATH\n\tdirent = buf->current_dir;\n\tif (__put_user(ino, &dirent->d_ino))\n\t\treturn -EFAULT;\n}\n",
                encoding="utf-8",
            )
            (kdir / "fs/proc/task_mmu.c").write_text(
                "#include <linux/mm.h>\n"
                "#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT\nextern void susfs_sus_kstat_spoof_show_map_vma(struct inode *inode, dev_t *out_dev, unsigned long *out_ino);\n#endif\n"
                "static void show_map_vma(struct seq_file *m, struct vm_area_struct *vma, int is_pid) {\n"
                "#ifdef CONFIG_KSU_SUSFS_SUS_KSTAT\n\t\tsusfs_sus_kstat_spoof_show_map_vma(inode, &dev, &ino);\n#endif\n}\n",
                encoding="utf-8",
            )
            (kdir / "KernelSU/kernel/feature/avc_spoof.c").write_text(
                "static int avc_spoof_set(u64 value) {\n"
                "    if (READ_ONCE(avc_spoof_enabled))\n        return 0;\n}\n"
                "void __init ksu_avc_spoof_init(void)\n{\n"
                "    int ret = register_kprobe(&avc_spoof_probe);\n\n"
                "    if (ret) {\n        pr_warn(\"avc_spoof: probe unavailable: %d\\n\", ret);\n        return;\n    }\n"
                "    ret = ksu_register_feature_handler(&avc_spoof_handler);\n"
                "    if (ret) {\n        unregister_kprobe(&avc_spoof_probe);\n        return;\n    }\n"
                "    avc_spoof_registered = true;\n}\n",
                encoding="utf-8",
            )
            env = detect_aosp_env(root, kdir)
            r1 = {r.component: r.status for r in apply_kernel(env, dry_run=False)}
            comps = (
                "kernel.getpriority_uid",
                "kernel.setpriority_uid",
                "kernel.proc_version.susfs_extern",
                "kernel.proc_version.show",
                "kernel.fs_readdir.sus_kstat_extern",
                "kernel.fs_readdir.adjust_inode",
                "kernel.fs_readdir.adjust_inode64",
                "kernel.proc_maps.sus_kstat_extern",
                "kernel.proc_maps.adjust_inode",
                "kernel.finasu.avc_spoof.dedup_set",
                "kernel.finasu.avc_spoof.dedup_init",
            )
            for comp in comps:
                self.assertEqual(r1.get(comp), "APPLIED", f"apply {comp} -> {r1.get(comp)}")
            r2 = {r.component: r.status for r in apply_kernel(env, dry_run=False)}
            for comp in comps:
                self.assertEqual(r2.get(comp), "ALREADY", f"idempotent {comp} -> {r2.get(comp)}")
            aud = {r.component: r.status for r in audit_kernel(env)}
            for ac in (
                "kernel.setpriority_uid",
                "kernel.proc_version.susfs_uname",
                "kernel.fs_readdir.sus_kstat_guard",
                "kernel.proc_maps.sus_kstat_guard",
                "kernel.finasu.avc_spoof.dedup",
            ):
                self.assertEqual(aud.get(ac), "OK", f"audit {ac} -> {aud.get(ac)}")

if __name__ == "__main__":
    unittest.main()
