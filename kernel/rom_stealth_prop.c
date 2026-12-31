#include <linux/kernel.h>
#include <linux/version.h>
#include <linux/module.h>
#include <linux/init.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
#include <linux/uaccess.h>
#include <linux/spinlock.h>
#include <linux/slab.h>
#include <linux/string.h>
#include <linux/cred.h>
#include <linux/uidgid.h>
#include <linux/fs.h>
#include <linux/fcntl.h>
#include <linux/dcache.h>
#include <linux/file.h>
#include <linux/vmalloc.h>
#include <linux/shmem_fs.h>
#include <linux/statfs.h>
#include <linux/math64.h>
#include <linux/time.h>
#include <uapi/linux/sysinfo.h>
#include <linux/rom_stealth.h>

dev_t g_rs_props_dev = 0;

#define MAX_STEALTH_UIDS 128
#define MAX_ISO_UIDS 128
#define MAX_HIDDEN_PKGS 256
#define MAX_HIDE_ENROLLED 128

#define RS_PRCTL_SET_HIDE_DEV       1
#define RS_PRCTL_SET_HIDE_APPLIST   2
#define RS_PRCTL_SET_HIDDEN_PKGS    3
#define RS_PRCTL_SET_ISO_STORAGE    4
#define RS_PRCTL_SET_STRICT_APPLIST 5

#define RS_PROP_AREA_MAGIC        0x504f5250U
#define RS_PROP_AREA_VERSION      0xfc6ed0abU
#define RS_PROP_VALUE_MAX         92U
#define RS_PROP_LONG_FLAG         (1U << 16)
#define RS_PROP_AREA_HDR_SZ       128U
#define RS_PROP_BT_SZ             20U
#define RS_PROP_INFO_SZ           96U

struct stealth_uid_entry {
	bool used;
	u32 uid;
	char hw[96];
	char soc_serial[32];
	char boot_id[48];
	u64 uptime_off;
	u32 ram_mb;
	char sprop_path[128];
	u32 storage_gb;
	char brand[24];
};

#if LINUX_VERSION_CODE >= KERNEL_VERSION(6, 0, 0)
#define rs_strcopy(dst, src, len) strscpy((dst), (src), (len))
#else
#define rs_strcopy(dst, src, len) strlcpy((dst), (src), (len))
#endif

#if LINUX_VERSION_CODE >= KERNEL_VERSION(6, 8, 0)
#define RS_D_ALIAS d_alias
#else
#define RS_D_ALIAS d_u.d_alias
#endif

struct stealth_iso_entry {
	bool used;
	u32 iso_uid;
	u32 owner_uid;
};

static DEFINE_SPINLOCK(stealth_lock);
static struct stealth_uid_entry g_uid_map[MAX_STEALTH_UIDS];
static struct stealth_iso_entry g_iso_map[MAX_ISO_UIDS];
static u32 g_hide_dev_uids[MAX_HIDE_ENROLLED];
static int g_hide_dev_cnt = 0;
static u32 g_hide_al_uids[MAX_HIDE_ENROLLED];
static int g_hide_al_cnt = 0;
static u32 g_strict_al_uids[MAX_HIDE_ENROLLED];
static int g_strict_al_cnt = 0;
static u32 g_iso_storage_uids[MAX_HIDE_ENROLLED];
static int g_iso_storage_cnt = 0;
static u32 g_hidden_appids[MAX_HIDDEN_PKGS];
static int g_hidden_appid_cnt = 0;

static u32 cur_uid(void)
{
	return from_kuid(&init_user_ns, current_uid());
}

static u32 cur_appid(void)
{
	return cur_uid() % 100000U;
}

static u32 rs_resolve_uid_locked(u32 uid)
{
	int i;
	u32 appid = uid % 100000U;
	if (appid >= 90000U && appid <= 99999U) {
		for (i = 0; i < MAX_ISO_UIDS; i++) {
			if (g_iso_map[i].used && g_iso_map[i].iso_uid == uid)
				return g_iso_map[i].owner_uid;
		}
	}
	return uid;
}

static inline u32 rs_resolve_uid(u32 uid)
{
	unsigned long flags;
	u32 res;
	if ((uid % 100000U) < 90000U)
		return uid;
	spin_lock_irqsave(&stealth_lock, flags);
	res = rs_resolve_uid_locked(uid);
	spin_unlock_irqrestore(&stealth_lock, flags);
	return res;
}

static bool uid_in_list(u32 uid, const u32 *arr, int cnt)
{
	int i;
	for (i = 0; i < cnt; i++) {
		if (arr[i] == uid)
			return true;
	}
	return false;
}

bool rom_stealth_is_hide_dev_current(void)
{
	u32 uid;
	unsigned long flags;
	bool res;
	if (cur_appid() < 10000U)
		return false;
	spin_lock_irqsave(&stealth_lock, flags);
	uid = rs_resolve_uid_locked(cur_uid());
	res = uid_in_list(uid, g_hide_dev_uids, g_hide_dev_cnt);
	spin_unlock_irqrestore(&stealth_lock, flags);
	return res;
}

bool rom_stealth_is_hide_applist_current(void)
{
	u32 uid;
	unsigned long flags;
	bool res;
	if (cur_appid() < 10000U)
		return false;
	spin_lock_irqsave(&stealth_lock, flags);
	uid = rs_resolve_uid_locked(cur_uid());
	res = uid_in_list(uid, g_hide_al_uids, g_hide_al_cnt);
	spin_unlock_irqrestore(&stealth_lock, flags);
	return res;
}

bool rom_stealth_is_strict_applist_current(void)
{
	u32 uid;
	unsigned long flags;
	bool res;
	if (cur_appid() < 10000U)
		return false;
	spin_lock_irqsave(&stealth_lock, flags);
	uid = rs_resolve_uid_locked(cur_uid());
	res = uid_in_list(uid, g_strict_al_uids, g_strict_al_cnt);
	spin_unlock_irqrestore(&stealth_lock, flags);
	return res;
}

bool rom_stealth_is_iso_storage_current(void)
{
	u32 uid;
	unsigned long flags;
	bool res;
	if (cur_appid() < 10000U)
		return false;
	spin_lock_irqsave(&stealth_lock, flags);
	uid = rs_resolve_uid_locked(cur_uid());
	res = uid_in_list(uid, g_iso_storage_uids, g_iso_storage_cnt);
	spin_unlock_irqrestore(&stealth_lock, flags);
	return res;
}

bool rom_stealth_is_hidden_pkg_appid(u32 appid)
{
	unsigned long flags;
	bool res;
	if (appid < 10000)
		return false;
	spin_lock_irqsave(&stealth_lock, flags);
	res = uid_in_list(appid, g_hidden_appids, g_hidden_appid_cnt);
	spin_unlock_irqrestore(&stealth_lock, flags);
	return res;
}

long rom_stealth_dev_prctl(unsigned long cmd, unsigned long arg)
{
	unsigned long flags;
	int i;

	if (cmd == RS_PRCTL_SET_HIDE_DEV || cmd == RS_PRCTL_SET_HIDE_APPLIST ||
	    cmd == RS_PRCTL_SET_ISO_STORAGE || cmd == RS_PRCTL_SET_STRICT_APPLIST) {
		u32 tmp[MAX_HIDE_ENROLLED];
		u32 cnt = (u32)(arg & 0xFFFFU);
		void __user *uptr = (void __user *)(arg >> 16);
		if (cnt > MAX_HIDE_ENROLLED)
			return -EINVAL;
		if (cnt > 0 && uptr && copy_from_user(tmp, uptr, cnt * sizeof(u32)))
			return -EFAULT;
		spin_lock_irqsave(&stealth_lock, flags);
		if (cmd == RS_PRCTL_SET_HIDE_DEV) {
			for (i = 0; i < (int)cnt; i++) g_hide_dev_uids[i] = tmp[i];
			g_hide_dev_cnt = (int)cnt;
		} else if (cmd == RS_PRCTL_SET_HIDE_APPLIST) {
			for (i = 0; i < (int)cnt; i++) g_hide_al_uids[i] = tmp[i];
			g_hide_al_cnt = (int)cnt;
		} else if (cmd == RS_PRCTL_SET_STRICT_APPLIST) {
			for (i = 0; i < (int)cnt; i++) g_strict_al_uids[i] = tmp[i];
			g_strict_al_cnt = (int)cnt;
		} else {
			for (i = 0; i < (int)cnt; i++) g_iso_storage_uids[i] = tmp[i];
			g_iso_storage_cnt = (int)cnt;
		}
		spin_unlock_irqrestore(&stealth_lock, flags);
		return 0;
	} else if (cmd == RS_PRCTL_SET_HIDDEN_PKGS) {
		u32 tmp[MAX_HIDDEN_PKGS];
		u32 cnt = (u32)(arg & 0xFFFFU);
		void __user *uptr = (void __user *)(arg >> 16);
		if (cnt > MAX_HIDDEN_PKGS)
			return -EINVAL;
		if (cnt > 0 && uptr && copy_from_user(tmp, uptr, cnt * sizeof(u32)))
			return -EFAULT;
		spin_lock_irqsave(&stealth_lock, flags);
		for (i = 0; i < (int)cnt; i++) g_hidden_appids[i] = tmp[i];
		g_hidden_appid_cnt = (int)cnt;
		spin_unlock_irqrestore(&stealth_lock, flags);
		return 0;
	}
	return -EINVAL;
}

static const char * const rs_hidden_sdcard_dirs[] = {
	"MT2", "TWRP", "Fox", "OrangeFox", "KernelSU", "Magisk",
	"LSPosed", "BakaSU", "SukiSU", "APatch", "LuckyPatcher",
	"SwiftBackup", "TitaniumBackup",
};

static bool rs_is_storage_root_parent(const struct dentry *parent, const struct super_block *sb)
{
	if (!parent)
		return false;
	if (sb && parent == sb->s_root)
		return true;
	if (parent->d_name.len == 1 && parent->d_name.name[0] == '0')
		return true;
	if (strcmp(parent->d_name.name, "legacy") == 0 ||
	    strcmp(parent->d_name.name, "emulated") == 0 ||
	    strcmp(parent->d_name.name, "primary") == 0)
		return true;
	return false;
}

static bool rs_is_hidden_sdcard_dir_inode(struct inode *inode)
{
	struct dentry *d;
	bool hit = false;
	size_t i;

	if (!S_ISDIR(inode->i_mode))
		return false;

	spin_lock(&inode->i_lock);
	hlist_for_each_entry(d, &inode->i_dentry, RS_D_ALIAS) {
		if (d->d_name.len < 3 || d->d_name.len > 15)
			continue;
		for (i = 0; i < ARRAY_SIZE(rs_hidden_sdcard_dirs); i++) {
			if (strcmp(d->d_name.name, rs_hidden_sdcard_dirs[i]) == 0 &&
			    rs_is_storage_root_parent(d->d_parent, d->d_sb)) {
				hit = true;
				break;
			}
		}
		if (hit)
			break;
	}
	spin_unlock(&inode->i_lock);
	return hit;
}

bool rom_stealth_is_hidden_app_inode(struct inode *inode)
{
	u32 ino_appid;
	bool hide_al;
	bool strict_al;
	if (!inode || cur_appid() < 10000U)
		return false;
	hide_al = rom_stealth_is_hide_applist_current();
	strict_al = rom_stealth_is_strict_applist_current();
	if (!hide_al && !strict_al)
		return false;
	ino_appid = from_kuid(&init_user_ns, inode->i_uid) % 100000U;
	if (ino_appid >= 10000 && ino_appid != cur_appid()) {
		if (strict_al)
			return true;
		return rom_stealth_is_hidden_pkg_appid(ino_appid);
	}
	if (hide_al && ino_appid < 10000U && rs_is_hidden_sdcard_dir_inode(inode))
		return true;
	return false;
}

bool rom_stealth_is_hidden_dirent(struct file *dir_file, const char *name, int namlen)
{
	if (cur_appid() < 10000U || !name || namlen <= 0)
		return false;
	if (namlen == 15 && memcmp(name, "stealth_uid_map", 15) == 0)
		return true;
	if (namlen == 16 && memcmp(name, "stealth_profiles", 16) == 0)
		return true;
	if ((namlen == 14 && memcmp(name, "StealthBackups", 14) == 0) ||
	    (namlen == 8 && memcmp(name, "KuySpoof", 8) == 0) ||
	    (namlen == 3 && memcmp(name, "Fox", 3) == 0) ||
	    (namlen == 4 && memcmp(name, "TWRP", 4) == 0) ||
	    (namlen == 9 && memcmp(name, "OrangeFox", 9) == 0) ||
	    (namlen == 7 && memcmp(name, "XBackup", 7) == 0))
		return true;
	if ((namlen == 21 && memcmp(name, ".stealth_profile.conf", 21) == 0) ||
	    (namlen == 14 && memcmp(name, ".stealth_sprop", 14) == 0) ||
	    (namlen == 21 && memcmp(name, ".stealth_otacerts.zip", 21) == 0))
		return true;
	if (namlen == 3 && memcmp(name, "adb", 3) == 0 && dir_file &&
	    dir_file->f_path.dentry && dir_file->f_path.dentry->d_name.len == 4 &&
	    memcmp(dir_file->f_path.dentry->d_name.name, "data", 4) == 0)
		return true;
	if (namlen == 2 && memcmp(name, "su", 2) == 0)
		return true;
	if (rom_stealth_is_hide_applist_current()) {
		if ((namlen >= 10 && memcmp(name, "Nusantara-", 10) == 0) ||
		    (namlen >= 10 && memcmp(name, "PixelGApps", 10) == 0) ||
		    (namlen >= 8  && memcmp(name, "NikGapps", 8) == 0) ||
		    (namlen >= 12 && memcmp(name, "AlwaysStrong", 12) == 0) ||
		    (namlen >= 13 && memcmp(name, "duck_detector", 13) == 0) ||
		    (namlen >= 10 && memcmp(name, "evokerrkey", 10) == 0) ||
		    (namlen >= 6  && memcmp(name, "keybox", 6) == 0) ||
		    (namlen == 8  && memcmp(name, "pif.json", 8) == 0) ||
		    (namlen >= 14 && memcmp(name, "magisk_patched", 14) == 0) ||
		    (namlen >= 12 && memcmp(name, "libc32_fixed", 12) == 0) ||
		    (namlen >= 12 && memcmp(name, "libc64_fixed", 12) == 0) ||
		    (namlen >= 15 && memcmp(name, "test_clean_libc", 15) == 0))
			return true;
	}
	return false;
}

bool rom_stealth_is_hidden_map_file(struct file *file)
{
	struct dentry *d, *parent;
	int depth;
	bool hit = false;
	if (!file || cur_appid() < 10000U)
		return false;
	rcu_read_lock();
	d = file->f_path.dentry;
	if (d && d->d_name.name) {
		if (strnstr(d->d_name.name, "frida", d->d_name.len) ||
		    strnstr(d->d_name.name, "lsposed", d->d_name.len) ||
		    strnstr(d->d_name.name, "magisk", d->d_name.len) ||
		    strnstr(d->d_name.name, "stealth_prop", d->d_name.len) ||
		    strnstr(d->d_name.name, "android_prop_compat", d->d_name.len) ||
		    strnstr(d->d_name.name, "bakasu", d->d_name.len) ||
		    strnstr(d->d_name.name, "finasu", d->d_name.len) ||
		    strnstr(d->d_name.name, "folkzygisk", d->d_name.len) ||
		    strnstr(d->d_name.name, "kernelsu", d->d_name.len) ||
		    strnstr(d->d_name.name, "susfs", d->d_name.len) ||
		    strnstr(d->d_name.name, "zygisk", d->d_name.len) ||
		    strnstr(d->d_name.name, "shamiko", d->d_name.len) ||
		    strnstr(d->d_name.name, "xposed", d->d_name.len) ||
		    strnstr(d->d_name.name, "riru", d->d_name.len) ||
		    strnstr(d->d_name.name, "sys_cfg", d->d_name.len) ||
		    strnstr(d->d_name.name, "sys_fs_ctl", d->d_name.len)) {
			rcu_read_unlock();
			return true;
		}
	}
	for (depth = 0; d && depth < 16; depth++) {
		parent = READ_ONCE(d->d_parent);
		if (d->d_name.len == 3 && d->d_name.name &&
		    memcmp(d->d_name.name, "adb", 3) == 0 && parent &&
		    ((d->d_sb && parent == d->d_sb->s_root) ||
		     (parent->d_name.len == 4 && parent->d_name.name &&
		      memcmp(parent->d_name.name, "data", 4) == 0))) {
			hit = true;
			break;
		}
		if (!parent || parent == d)
			break;
		d = parent;
	}
	rcu_read_unlock();
	return hit;
}

static bool rs_k_is_hidden_prop(const char *name, const char *target_brand)
{
	if (!name || !name[0])
		return false;
	if (strncmp(name, "ro.nad.", 7) == 0 ||
	    strncmp(name, "ro.lineage.", 11) == 0 ||
	    strncmp(name, "ro.du.", 6) == 0 ||
	    strncmp(name, "persist.sys.du.", 15) == 0 ||
	    strcmp(name, "ro.modversion") == 0 ||
	    strncmp(name, "ro.nusantara.", 13) == 0 ||
	    strncmp(name, "persist.nad.", 12) == 0 ||
	    strncmp(name, "persist.sys.rom_stealth.", 24) == 0 ||
	    strncmp(name, "persist.sys.always_strong.", 26) == 0 ||
	    strncmp(name, "ro.twrp.", 8) == 0 ||
	    strncmp(name, "ro.orangefox.", 13) == 0 ||
	    strncmp(name, "persist.magisk.", 15) == 0 ||
	    strcmp(name, "init.svc.sys_cfg_sync") == 0 ||
	    strcmp(name, "init.svc.sys_cfg_ctl") == 0 ||
	    strcmp(name, "init.svc.sys_fs_ctl") == 0 ||
	    strcmp(name, "init.svc.magiskd") == 0)
		return true;

	if (!target_brand || !target_brand[0])
		return false;

	{
		bool tgt_xiaomi = (strcmp(target_brand, "xiaomi") == 0 ||
				   strcmp(target_brand, "redmi") == 0 ||
				   strcmp(target_brand, "poco") == 0);
		bool tgt_samsung = (strcmp(target_brand, "samsung") == 0);
		bool tgt_oplus = (strcmp(target_brand, "oppo") == 0 ||
				  strcmp(target_brand, "realme") == 0 ||
				  strcmp(target_brand, "oneplus") == 0);
		bool tgt_vivo = (strcmp(target_brand, "vivo") == 0 ||
				 strcmp(target_brand, "iqoo") == 0);
		bool tgt_huawei = (strcmp(target_brand, "huawei") == 0 ||
				   strcmp(target_brand, "honor") == 0);

		if (!tgt_xiaomi && (strncmp(name, "ro.ril.miui.", 12) == 0 ||
				    strncmp(name, "ro.miui.", 8) == 0 ||
				    strncmp(name, "ro.mi.os.", 9) == 0 ||
				    strncmp(name, "persist.sys.miui.", 17) == 0 ||
				    strncmp(name, "ro.vendor.miui.", 15) == 0))
			return true;
		if (!tgt_samsung && (strncmp(name, "ro.csc.", 7) == 0 ||
				     strncmp(name, "ro.samsung.", 11) == 0 ||
				     strncmp(name, "ro.build.version.oneui", 22) == 0 ||
				     strncmp(name, "ro.boot.knox", 12) == 0 ||
				     strncmp(name, "ro.security.vaultkeeper", 23) == 0))
			return true;
		if (!tgt_oplus && (strncmp(name, "ro.oplus.", 9) == 0 ||
				   strncmp(name, "ro.oppo.", 8) == 0 ||
				   strncmp(name, "ro.vendor.oplus.", 16) == 0 ||
				   strncmp(name, "ro.build.version.oplusrom", 25) == 0 ||
				   strncmp(name, "ro.build.version.opporom", 24) == 0 ||
				   strncmp(name, "ro.realme.", 10) == 0 ||
				   strncmp(name, "ro.boot.realme", 14) == 0))
			return true;
		if (!tgt_vivo && (strncmp(name, "ro.vivo.", 8) == 0 ||
				  strncmp(name, "persist.vivo.", 13) == 0))
			return true;
		if (!tgt_huawei && (strncmp(name, "ro.huawei.", 10) == 0 ||
				    strncmp(name, "ro.hw.", 6) == 0 ||
				    strncmp(name, "ro.build.version.emui", 21) == 0 ||
				    strncmp(name, "ro.build.version.magic", 22) == 0 ||
				    strncmp(name, "ro.config.hw_", 13) == 0))
			return true;
		if (strncmp(name, "ro.gn.", 6) == 0 ||
		    strncmp(name, "ro.smartisan.", 13) == 0 ||
		    strncmp(name, "ro.lenovo.", 10) == 0 ||
		    strncmp(name, "ro.letv.", 8) == 0 ||
		    strncmp(name, "ro.yunos.", 9) == 0 ||
		    strncmp(name, "ro.aliyun.", 10) == 0 ||
		    strncmp(name, "ro.sys.aliyun.", 14) == 0)
			return true;
	}
	return false;
}

static bool rs_sprop_lookup(const char *sprop, size_t sprop_len,
			    const char *key, char *val_out, size_t val_max)
{
	size_t klen, pos = 0;

	if (!sprop || sprop_len == 0 || !key || !val_out || val_max < 2)
		return false;
	klen = strlen(key);
	if (klen == 0 || (klen == 17 && memcmp(key, "ro.board.platform", 17) == 0))
		return false;

	while (pos < sprop_len) {
		size_t end = pos;
		size_t trim_end;
		while (end < sprop_len && sprop[end] != '\n')
			end++;
		trim_end = end;
		while (trim_end > pos &&
		       (sprop[trim_end - 1] == '\r' || sprop[trim_end - 1] == ' '))
			trim_end--;
		if (trim_end > pos + klen + 1 && sprop[pos] != '#' &&
		    sprop[pos + klen] == '=' &&
		    memcmp(sprop + pos, key, klen) == 0) {
			size_t vlen = trim_end - (pos + klen + 1);
			if (vlen >= val_max)
				vlen = val_max - 1;
			memcpy(val_out, sprop + pos + klen + 1, vlen);
			val_out[vlen] = '\0';
			return vlen > 0;
		}
		pos = (end < sprop_len) ? (end + 1) : sprop_len;
	}
	return false;
}

static void rs_write_prop_info_val(char *pa_buf, size_t data_sz, u32 pi_off,
				   const char *new_val)
{
	char *data = pa_buf + RS_PROP_AREA_HDR_SZ;
	char *pi = data + pi_off;
	u32 old_serial = *(u32 *)pi;
	size_t vlen = strlen(new_val);

	if (vlen < RS_PROP_VALUE_MAX) {
		memset(pi + 4, 0, RS_PROP_VALUE_MAX);
		memcpy(pi + 4, new_val, vlen);
		*(u32 *)pi = ((u32)vlen << 24) | (old_serial & 0x0000FFFEU);
		return;
	}

	/* Long property (>= 92 bytes): allocate from prop_area->bytes_used_ using AOSP kLongFlag layout */
	{
		u32 bytes_used = (u32)ALIGN(*(u32 *)pa_buf, 4);
		u32 aligned = (u32)ALIGN(vlen + 1, 4);
		static const char long_err[] = "Must use __system_property_read_callback() to read";

		if (bytes_used >= RS_PROP_BT_SZ && bytes_used > pi_off &&
		    (size_t)bytes_used + aligned <= data_sz) {
			memcpy(data + bytes_used, new_val, vlen);
			data[bytes_used + vlen] = '\0';
			memset(pi + 4, 0, RS_PROP_VALUE_MAX);
			memcpy(pi + 4, long_err, sizeof(long_err));
			*(u32 *)(pi + 4 + 56) = bytes_used - pi_off;
			*(u32 *)pi = (50U << 24) | RS_PROP_LONG_FLAG | (old_serial & 0x0000FFFEU);
			*(u32 *)pa_buf = bytes_used + aligned;
			return;
		}
	}

	/* Safe fallback if area has no spare space */
	memset(pi + 4, 0, RS_PROP_VALUE_MAX);
	memcpy(pi + 4, new_val, RS_PROP_VALUE_MAX - 1);
	*(u32 *)pi = ((RS_PROP_VALUE_MAX - 1) << 24) | (old_serial & 0x0000FFFEU);
}

static int rs_cmp_prop_name(const char *one, u32 one_len,
			    const char *two, u32 two_len)
{
	if (one_len < two_len)
		return -1;
	if (one_len > two_len)
		return 1;
	return memcmp(one, two, one_len);
}

static void *rs_pa_alloc(char *pa_buf, size_t data_sz, size_t size, u32 *out_off)
{
	u32 bytes_used = *(u32 *)pa_buf;
	size_t aligned = ALIGN(size, 4);

	if ((size_t)bytes_used + aligned > data_sz)
		return NULL;
	*out_off = bytes_used;
	*(u32 *)pa_buf = (u32)(bytes_used + aligned);
	return pa_buf + RS_PROP_AREA_HDR_SZ + bytes_used;
}

static u32 rs_pa_new_bt(char *pa_buf, size_t data_sz, const char *seg, u32 seg_len)
{
	u32 off = 0;
	char *bt = rs_pa_alloc(pa_buf, data_sz, RS_PROP_BT_SZ + seg_len + 1, &off);

	if (!bt)
		return 0;
	*(u32 *)(bt + 0) = seg_len;
	*(u32 *)(bt + 4) = 0;
	*(u32 *)(bt + 8) = 0;
	*(u32 *)(bt + 12) = 0;
	*(u32 *)(bt + 16) = 0;
	memcpy(bt + RS_PROP_BT_SZ, seg, seg_len);
	bt[RS_PROP_BT_SZ + seg_len] = '\0';
	return off;
}

static bool rs_pa_trie_add(char *pa_buf, size_t data_sz,
			   const char *name, size_t nlen,
			   const char *val, size_t vlen, u32 serial_low)
{
	static const char long_err[] = "Must use __system_property_read_callback() to read";
	char *data = pa_buf + RS_PROP_AREA_HDR_SZ;
	const char *rem = name;
	u32 cur_off = 0;

	if (!name || nlen == 0)
		return false;

	for (;;) {
		const char *sep = strchr(rem, '.');
		bool want_sub = (sep != NULL);
		u32 seg_len = want_sub ? (u32)(sep - rem) : (u32)strlen(rem);
		u32 child_off;

		if (seg_len == 0)
			return false;

		child_off = *(u32 *)(data + cur_off + 16);
		if (child_off == 0) {
			child_off = rs_pa_new_bt(pa_buf, data_sz, rem, seg_len);
			if (!child_off)
				return false;
			*(u32 *)(data + cur_off + 16) = child_off;
			cur_off = child_off;
		} else {
			u32 node_off = child_off;

			for (;;) {
				char *bt = data + node_off;
				u32 bt_nlen = *(u32 *)(bt + 0);
				int cmp = rs_cmp_prop_name(rem, seg_len, bt + RS_PROP_BT_SZ, bt_nlen);

				if (cmp == 0) {
					cur_off = node_off;
					break;
				} else if (cmp < 0) {
					u32 lo = *(u32 *)(bt + 8);

					if (lo != 0) {
						node_off = lo;
					} else {
						u32 n_off = rs_pa_new_bt(pa_buf, data_sz, rem, seg_len);

						if (!n_off)
							return false;
						*(u32 *)(bt + 8) = n_off;
						cur_off = n_off;
						break;
					}
				} else {
					u32 ro = *(u32 *)(bt + 12);

					if (ro != 0) {
						node_off = ro;
					} else {
						u32 n_off = rs_pa_new_bt(pa_buf, data_sz, rem, seg_len);

						if (!n_off)
							return false;
						*(u32 *)(bt + 12) = n_off;
						cur_off = n_off;
						break;
					}
				}
			}
		}
		if (!want_sub)
			break;
		rem = sep + 1;
	}

	if (*(u32 *)(data + cur_off + 4) != 0)
		return true;

	{
		u32 pi_off = 0;
		char *pi = rs_pa_alloc(pa_buf, data_sz, RS_PROP_INFO_SZ + nlen + 1, &pi_off);

		if (!pi)
			return false;
		memcpy(pi + RS_PROP_INFO_SZ, name, nlen);
		pi[RS_PROP_INFO_SZ + nlen] = '\0';
		if (vlen < RS_PROP_VALUE_MAX) {
			memset(pi + 4, 0, RS_PROP_VALUE_MAX);
			memcpy(pi + 4, val, vlen);
			*(u32 *)pi = ((u32)vlen << 24) | (serial_low & 0x0000FFFEU);
		} else {
			u32 lv_off = 0;
			char *lv = rs_pa_alloc(pa_buf, data_sz, vlen + 1, &lv_off);

			if (!lv)
				return false;
			memcpy(lv, val, vlen);
			lv[vlen] = '\0';
			memset(pi + 4, 0, RS_PROP_VALUE_MAX);
			memcpy(pi + 4, long_err, sizeof(long_err));
			*(u32 *)(pi + 4 + 56) = lv_off - pi_off;
			*(u32 *)pi = ((u32)(sizeof(long_err) - 1) << 24) |
				     RS_PROP_LONG_FLAG | (serial_low & 0x0000FFFEU);
		}
		*(u32 *)(data + cur_off + 4) = pi_off;
	}
	return true;
}

static bool rs_read_cur_val(const char *data, size_t data_sz, u32 prop_off,
			    const char **val_ptr, size_t *val_len)
{
	const char *pi = data + prop_off;
	u32 serial = *(const u32 *)pi;

	if (serial & RS_PROP_LONG_FLAG) {
		u32 loff = *(const u32 *)(pi + 4 + 56);
		size_t abs_off = (size_t)prop_off + (size_t)loff;
		size_t max_l, l;

		if (abs_off >= data_sz)
			return false;
		max_l = data_sz - abs_off;
		l = strnlen(data + abs_off, max_l);
		if (l >= max_l)
			return false;
		*val_ptr = data + abs_off;
		*val_len = l;
		return true;
	}
	{
		u32 l = serial >> 24;

		if (l >= RS_PROP_VALUE_MAX || pi[4 + l] != '\0')
			return false;
		*val_ptr = pi + 4;
		*val_len = l;
		return true;
	}
}

static bool rs_resolve_prop_override(const char *pname, const char *cur_val,
				     const char *sprop, size_t sprop_len,
				     char *ov_out, size_t ov_max)
{
	/* Universal clean-device properties for all user & isolated app processes */
	if (strcmp(pname, "persist.sys.usb.config") == 0 ||
	    strcmp(pname, "sys.usb.config") == 0 ||
	    strcmp(pname, "sys.usb.state") == 0) {
		if (strstr(cur_val, "adb") != NULL || strcmp(cur_val, "none") == 0 || cur_val[0] == '\0') {
			rs_strcopy(ov_out, "mtp", ov_max);
			return true;
		}
		return false;
	}
	if (strcmp(pname, "sys.usb.ffs.ready") == 0 ||
	    strcmp(pname, "sys.oem_unlock_allowed") == 0 ||
	    strcmp(pname, "ro.oem_unlock_supported") == 0 ||
	    strcmp(pname, "service.adb.root") == 0) {
		if (strcmp(cur_val, "0") != 0) {
			rs_strcopy(ov_out, "0", ov_max);
			return true;
		}
		return false;
	}
	if (strcmp(pname, "init.svc.adbd") == 0 ||
	    strcmp(pname, "init.svc.adb_root") == 0) {
		if (strcmp(cur_val, "stopped") != 0) {
			rs_strcopy(ov_out, "stopped", ov_max);
			return true;
		}
		return false;
	}
	if (strcmp(pname, "ro.crypto.state") == 0) {
		if (strcmp(cur_val, "encrypted") != 0) {
			rs_strcopy(ov_out, "encrypted", ov_max);
			return true;
		}
		return false;
	}
	if (strcmp(pname, "ro.boot.veritymode") == 0) {
		if (strcmp(cur_val, "enforcing") != 0) {
			rs_strcopy(ov_out, "enforcing", ov_max);
			return true;
		}
		return false;
	}
	if (strcmp(pname, "ro.secureboot.lockstate") == 0 ||
	    strcmp(pname, "ro.boot.vbmeta.device_state") == 0) {
		if (strcmp(cur_val, "locked") != 0) {
			rs_strcopy(ov_out, "locked", ov_max);
			return true;
		}
		return false;
	}
	if (strcmp(pname, "ro.boot.verifiedbootstate") == 0) {
		if (strcmp(cur_val, "green") != 0) {
			rs_strcopy(ov_out, "green", ov_max);
			return true;
		}
		return false;
	}
	if (strcmp(pname, "ro.boot.flash.locked") == 0) {
		if (strcmp(cur_val, "1") != 0) {
			rs_strcopy(ov_out, "1", ov_max);
			return true;
		}
		return false;
	}
	if (strcmp(pname, "persist.sys.boot.reason.history") == 0 ||
	    strcmp(pname, "sys.boot.reason") == 0 ||
	    strcmp(pname, "sys.boot.reason.last") == 0 ||
	    strcmp(pname, "persist.sys.boot.reason") == 0) {
		if (strstr(cur_val, "adb") != NULL ||
		    strstr(cur_val, "recovery") != NULL ||
		    strstr(cur_val, "bootloader") != NULL ||
		    strchr(cur_val, '\n') != NULL) {
			rs_strcopy(ov_out, "reboot,userrequested", ov_max);
			return true;
		}
		return false;
	}
	if (sprop && rs_sprop_lookup(sprop, sprop_len, pname, ov_out, ov_max)) {
		if (strcmp(cur_val, ov_out) != 0)
			return true;
	}
	if (strcmp(pname, "ro.serialno") == 0 ||
	    strcmp(pname, "ro.boot.serialno") == 0) {
		if (stealth_lookup_soc_serial(cur_uid(), ov_out, ov_max) &&
		    strcmp(cur_val, ov_out) != 0)
			return true;
	}
	return false;
}

static bool rs_rebuild_prop_area_trie(char *buf, size_t sz,
				      const char *sprop, size_t sprop_len,
				      const char *target_brand,
				      u32 *stack, char *ov_val, size_t ov_max)
{
	size_t data_sz = sz - RS_PROP_AREA_HDR_SZ;
	char *data = buf + RS_PROP_AREA_HDR_SZ;
	char *dst;
	int sp = 0, visited = 0;
	bool ok = true;

	dst = vzalloc(sz);
	if (!dst)
		return false;

	*(u32 *)(dst + 0) = RS_PROP_BT_SZ;
	*(u32 *)(dst + 4) = *(u32 *)(buf + 4);
	*(u32 *)(dst + 8) = RS_PROP_AREA_MAGIC;
	*(u32 *)(dst + 12) = RS_PROP_AREA_VERSION;

	stack[sp++] = 0;
	while (sp > 0 && visited < 8192) {
		u32 bt_off = stack[--sp];
		u32 prop_off, left_off, right_off, child_off;

		visited++;
		if ((bt_off & 3U) != 0 || (size_t)bt_off + RS_PROP_BT_SZ > data_sz)
			continue;

		prop_off  = *(u32 *)(data + bt_off + 4);
		left_off  = *(u32 *)(data + bt_off + 8);
		right_off = *(u32 *)(data + bt_off + 12);
		child_off = *(u32 *)(data + bt_off + 16);

		if (right_off && sp < 1024)
			stack[sp++] = right_off;
		if (child_off && sp < 1024)
			stack[sp++] = child_off;
		if (left_off && sp < 1024)
			stack[sp++] = left_off;

		if (prop_off == 0 || (prop_off & 3U) != 0 ||
		    (size_t)prop_off + RS_PROP_INFO_SZ + 2 > data_sz)
			continue;

		{
			const char *pi = data + prop_off;
			const char *pname = pi + RS_PROP_INFO_SZ;
			size_t max_nlen = data_sz - ((size_t)prop_off + RS_PROP_INFO_SZ);
			size_t nlen = strnlen(pname, max_nlen);
			const char *vptr = NULL;
			size_t vlen = 0;
			u32 serial_low = (*(const u32 *)pi) & 0x0000FFFEU;

			if (nlen == 0 || nlen >= max_nlen)
				continue;
			if (rs_k_is_hidden_prop(pname, target_brand))
				continue;
			if (!rs_read_cur_val(data, data_sz, prop_off, &vptr, &vlen))
				continue;

			if (rs_resolve_prop_override(pname, vptr, sprop, sprop_len, ov_val, ov_max)) {
				vptr = ov_val;
				vlen = strlen(ov_val);
			}

			if (!rs_pa_trie_add(dst, data_sz, pname, nlen, vptr, vlen, serial_low)) {
				ok = false;
				break;
			}
		}
	}

	if (ok)
		memcpy(buf, dst, sz);
	vfree(dst);
	return ok;
}

static bool rs_patch_prop_area_trie(char *buf, size_t sz,
				    const char *sprop, size_t sprop_len,
				    const char *target_brand, bool mask_usb)
{
	u32 magic, version;
	size_t data_sz;
	char *data;
	u32 *stack;
	char *ov_val;
	int sp = 0;
	int visited = 0;
	bool need_rebuild = false;
	bool need_mod = false;

	(void)mask_usb;
	if (sz < RS_PROP_AREA_HDR_SZ + RS_PROP_BT_SZ)
		return false;

	magic = *(u32 *)(buf + 8);
	version = *(u32 *)(buf + 12);
	if (magic != RS_PROP_AREA_MAGIC || version != RS_PROP_AREA_VERSION)
		return false;

	data = buf + RS_PROP_AREA_HDR_SZ;
	data_sz = sz - RS_PROP_AREA_HDR_SZ;

	stack = kmalloc(1024 * sizeof(u32), GFP_KERNEL);
	ov_val = kmalloc(512, GFP_KERNEL);
	if (!stack || !ov_val) {
		kfree(ov_val);
		kfree(stack);
		return false;
	}

	/* Pass 1: inspect whether any key must be removed or overridden */
	stack[sp++] = 0;
	while (sp > 0 && visited < 8192) {
		u32 bt_off = stack[--sp];
		u32 prop_off, left_off, right_off, child_off;

		visited++;
		if ((bt_off & 3U) != 0 || (size_t)bt_off + RS_PROP_BT_SZ > data_sz)
			continue;

		prop_off  = *(u32 *)(data + bt_off + 4);
		left_off  = *(u32 *)(data + bt_off + 8);
		right_off = *(u32 *)(data + bt_off + 12);
		child_off = *(u32 *)(data + bt_off + 16);

		if (right_off && sp < 1024)
			stack[sp++] = right_off;
		if (child_off && sp < 1024)
			stack[sp++] = child_off;
		if (left_off && sp < 1024)
			stack[sp++] = left_off;

		if (prop_off == 0 || (prop_off & 3U) != 0 ||
		    (size_t)prop_off + RS_PROP_INFO_SZ + 2 > data_sz)
			continue;

		{
			const char *pi = data + prop_off;
			const char *pname = pi + RS_PROP_INFO_SZ;
			size_t max_nlen = data_sz - ((size_t)prop_off + RS_PROP_INFO_SZ);
			size_t nlen = strnlen(pname, max_nlen);
			const char *vptr = NULL;
			size_t vlen = 0;

			if (nlen == 0 || nlen >= max_nlen)
				continue;

			if (rs_k_is_hidden_prop(pname, target_brand)) {
				need_rebuild = true;
				break;
			}
			if (!rs_read_cur_val(data, data_sz, prop_off, &vptr, &vlen))
				continue;
			if (rs_resolve_prop_override(pname, vptr, sprop, sprop_len, ov_val, 512)) {
				size_t new_len = strlen(ov_val);

				need_mod = true;
				if (vlen >= RS_PROP_VALUE_MAX || new_len >= RS_PROP_VALUE_MAX) {
					need_rebuild = true;
					break;
				}
			}
		}
	}

	if (need_rebuild) {
		bool rebuilt = rs_rebuild_prop_area_trie(buf, sz, sprop, sprop_len,
							 target_brand, stack, ov_val, 512);
		kfree(ov_val);
		kfree(stack);
		return rebuilt;
	}

	if (!need_mod) {
		kfree(ov_val);
		kfree(stack);
		return false;
	}

	/* Fast path: zero keys removed and all overrides are short->short in-place (0 holes) */
	sp = 0;
	visited = 0;
	stack[sp++] = 0;
	while (sp > 0 && visited < 8192) {
		u32 bt_off = stack[--sp];
		u32 prop_off, left_off, right_off, child_off;

		visited++;
		if ((bt_off & 3U) != 0 || (size_t)bt_off + RS_PROP_BT_SZ > data_sz)
			continue;

		prop_off  = *(u32 *)(data + bt_off + 4);
		left_off  = *(u32 *)(data + bt_off + 8);
		right_off = *(u32 *)(data + bt_off + 12);
		child_off = *(u32 *)(data + bt_off + 16);

		if (right_off && sp < 1024)
			stack[sp++] = right_off;
		if (child_off && sp < 1024)
			stack[sp++] = child_off;
		if (left_off && sp < 1024)
			stack[sp++] = left_off;

		if (prop_off == 0 || (prop_off & 3U) != 0 ||
		    (size_t)prop_off + RS_PROP_INFO_SZ + 2 > data_sz)
			continue;

		{
			const char *pi = data + prop_off;
			const char *pname = pi + RS_PROP_INFO_SZ;
			size_t max_nlen = data_sz - ((size_t)prop_off + RS_PROP_INFO_SZ);
			size_t nlen = strnlen(pname, max_nlen);
			const char *vptr = NULL;
			size_t vlen = 0;

			if (nlen == 0 || nlen >= max_nlen)
				continue;
			if (!rs_read_cur_val(data, data_sz, prop_off, &vptr, &vlen))
				continue;
			if (rs_resolve_prop_override(pname, vptr, sprop, sprop_len, ov_val, 512))
				rs_write_prop_info_val(buf, data_sz, prop_off, ov_val);
		}
	}

	kfree(ov_val);
	kfree(stack);
	return true;
}

static char *rs_read_sprop_file(const char *sprop_path, size_t *out_len)
{
	struct file *sf;
	loff_t sz;
	char *buf;
	ssize_t r;
#if LINUX_VERSION_CODE >= KERNEL_VERSION(4, 14, 0)
	loff_t rpos = 0;
#endif

	*out_len = 0;
	if (!sprop_path || sprop_path[0] != '/')
		return NULL;
	sf = filp_open(sprop_path, O_RDONLY, 0);
	if (IS_ERR(sf))
		return NULL;
	sz = i_size_read(file_inode(sf));
	if (sz <= 0 || sz > 65536) {
		filp_close(sf, NULL);
		return NULL;
	}
	buf = vmalloc((size_t)sz + 1);
	if (!buf) {
		filp_close(sf, NULL);
		return NULL;
	}
#if LINUX_VERSION_CODE >= KERNEL_VERSION(4, 14, 0)
	r = kernel_read(sf, buf, (size_t)sz, &rpos);
#else
	r = kernel_read(sf, 0, buf, (unsigned long)sz);
#endif
	filp_close(sf, NULL);
	if (r <= 0) {
		vfree(buf);
		return NULL;
	}
	buf[r] = '\0';
	*out_len = (size_t)r;
	return buf;
}

static void rs_extract_brand_lower(const char *sprop, size_t sprop_len,
				   char *out, size_t out_len)
{
	char raw[48];
	size_t i;

	out[0] = '\0';
	if (!sprop || sprop_len == 0 || out_len < 2)
		return;
	if (!rs_sprop_lookup(sprop, sprop_len, "ro.product.brand", raw, sizeof(raw)))
		return;
	for (i = 0; raw[i] && i + 1 < out_len; i++) {
		char c = raw[i];
		out[i] = (c >= 'A' && c <= 'Z') ? (char)(c + 32) : c;
	}
	out[i] = '\0';
}

static bool rs_is_buildprop_dentry(const struct dentry *d)
{
	const struct dentry *parent;
	if (!d || !d->d_name.name)
		return false;
	parent = d->d_parent;
	if (d->d_name.len == 12 && memcmp(d->d_name.name, "default.prop", 12) == 0) {
		if (!parent || parent == d || (d->d_sb && parent == d->d_sb->s_root))
			return true;
		return false;
	}
	if (d->d_name.len == 10 && memcmp(d->d_name.name, "build.prop", 10) == 0 &&
	    parent && parent->d_name.name) {
		if ((parent->d_name.len == 6 && memcmp(parent->d_name.name, "system", 6) == 0) ||
		    (parent->d_name.len == 6 && memcmp(parent->d_name.name, "vendor", 6) == 0) ||
		    (parent->d_name.len == 7 && memcmp(parent->d_name.name, "product", 7) == 0) ||
		    (parent->d_name.len == 10 && memcmp(parent->d_name.name, "system_ext", 10) == 0) ||
		    (parent->d_name.len == 3 && memcmp(parent->d_name.name, "odm", 3) == 0))
			return true;
	}
	return false;
}

static struct file *rs_wrap_buildprop_shadow(struct file *orig, const char *sprop_path)
{
	struct file *nf;
	char *buf;
	size_t sz = 0;
	ssize_t w;
#if LINUX_VERSION_CODE >= KERNEL_VERSION(4, 14, 0)
	loff_t wpos = 0;
#endif

	buf = rs_read_sprop_file(sprop_path, &sz);
	if (!buf || sz == 0)
		return orig;

	nf = shmem_kernel_file_setup("build.prop", (loff_t)sz, 0);
	if (IS_ERR(nf)) {
		vfree(buf);
		return orig;
	}

#if LINUX_VERSION_CODE >= KERNEL_VERSION(4, 14, 0)
	w = kernel_write(nf, buf, sz, &wpos);
#else
	w = kernel_write(nf, buf, sz, 0);
#endif
	vfree(buf);
	if (w != (ssize_t)sz) {
		fput(nf);
		return orig;
	}

	file_inode(nf)->i_uid = GLOBAL_ROOT_UID;
	file_inode(nf)->i_gid = GLOBAL_ROOT_GID;
	file_inode(nf)->i_mode = S_IFREG | 0644;
	nf->f_pos = 0;
	nf->f_mode = (nf->f_mode & ~FMODE_WRITE) | FMODE_READ | FMODE_LSEEK | FMODE_PREAD;
	nf->f_flags = (nf->f_flags & ~O_ACCMODE) | O_RDONLY;
	fput(orig);
	return nf;
}

struct file *rom_stealth_maybe_wrap_prop_file(struct file *orig)
{
	struct dentry *d, *parent;
	loff_t sz;
	char *buf;
	char *sprop_buf = NULL;
	size_t sprop_len = 0;
	char spath[128] = {0};
	char target_brand[32] = {0};
	char dname[96];
	struct file *nf;
	ssize_t r, w;
	bool modified;
	u32 uid;
#if LINUX_VERSION_CODE >= KERNEL_VERSION(4, 14, 0)
	loff_t rpos = 0, wpos = 0;
#endif

	if (!orig || IS_ERR(orig))
		return orig;
	uid = cur_uid();
	if (cur_appid() < 10000U)
		return orig;

	d = orig->f_path.dentry;
	if (!d || !d->d_name.name)
		return orig;

	/* 1. Kernel-level build.prop shmem shadow: defeats raw svc #0 openat bypassing libc/Java */
	if (rs_is_buildprop_dentry(d)) {
		if (stealth_lookup_sprop_path(uid, spath, sizeof(spath)))
			return rs_wrap_buildprop_shadow(orig, spath);
		return orig;
	}

	/* 2. Universal /dev/__properties__/star shmem shadow: defeats raw svc #0 mmap of build_prop/default_prop/system_prop */
	parent = d->d_parent;
	if (!parent || !parent->d_name.name || parent->d_name.len != 14 ||
	    memcmp(parent->d_name.name, "__properties__", 14) != 0)
		return orig;

	if ((d->d_name.len == 17 && memcmp(d->d_name.name, "properties_serial", 17) == 0) ||
	    (d->d_name.len == 13 && memcmp(d->d_name.name, "property_info", 13) == 0))
		return orig;

	sz = i_size_read(file_inode(orig));
	if (sz < 4096 || sz > 262144)
		return orig;

	buf = vmalloc((size_t)sz);
	if (!buf)
		return orig;

#if LINUX_VERSION_CODE >= KERNEL_VERSION(4, 14, 0)
	r = kernel_read(orig, buf, (size_t)sz, &rpos);
#else
	r = kernel_read(orig, 0, buf, (unsigned long)sz);
#endif
	if (r != (ssize_t)sz) {
		vfree(buf);
		return orig;
	}

	if (stealth_lookup_sprop_path(uid, spath, sizeof(spath))) {
		sprop_buf = rs_read_sprop_file(spath, &sprop_len);
		if (sprop_buf)
			rs_extract_brand_lower(sprop_buf, sprop_len, target_brand, sizeof(target_brand));
	}

	modified = rs_patch_prop_area_trie(buf, (size_t)sz, sprop_buf, sprop_len, target_brand,
					   rom_stealth_is_hide_dev_current() || sprop_buf != NULL);
	if (sprop_buf)
		vfree(sprop_buf);

	/* Zero-overhead pass-through when this prop_area has no matching USB/ROM/profile keys */
	if (!modified) {
		vfree(buf);
		return orig;
	}

	if (!g_rs_props_dev && file_inode(orig) && file_inode(orig)->i_sb)
		g_rs_props_dev = file_inode(orig)->i_sb->s_dev;
	rs_strcopy(dname, d->d_name.name, sizeof(dname));
	nf = shmem_kernel_file_setup(dname, sz, 0);
	if (IS_ERR(nf)) {
		vfree(buf);
		return orig;
	}

#if LINUX_VERSION_CODE >= KERNEL_VERSION(4, 14, 0)
	w = kernel_write(nf, buf, (size_t)sz, &wpos);
#else
	w = kernel_write(nf, buf, (size_t)sz, 0);
#endif
	vfree(buf);
	if (w != (ssize_t)sz) {
		fput(nf);
		return orig;
	}

	file_inode(nf)->i_uid = GLOBAL_ROOT_UID;
	file_inode(nf)->i_gid = GLOBAL_ROOT_GID;
	file_inode(nf)->i_mode = S_IFREG | 0444;
	nf->f_pos = 0;
	nf->f_mode = (nf->f_mode & ~FMODE_WRITE) | FMODE_READ | FMODE_LSEEK | FMODE_PREAD;
	nf->f_flags = (nf->f_flags & ~O_ACCMODE) | O_RDONLY;
	fput(orig);
	return nf;
}

static const char *rs_strip_sdcard_prefix(const char *path, bool *is_root)
{
	static const char * const prefixes[] = {
		"/sdcard",
		"/mnt/sdcard",
		"/storage/emulated/0",
		"/storage/self/primary",
		"/mnt/user/0/primary",
		"/data/media/0",
	};
	size_t i;

	*is_root = false;
	for (i = 0; i < ARRAY_SIZE(prefixes); i++) {
		size_t plen = strlen(prefixes[i]);
		if (strncmp(path, prefixes[i], plen) == 0) {
			const char *p = path + plen;
			if (*p == '\0') {
				*is_root = true;
				return "";
			}
			if (*p == '/') {
				while (*p == '/')
					p++;
				if (*p == '\0') {
					*is_root = true;
					return "";
				}
				return p;
			}
		}
	}
	return NULL;
}

static bool rs_has_dotdot_component(const char *rel)
{
	const char *p = rel;
	while (*p) {
		if (p[0] == '.' && p[1] == '.' && (p[2] == '\0' || p[2] == '/'))
			return true;
		while (*p && *p != '/')
			p++;
		while (*p == '/')
			p++;
	}
	return false;
}

static bool rs_is_allowed_isolated_sdcard_rel(const char *rel)
{
	if (!rel || rs_has_dotdot_component(rel))
		return false;
	if (strcmp(rel, "Android") == 0)
		return true;
	if (strncmp(rel, "Android/data", 12) == 0 && (rel[12] == '\0' || rel[12] == '/'))
		return true;
	if (strncmp(rel, "Android/obb", 11) == 0 && (rel[11] == '\0' || rel[11] == '/'))
		return true;
	if (strncmp(rel, "Android/media", 13) == 0 && (rel[13] == '\0' || rel[13] == '/'))
		return true;
	return false;
}

static bool rs_ends_with(const char *str, const char *suffix)
{
	size_t slen, suflen;
	if (!str || !suffix)
		return false;
	slen = strlen(str);
	suflen = strlen(suffix);
	if (slen < suflen)
		return false;
	return memcmp(str + (slen - suflen), suffix, suflen) == 0;
}

static bool rs_is_hw_fingerprint_kpath(const char *buf)
{
	if (strcmp(buf, "/proc/partitions") == 0 ||
	    strcmp(buf, "/proc/bus/input/devices") == 0 ||
	    strcmp(buf, "/sys/class/power_supply/battery/charge_full") == 0 ||
	    strcmp(buf, "/sys/class/power_supply/battery/cycle_count") == 0 ||
	    strcmp(buf, "/sys/class/power_supply/bms/charge_full") == 0 ||
	    strcmp(buf, "/sys/class/power_supply/bms/cycle_count") == 0)
		return true;

	if (strncmp(buf, "/sys/block/", 11) == 0 ||
	    strncmp(buf, "/sys/class/mmc_host/", 20) == 0 ||
	    strncmp(buf, "/sys/devices/platform/soc/", 26) == 0) {
		if (rs_ends_with(buf, "/cid") ||
		    rs_ends_with(buf, "/serial") ||
		    rs_ends_with(buf, "/manfid") ||
		    rs_ends_with(buf, "/oemid") ||
		    rs_ends_with(buf, "/unique_number") ||
		    rs_ends_with(buf, "/string_descriptors/serial_number"))
			return true;
	}

	if (strncmp(buf, "/sys/devices/system/cpu/", 24) == 0) {
		if (rs_ends_with(buf, "/regs/identification/midr_el1") ||
		    rs_ends_with(buf, "/regs/identification/revidr_el1"))
			return true;
	}

	return false;
}

static const char *rs_oem_marker_group(const char *path)
{
	if (!path || path[0] != '/')
		return NULL;
	if (strcmp(path, "/system/framework/com.samsung.device.jar") == 0 ||
	    strcmp(path, "/system/lib/libsamsungvad.so") == 0)
		return "samsung";
	if (strcmp(path, "/system/framework/oppo-framework.jar") == 0 ||
	    strcmp(path, "/system/framework/oplus-framework.jar") == 0 ||
	    strcmp(path, "/system/lib/liboppographic.so") == 0 ||
	    strcmp(path, "/system/lib/lib_oplus_security.so") == 0)
		return "oplus";
	if (strcmp(path, "/system/framework/miuisystem.jar") == 0 ||
	    strcmp(path, "/system/framework/miui-framework.jar") == 0 ||
	    strcmp(path, "/system/lib/miui_security.so") == 0 ||
	    strcmp(path, "/system/lib/libmiui_security.so") == 0)
		return "xiaomi";
	if (strcmp(path, "/system/framework/vivo-framework.jar") == 0 ||
	    strcmp(path, "/system/lib/libvivo_runtime.so") == 0)
		return "vivo";
	if (strcmp(path, "/system/framework/com.motorola.frameworks.core.addon.jar") == 0 ||
	    strcmp(path, "/system/lib/motorola.hardware.vibrator@1.0.so") == 0)
		return "motorola";
	if (strcmp(path, "/system/framework/hwframework.jar") == 0 ||
	    strcmp(path, "/system/lib/libmedia_jni.huawei.so") == 0)
		return "huawei";
	return NULL;
}

static bool rs_brand_matches_oem_group(const char *brand, const char *group)
{
	if (!brand || !brand[0] || !group)
		return false;
	if (strcmp(group, "samsung") == 0)
		return strcmp(brand, "samsung") == 0;
	if (strcmp(group, "oplus") == 0)
		return strcmp(brand, "oppo") == 0 ||
		       strcmp(brand, "realme") == 0 ||
		       strcmp(brand, "oneplus") == 0;
	if (strcmp(group, "xiaomi") == 0)
		return strcmp(brand, "xiaomi") == 0 ||
		       strcmp(brand, "redmi") == 0 ||
		       strcmp(brand, "poco") == 0;
	if (strcmp(group, "vivo") == 0)
		return strcmp(brand, "vivo") == 0 ||
		       strcmp(brand, "iqoo") == 0;
	if (strcmp(group, "motorola") == 0)
		return strcmp(brand, "motorola") == 0 ||
		       strcmp(brand, "moto") == 0;
	if (strcmp(group, "huawei") == 0)
		return strcmp(brand, "huawei") == 0 ||
		       strcmp(brand, "honor") == 0;
	return false;
}

static bool rs_lookup_uid_brand(u32 uid, char *out, size_t len)
{
	unsigned long flags;
	int i;
	bool found = false;

	if (!out || len == 0 || (uid % 100000U) < 10000U)
		return false;
	out[0] = '\0';
	spin_lock_irqsave(&stealth_lock, flags);
	for (i = 0; i < MAX_STEALTH_UIDS; i++) {
		if (g_uid_map[i].used && g_uid_map[i].uid == uid && g_uid_map[i].brand[0]) {
			rs_strcopy(out, g_uid_map[i].brand, len);
			found = true;
			break;
		}
	}
	spin_unlock_irqrestore(&stealth_lock, flags);
	return found;
}

static int rs_check_kpath_internal(const char *buf, bool is_open, int open_flags)
{
	const char *rel;
	const char *oem_grp;
	char tgt_brand[24];
	bool is_root = false;

	if (!buf || !buf[0] || cur_appid() < 10000U)
		return 0;

	oem_grp = rs_oem_marker_group(buf);
	if (oem_grp && rs_lookup_uid_brand(cur_uid(), tgt_brand, sizeof(tgt_brand))) {
		if (!rs_brand_matches_oem_group(tgt_brand, oem_grp))
			return -ENOENT;
	}

	if (strncmp(buf, "/data/adb", 9) == 0 ||
	    strncmp(buf, "/data/misc/stealth_profiles", 27) == 0 ||
	    strncmp(buf, "/system/addon.d", 15) == 0 ||
	    strcmp(buf, "/proc/stealth_uid_map") == 0 ||
	    strcmp(buf, "/dev/socket/adbd") == 0 ||
	    strncmp(buf, "/dev/usb-ffs", 12) == 0 ||
	    strcmp(buf, "/vendor/etc/selinux/vendor_sepolicy.cil") == 0 ||
	    strcmp(buf, "/vendor/etc/selinux/vendor_file_contexts") == 0 ||
	    strcmp(buf, "/sbin/su") == 0 ||
	    strcmp(buf, "/system/bin/su") == 0 ||
	    strcmp(buf, "/system/xbin/su") == 0 ||
	    strcmp(buf, "/data/local/xbin/su") == 0 ||
	    strcmp(buf, "/data/local/bin/su") == 0 ||
	    strcmp(buf, "/data/local/su") == 0 ||
	    strcmp(buf, "/system/sd/xbin/su") == 0 ||
	    strcmp(buf, "/system/bin/failsafe/su") == 0 ||
	    strcmp(buf, "/su/bin/su") == 0 ||
	    strcmp(buf, "/vendor/bin/su") == 0 ||
	    strcmp(buf, "/odm/bin/su") == 0 ||
	    strcmp(buf, "/system/app/Superuser.apk") == 0 ||
	    strncmp(buf, "/system/app/SuperSU", 19) == 0 ||
	    strcmp(buf, "/sbin/.magisk") == 0 ||
	    strcmp(buf, "/data/magisk.apk") == 0 ||
	    strcmp(buf, "/system/bin/ksud") == 0 ||
	    strncmp(buf, "/system/bin/.ext", 16) == 0 ||
	    strncmp(buf, "/system/usr/we-need-root", 24) == 0 ||
	    strcmp(buf, "/system/xbin/mu") == 0 ||
	    strncmp(buf, "/su/su.d", 8) == 0 ||
	    strncmp(buf, "/data/data/de.robv.android.xposed.installer", 43) == 0 ||
	    strstr(buf, "BstSharedFolder") != NULL ||
	    strstr(buf, "ratel_container") != NULL ||
	    strstr(buf, "ratelConfig.properties") != NULL ||
	    strcmp(buf, "/system/bin/sys_cfg_sync") == 0 ||
	    strcmp(buf, "/system/bin/sys_cfg_ctl") == 0 ||
	    strcmp(buf, "/system/bin/sys_fs_ctl") == 0 ||
	    strcmp(buf, "/system/etc/init/init.sys_cfg.rc") == 0 ||
	    strncmp(buf, "/sbin/.magisk", 13) == 0 ||
	    strncmp(buf, "/sbin/magisk", 12) == 0 ||
	    strncmp(buf, "/debug_ramdisk", 14) == 0 ||
	    strncmp(buf, "/dev/magisk", 11) == 0 ||
	    strncmp(buf, "/dev/ksu", 8) == 0 ||
	    strncmp(buf, "/data/local/tmp/frida", 21) == 0 ||
	    strncmp(buf, "/data/local/tmp/re.frida", 24) == 0 ||
	    strncmp(buf, "/data/local/tmp/magisk", 22) == 0 ||
	    strncmp(buf, "/data/local/tmp/ksu", 19) == 0 ||
	    strcmp(buf, "/data/local/tmp/su") == 0 ||
	    strcmp(buf, "/data/local/tmp/lp_utils") == 0 ||
	    strcmp(buf, "/data/local/tmp/minicap.so") == 0 ||
	    strncmp(buf, "/data/misc/edxp", 15) == 0 ||
	    strncmp(buf, "/data/system/taichi", 19) == 0 ||
	    strncmp(buf, "/data/system/thanos", 19) == 0 ||
	    strcmp(buf, "/cache/recovery/xposed.zip") == 0 ||
	    strcmp(buf, "/system/xposed.prop") == 0 ||
	    strcmp(buf, "/system/framework/XposedBridge.jar") == 0 ||
	    strcmp(buf, "/system/framework/edxp.jar") == 0 ||
	    strcmp(buf, "/sys/fs/selinux/ss/sidtab_hash_stats") == 0)
		return -ENOENT;

	if (stealth_is_enrolled_uid(cur_uid()) && rs_is_hw_fingerprint_kpath(buf))
		return -ENOENT;

	rel = rs_strip_sdcard_prefix(buf, &is_root);
	if (rel) {
		if (!is_root &&
		    ((strncmp(rel, "StealthBackups", 14) == 0 && (rel[14] == '\0' || rel[14] == '/')) ||
		     (strncmp(rel, "KuySpoof", 8) == 0 && (rel[8] == '\0' || rel[8] == '/'))))
			return -ENOENT;

		/* Public storage isolation: defeats MANAGE_EXTERNAL_STORAGE & direct /sdcard scans */
		if (rom_stealth_is_iso_storage_current()) {
			if (is_root) {
				if (is_open && (open_flags & O_DIRECTORY))
					return -EACCES;
				return 0;
			}
			if (!rs_is_allowed_isolated_sdcard_rel(rel))
				return -ENOENT;
		}
	}
	return 0;
}

static int rs_check_path_internal(const char __user *filename, bool is_open, int open_flags)
{
	char buf[256];
	long n;

	if (!filename || cur_appid() < 10000U)
		return 0;
	n = strncpy_from_user(buf, filename, sizeof(buf) - 1);
	if (n <= 0)
		return 0;
	buf[sizeof(buf) - 1] = 0;
	return rs_check_kpath_internal(buf, is_open, open_flags);
}

bool rom_stealth_is_blocked_name(const char __user *filename)
{
	return rs_check_path_internal(filename, false, 0) != 0;
}

bool rom_stealth_is_blocked_kpath(const char *path)
{
	return rs_check_kpath_internal(path, false, 0) != 0;
}

int rom_stealth_check_open_path(const char __user *filename, int flags)
{
	return rs_check_path_internal(filename, true, flags);
}

bool rom_stealth_is_matching_oem_kpath(const char *path)
{
	const char *oem_grp;
	char tgt_brand[24];

	if (!path || cur_appid() < 10000U)
		return false;
	oem_grp = rs_oem_marker_group(path);
	if (!oem_grp)
		return false;
	if (!rs_lookup_uid_brand(cur_uid(), tgt_brand, sizeof(tgt_brand)))
		return strcmp(oem_grp, "xiaomi") == 0;
	return rs_brand_matches_oem_group(tgt_brand, oem_grp);
}

bool rom_stealth_is_matching_oem_name(const char __user *filename)
{
	char buf[256];
	long n;

	if (!filename || cur_appid() < 10000U)
		return false;
	n = strncpy_from_user(buf, filename, sizeof(buf) - 1);
	if (n <= 0)
		return false;
	buf[sizeof(buf) - 1] = 0;
	return rom_stealth_is_matching_oem_kpath(buf);
}

void rom_stealth_fill_oem_kstat(struct kstat *stat)
{
	if (!stat)
		return;
	memset(stat, 0, sizeof(*stat));
	stat->ino = 0x50401UL;
	stat->mode = S_IFREG | 0644;
	stat->nlink = 1;
	stat->uid = GLOBAL_ROOT_UID;
	stat->gid = GLOBAL_ROOT_GID;
	stat->size = 65536;
	stat->blksize = 4096;
	stat->blocks = 128;
	stat->atime.tv_sec = 1609459200;
	stat->mtime.tv_sec = 1609459200;
	stat->ctime.tv_sec = 1609459200;
}

struct file *rom_stealth_open_oem_marker_file(const char *path)
{
	struct file *nf;
	struct inode *ni;

	if (!path || !rom_stealth_is_matching_oem_kpath(path))
		return ERR_PTR(-ENOENT);

	nf = shmem_kernel_file_setup(path, 64, 0);
	if (IS_ERR(nf))
		return ERR_PTR(-ENOENT);
	{
		static const unsigned char empty_zip[22] = {
			0x50, 0x4b, 0x05, 0x06, 0, 0, 0, 0, 0, 0, 0, 0,
			0, 0, 0, 0, 0, 0, 0, 0, 0, 0
		};
		size_t plen = strlen(path);
		if (plen > 4 && strcmp(path + plen - 4, ".jar") == 0) {
#if LINUX_VERSION_CODE >= KERNEL_VERSION(4, 14, 0)
			loff_t wpos = 0;
			kernel_write(nf, empty_zip, sizeof(empty_zip), &wpos);
#else
			kernel_write(nf, (const char *)empty_zip, sizeof(empty_zip), 0);
#endif
		}
	}

	ni = file_inode(nf);
	if (ni) {
		ni->i_uid = GLOBAL_ROOT_UID;
		ni->i_gid = GLOBAL_ROOT_GID;
		ni->i_mode = S_IFREG | 0444;
	}
	nf->f_flags = O_RDONLY;
	nf->f_mode &= ~FMODE_WRITE;
	return nf;
}

static bool rs_is_data_or_storage_kpath(const char *path)
{
	if (!path || path[0] != '/')
		return false;
	if (strcmp(path, "/data") == 0 || strncmp(path, "/data/", 6) == 0 ||
	    strcmp(path, "/sdcard") == 0 || strncmp(path, "/sdcard/", 8) == 0 ||
	    strcmp(path, "/storage") == 0 || strncmp(path, "/storage/", 9) == 0 ||
	    strcmp(path, "/mnt/sdcard") == 0 || strncmp(path, "/mnt/sdcard/", 12) == 0 ||
	    strncmp(path, "/mnt/user/", 10) == 0)
		return true;
	return false;
}

static void rs_adjust_statfs_kpath(const char *path, struct kstatfs *st)
{
	u32 uid = cur_uid();
	u32 storage_gb = 0;
	char bid[48] = {0};
	bool enrolled = false;
	unsigned long flags;
	u32 h1 = 2166136261U, h2 = 0x9e3779b9U;
	u64 orig_blocks, target_blocks, free_bp, avail_bp, step, new_bfree, new_bavail;
	int i;

	if (!path || !st || cur_appid() < 10000U || st->f_bsize <= 0 || st->f_blocks == 0)
		return;
	if (!rs_is_data_or_storage_kpath(path))
		return;

	spin_lock_irqsave(&stealth_lock, flags);
	for (i = 0; i < MAX_STEALTH_UIDS; i++) {
		if (g_uid_map[i].used && g_uid_map[i].uid == uid) {
			enrolled = true;
			storage_gb = g_uid_map[i].storage_gb;
			rs_strcopy(bid, g_uid_map[i].boot_id, sizeof(bid));
			break;
		}
	}
	spin_unlock_irqrestore(&stealth_lock, flags);

	if (!enrolled)
		return;

	for (i = 0; bid[i]; i++) {
		h1 = (h1 ^ (unsigned char)bid[i]) * 16777619U;
		h2 = (h2 ^ ((unsigned char)bid[i] + (u32)i)) * 0x5bd1e995U;
	}
	if (!bid[0]) {
		h1 ^= uid;
		h2 ^= (uid * 2654435761U);
	}

	/* Perturb filesystem UUID / f_fsid per profile so StatFs/statvfs cannot link profiles */
	st->f_fsid.val[0] ^= (int)(h1 | 1U);
	st->f_fsid.val[1] ^= (int)(h2 | 1U);

	orig_blocks = st->f_blocks;
	if (orig_blocks >= 10000ULL) {
		step = div64_u64(orig_blocks, 10000ULL);
		free_bp = div64_u64(st->f_bfree, step);
		avail_bp = div64_u64(st->f_bavail, step);
	} else {
		free_bp = div64_u64(st->f_bfree * 10000ULL, orig_blocks);
		avail_bp = div64_u64(st->f_bavail * 10000ULL, orig_blocks);
	}
	if (free_bp > 10000ULL)
		free_bp = 10000ULL;
	if (avail_bp > free_bp)
		avail_bp = free_bp;

	if (storage_gb >= 16U && storage_gb <= 1024U) {
		u64 usable_mb = ((u64)storage_gb * 870ULL); /* ~85% usable userdata partition */
		u32 jit_mb = h1 & 0x3FFU; /* 0..1023 MB */
		s64 delta_mb = (s64)jit_mb - 512;
		u64 target_bytes;
		s64 bp_delta = (s64)((h2 >> 8) % 801U) - 400; /* +/- 4% per-profile free ratio */
		u64 gap_bp = free_bp - avail_bp;

		if ((s64)usable_mb + delta_mb > 4096)
			usable_mb = (u64)((s64)usable_mb + delta_mb);
		target_bytes = usable_mb * 1024ULL * 1024ULL;
		target_blocks = div64_u64(target_bytes, (u64)st->f_bsize);
		if (target_blocks < 10000ULL)
			target_blocks = 10000ULL;

		if ((s64)free_bp + bp_delta < 1200)
			free_bp = 1200;
		else if ((s64)free_bp + bp_delta > 9200)
			free_bp = 9200;
		else
			free_bp = (u64)((s64)free_bp + bp_delta);
		avail_bp = (free_bp > gap_bp) ? (free_bp - gap_bp) : free_bp;

		st->f_blocks = target_blocks;
		new_bfree = div64_u64(target_blocks, 10000ULL) * free_bp;
		new_bavail = div64_u64(target_blocks, 10000ULL) * avail_bp;
		if (new_bfree > target_blocks)
			new_bfree = target_blocks;
		if (new_bavail > new_bfree)
			new_bavail = new_bfree;
		st->f_bfree = new_bfree;
		st->f_bavail = new_bavail;
	} else if (orig_blocks >= 10000ULL) {
		/* Stock mode: keep host partition class, jitter free/avail slightly per profile */
		s64 bp_delta = (s64)((h2 >> 8) % 301U) - 150; /* +/- 1.5% */
		u64 gap_bp = free_bp - avail_bp;
		if ((s64)free_bp + bp_delta < 500)
			free_bp = 500;
		else if ((s64)free_bp + bp_delta > 9500)
			free_bp = 9500;
		else
			free_bp = (u64)((s64)free_bp + bp_delta);
		avail_bp = (free_bp > gap_bp) ? (free_bp - gap_bp) : free_bp;
		new_bfree = div64_u64(orig_blocks, 10000ULL) * free_bp;
		new_bavail = div64_u64(orig_blocks, 10000ULL) * avail_bp;
		if (new_bfree > orig_blocks)
			new_bfree = orig_blocks;
		if (new_bavail > new_bfree)
			new_bavail = new_bfree;
		st->f_bfree = new_bfree;
		st->f_bavail = new_bavail;
	}
}

void rom_stealth_adjust_statfs(const char __user *pathname, struct kstatfs *st)
{
	char buf[256];
	long n;

	if (!pathname || !st || cur_appid() < 10000U)
		return;
	n = strncpy_from_user(buf, pathname, sizeof(buf) - 1);
	if (n <= 0)
		return;
	buf[sizeof(buf) - 1] = 0;
	rs_adjust_statfs_kpath(buf, st);
}

bool stealth_is_enrolled_uid(u32 uid)
{
	unsigned long flags;
	int i;
	bool found = false;
	if ((uid % 100000U) < 10000U)
		return false;
	spin_lock_irqsave(&stealth_lock, flags);
	uid = rs_resolve_uid_locked(uid);
	for (i = 0; i < MAX_STEALTH_UIDS; i++) {
		if (g_uid_map[i].used && g_uid_map[i].uid == uid) {
			found = true;
			break;
		}
	}
	spin_unlock_irqrestore(&stealth_lock, flags);
	return found;
}

bool stealth_lookup_hw(u32 uid, char *out, size_t len)
{
	unsigned long flags;
	int i;
	bool found = false;
	spin_lock_irqsave(&stealth_lock, flags);
	uid = rs_resolve_uid_locked(uid);
	for (i = 0; i < MAX_STEALTH_UIDS; i++) {
		if (g_uid_map[i].used && g_uid_map[i].uid == uid && g_uid_map[i].hw[0]) {
			rs_strcopy(out, g_uid_map[i].hw, len);
			found = true;
			break;
		}
	}
	spin_unlock_irqrestore(&stealth_lock, flags);
	return found;
}

bool stealth_lookup_soc_serial(u32 uid, char *out, size_t len)
{
	unsigned long flags;
	int i;
	bool found = false;
	spin_lock_irqsave(&stealth_lock, flags);
	uid = rs_resolve_uid_locked(uid);
	for (i = 0; i < MAX_STEALTH_UIDS; i++) {
		if (g_uid_map[i].used && g_uid_map[i].uid == uid && g_uid_map[i].soc_serial[0]) {
			rs_strcopy(out, g_uid_map[i].soc_serial, len);
			found = true;
			break;
		}
	}
	spin_unlock_irqrestore(&stealth_lock, flags);
	return found;
}

bool stealth_lookup_boot_id(u32 uid, char *out, size_t len)
{
	unsigned long flags;
	int i;
	bool found = false;
	spin_lock_irqsave(&stealth_lock, flags);
	uid = rs_resolve_uid_locked(uid);
	for (i = 0; i < MAX_STEALTH_UIDS; i++) {
		if (g_uid_map[i].used && g_uid_map[i].uid == uid && g_uid_map[i].boot_id[0]) {
			rs_strcopy(out, g_uid_map[i].boot_id, len);
			found = true;
			break;
		}
	}
	spin_unlock_irqrestore(&stealth_lock, flags);
	return found;
}

static int rs_hex_nib(char c)
{
	if (c >= '0' && c <= '9')
		return c - '0';
	if (c >= 'a' && c <= 'f')
		return c - 'a' + 10;
	if (c >= 'A' && c <= 'F')
		return c - 'A' + 10;
	return -1;
}

bool stealth_lookup_net_mac(u32 uid, const char *dev_name, unsigned char out_mac[6])
{
	char bid[48];
	int i;

	if (!dev_name || !out_mac || (uid % 100000U) < 10000U)
		return false;
	if (strcmp(dev_name, "wlan0") != 0 && strcmp(dev_name, "eth0") != 0)
		return false;
	if (!stealth_lookup_boot_id(uid, bid, sizeof(bid)) || strlen(bid) < 12)
		return false;
	for (i = 0; i < 6; i++) {
		int hi = rs_hex_nib(bid[i * 2]);
		int lo = rs_hex_nib(bid[i * 2 + 1]);
		if (hi < 0 || lo < 0)
			return false;
		out_mac[i] = (unsigned char)((hi << 4) | lo);
	}
	out_mac[0] = (out_mac[0] & 0xFC) | 0x02;
	return true;
}


/*
 * Per-UID deterministic bijective inode transform for enrolled multi-profile apps.
 * Closes cross-profile hardware inode fingerprinting (e.g. Tokopedia libbd-install
 * JNIUtils.getInInfos / device_inode_list) while preserving stat == fstat == readdir
 * == /proc/self/maps consistency and leaving non-enrolled apps 100% untouched.
 */
u64 rom_stealth_adjust_inode(struct super_block *sb, u64 ino)
{
	u32 uid, appid, salt = 0, mask;
	int i;
	unsigned long flags;
	const char *p;

	if (!sb || ino == 0)
		return ino;
	appid = cur_appid();
	if (appid < 10000U)
		return ino;

	/* Only persistent real filesystems (ext4, f2fs, sdcardfs, overlayfs) */
	if (sb->s_magic != 0xEF53UL &&       /* EXT4_SUPER_MAGIC */
	    sb->s_magic != 0xF2F52010UL &&   /* F2FS_SUPER_MAGIC */
	    sb->s_magic != 0x5dca2df5UL &&   /* SDCARDFS_SUPER_MAGIC */
	    sb->s_magic != 0x794c7630UL)     /* OVERLAYFS_SUPER_MAGIC */
		return ino;

	uid = cur_uid();
	spin_lock_irqsave(&stealth_lock, flags);
	for (i = 0; i < MAX_STEALTH_UIDS; i++) {
		if (g_uid_map[i].used && g_uid_map[i].uid == uid) {
			salt = 0x811c9dc5U;
			for (p = g_uid_map[i].soc_serial; *p; p++)
				salt = (salt ^ (u8)*p) * 16777619U;
			for (p = g_uid_map[i].boot_id; *p; p++)
				salt = (salt ^ (u8)*p) * 16777619U;
			break;
		}
	}
	spin_unlock_irqrestore(&stealth_lock, flags);

	if (!salt)
		return ino;

	/* 19-bit shifted mask within [8..26] -> strictly < 2^27, safe for 32-bit d_ino,
	 * never produces 0, and is a 1-to-1 bijection (ino ^ mask) across all syscalls. */
	mask = ((salt & 0x7FFFFU) | 0x10001U) << 8;
	return ino ^ (u64)mask;
}
EXPORT_SYMBOL(rom_stealth_adjust_inode);

/*
 * Deterministic per-UID eMMC/SD 128-bit CID for enrolled multi-profile apps.
 * Isolates /sys/class/block/mmcblkX/device/cid (probed by Grab libpsec.so).
 */
bool rom_stealth_get_mmc_cid(u32 uid, u32 out_cid[4])
{
	u32 h0 = 0, h1 = 0, h2 = 0, h3 = 0;
	int i;
	unsigned long flags;
	const char *p;

	if (!out_cid || (uid % 100000U) < 10000U)
		return false;

	spin_lock_irqsave(&stealth_lock, flags);
	for (i = 0; i < MAX_STEALTH_UIDS; i++) {
		if (g_uid_map[i].used && g_uid_map[i].uid == uid) {
			h0 = 0x811c9dc5U;
			h1 = 0x9e3779b9U;
			h2 = 0x85ebca6bU;
			h3 = 0xc2b2ae35U;
			for (p = g_uid_map[i].soc_serial; *p; p++) {
				h0 = (h0 ^ (u8)*p) * 16777619U;
				h1 = (h1 ^ (u8)*p) * 2246822519U;
			}
			for (p = g_uid_map[i].boot_id; *p; p++) {
				h2 = (h2 ^ (u8)*p) * 16777619U;
				h3 = (h3 ^ (u8)*p) * 3266489917U;
			}
			break;
		}
	}
	spin_unlock_irqrestore(&stealth_lock, flags);

	if (!h0)
		return false;

	/* Realistic Samsung/SK-Hynix/Micron eMMC MID (0x15/0x90/0x13) + valid PSN/MDT */
	{
		static const u8 mids[3] = { 0x15, 0x90, 0x13 };
		u8 mid = mids[h0 % 3];
		out_cid[0] = ((u32)mid << 24) | (0x0100U << 8) | ((h0 >> 8) & 0xFFU);
		out_cid[1] = 0x44483644U ^ ((h1 & 0x0F0F0F0FU) << 0);
		out_cid[2] = h2;
		out_cid[3] = (h3 & 0xFFFFFF00U) | 0x01U;
	}
	return true;
}
EXPORT_SYMBOL(rom_stealth_get_mmc_cid);


static u64 g_global_uptime_off;

bool stealth_lookup_uptime_off(u32 uid, u64 *out)
{
	unsigned long flags;
	int i;
	bool found = false;
	spin_lock_irqsave(&stealth_lock, flags);
	uid = rs_resolve_uid_locked(uid);
	for (i = 0; i < MAX_STEALTH_UIDS; i++) {
		if (g_uid_map[i].used && g_uid_map[i].uid == uid && g_uid_map[i].uptime_off > 0) {
			*out = g_uid_map[i].uptime_off;
			found = true;
			break;
		}
	}
	if (!found && g_global_uptime_off > 0) {
		*out = g_global_uptime_off;
		found = true;
	}
	spin_unlock_irqrestore(&stealth_lock, flags);
	return found;
}

bool stealth_lookup_ram_mb(u32 uid, u32 *out)
{
	unsigned long flags;
	int i;
	bool found = false;
	spin_lock_irqsave(&stealth_lock, flags);
	uid = rs_resolve_uid_locked(uid);
	for (i = 0; i < MAX_STEALTH_UIDS; i++) {
		if (g_uid_map[i].used && g_uid_map[i].uid == uid && g_uid_map[i].ram_mb > 0) {
			*out = g_uid_map[i].ram_mb;
			found = true;
			break;
		}
	}
	spin_unlock_irqrestore(&stealth_lock, flags);
	return found;
}

bool stealth_lookup_storage_gb(u32 uid, u32 *out)
{
	unsigned long flags;
	int i;
	bool found = false;
	if (!out)
		return false;
	spin_lock_irqsave(&stealth_lock, flags);
	uid = rs_resolve_uid_locked(uid);
	for (i = 0; i < MAX_STEALTH_UIDS; i++) {
		if (g_uid_map[i].used && g_uid_map[i].uid == uid && g_uid_map[i].storage_gb > 0) {
			*out = g_uid_map[i].storage_gb;
			found = true;
			break;
		}
	}
	spin_unlock_irqrestore(&stealth_lock, flags);
	return found;
}

bool stealth_lookup_sprop_path(u32 uid, char *out, size_t len)
{
	unsigned long flags;
	int i;
	bool found = false;
	if (!out || len == 0)
		return false;
	spin_lock_irqsave(&stealth_lock, flags);
	uid = rs_resolve_uid_locked(uid);
	for (i = 0; i < MAX_STEALTH_UIDS; i++) {
		if (g_uid_map[i].used && g_uid_map[i].uid == uid && g_uid_map[i].sprop_path[0]) {
			rs_strcopy(out, g_uid_map[i].sprop_path, len);
			found = true;
			break;
		}
	}
	spin_unlock_irqrestore(&stealth_lock, flags);
	return found;
}

long rom_stealth_get_sprop_prctl(unsigned long ubuf, unsigned long ulen)
{
	u32 uid = cur_uid();
	char spath[128];
	size_t slen;

	if (cur_appid() < 10000U || !ubuf || ulen < 16 || ulen > 4096)
		return -EINVAL;
	if (!stealth_lookup_sprop_path(uid, spath, sizeof(spath)))
		return -EINVAL;
	slen = strlen(spath);
	if (slen + 1 > ulen)
		return -ENAMETOOLONG;
	if (copy_to_user((void __user *)ubuf, spath, slen + 1))
		return -EFAULT;
	return (long)slen;
}

static long rs_read_uid_file_prctl(const char *suffix, unsigned long ubuf, unsigned long ulen)
{
	char spath[128];
	char fpath[160];
	char *slash;
	char *data;
	size_t dlen = 0;

	if (cur_appid() < 10000U || !ubuf || ulen < 16 || ulen > 65536)
		return -EINVAL;
	if (!stealth_lookup_sprop_path(cur_uid(), spath, sizeof(spath)))
		return -EINVAL;
	if (!suffix) {
		rs_strcopy(fpath, spath, sizeof(fpath));
	} else {
		rs_strcopy(fpath, spath, sizeof(fpath));
		slash = strrchr(fpath, '/');
		if (!slash || (size_t)(slash - fpath) + strlen(suffix) + 1 >= sizeof(fpath))
			return -EINVAL;
		rs_strcopy(slash, suffix, sizeof(fpath) - (size_t)(slash - fpath));
	}
	data = rs_read_sprop_file(fpath, &dlen);
	if (!data || dlen == 0) {
		if (data)
			vfree(data);
		return -ENOENT;
	}
	if (dlen + 1 > ulen) {
		vfree(data);
		return -ENAMETOOLONG;
	}
	if (copy_to_user((void __user *)ubuf, data, dlen + 1)) {
		vfree(data);
		return -EFAULT;
	}
	vfree(data);
	return (long)dlen;
}

long rom_stealth_get_sprop_data_prctl(unsigned long ubuf, unsigned long ulen)
{
	return rs_read_uid_file_prctl(NULL, ubuf, ulen);
}

long rom_stealth_get_conf_data_prctl(unsigned long ubuf, unsigned long ulen)
{
	return rs_read_uid_file_prctl("/.stealth_profile.conf", ubuf, ulen);
}

int __weak rom_stealth_boottime_hook_present = 0;

u64 rom_stealth_get_boottime_off_for_clock(int which_clock)
{
	u32 uid;
	u64 off = 0;

	if (which_clock != CLOCK_BOOTTIME
#ifdef CLOCK_BOOTTIME_ALARM
	    && which_clock != CLOCK_BOOTTIME_ALARM
#endif
	)
		return 0;
	if (cur_appid() < 10000U)
		return 0;
	uid = cur_uid();
	if (!stealth_lookup_uptime_off(uid, &off))
		return 0;
	return off;
}

long rom_stealth_get_uptime_off_prctl(unsigned long uout, unsigned long uflags)
{
	u32 uid = cur_uid();
	u64 off = 0;

	if (!uout)
		return -EINVAL;
	if (cur_appid() >= 10000U)
		(void)stealth_lookup_uptime_off(uid, &off);
	if (copy_to_user((void __user *)uout, &off, sizeof(off)))
		return -EFAULT;
	if (uflags) {
		u32 flags = rom_stealth_boottime_hook_present ? 1U : 0U;
		if (copy_to_user((void __user *)uflags, &flags, sizeof(flags)))
			return -EFAULT;
	}
	return 0;
}

static bool rs_has_dirty_token(const char *s)
{
	static const char * const bad[] = {
		"dirty", "lineage", "nad", "nusantara", "crdroid", "evolution",
		"derp", "custom", "ksu", "bakasu", "finasu", "sukisu", "apatch", "magisk",
		"labubu", "serverhive", "unofficial", "eng", "+",
	};
	size_t i;
	if (!s)
		return false;
	for (i = 0; i < ARRAY_SIZE(bad); i++) {
		if (strstr(s, bad[i]) != NULL)
			return true;
	}
	return false;
}

void rom_stealth_sanitize_uts_release(const char *orig, char *out, size_t len)
{
	char base[32] = {0};
	size_t bi = 0;
	const char *p = orig;
	const char *gki;

	if (!out || len == 0)
		return;
	if (p) {
		while (*p && bi + 1 < sizeof(base) && ((*p >= '0' && *p <= '9') || *p == '.'))
			base[bi++] = *p++;
	}
	if (bi == 0) {
		snprintf(base, sizeof(base), "%u.%u.%u",
			 (LINUX_VERSION_CODE >> 16) & 0xFF,
			 (LINUX_VERSION_CODE >> 8) & 0xFF,
			 LINUX_VERSION_CODE & 0xFF);
	}
	if (orig && !rs_has_dirty_token(orig)) {
		rs_strcopy(out, orig, len);
		return;
	}
	/* Preserve clean GKI tag (e.g. -android13-5) when present, otherwise use -perf */
	gki = orig ? strstr(orig, "-android") : NULL;
	if (gki) {
		char tag[24] = {0};
		size_t ti = 0;
		int dashes = 0;
		while (gki[ti] && ti + 1 < sizeof(tag)) {
			if (gki[ti] == '-') {
				dashes++;
				if (dashes > 2)
					break;
			}
			tag[ti] = gki[ti];
			ti++;
		}
		snprintf(out, len, "%s%s", base, tag);
	} else {
		snprintf(out, len, "%s-perf", base);
	}
}

void rom_stealth_sanitize_uts_version(const char *orig, char *out, size_t len)
{
	const char *smp;
	if (!out || len == 0)
		return;
	if (orig) {
		smp = strstr(orig, "SMP");
		if (smp) {
			snprintf(out, len, "#1 %s", smp);
			return;
		}
	}
	rs_strcopy(out, "#1 SMP PREEMPT", len);
}

void rom_stealth_format_proc_version(const char *sysname, const char *release,
				     const char *version, char *out, size_t len)
{
	char clean_rel[65];
	char clean_ver[65];
	const char *compiler;

	if (!out || len == 0)
		return;
	rom_stealth_sanitize_uts_release(release, clean_rel, sizeof(clean_rel));
	rom_stealth_sanitize_uts_version(version, clean_ver, sizeof(clean_ver));
#if LINUX_VERSION_CODE >= KERNEL_VERSION(5, 10, 0)
	compiler = "Android clang version 14.0.6";
#elif LINUX_VERSION_CODE >= KERNEL_VERSION(4, 14, 0)
	compiler = "Android clang version 10.0.7";
#else
	compiler = "gcc version 4.9.x 20150123 (prerelease) (GCC)";
#endif
	snprintf(out, len, "%s version %s (android-build@abfarm) (%s) %s\n",
		 (sysname && sysname[0]) ? sysname : "Linux",
		 clean_rel, compiler, clean_ver);
}

static ssize_t stealth_uid_map_write(struct file *file, const char __user *ubuf, size_t count, loff_t *ppos)
{
	char kbuf[384];
	u32 uid = 0, ram_mb = 0, storage_gb = 0;
	u64 up = 0;
	char hw[96] = {0}, serial[32] = {0}, bid[48] = {0}, spath[128] = {0}, brand[24] = {0};
	unsigned long flags;
	int i, slot = -1;

	if (cur_uid() != 0 && cur_uid() != 1000)
		return -EACCES;
	if (count == 0 || count >= sizeof(kbuf))
		return -EINVAL;
	if (copy_from_user(kbuf, ubuf, count))
		return -EFAULT;
	kbuf[count] = 0;

	if (strncmp(kbuf, "clear", 5) == 0) {
		spin_lock_irqsave(&stealth_lock, flags);
		memset(g_uid_map, 0, sizeof(g_uid_map));
		memset(g_iso_map, 0, sizeof(g_iso_map));
		spin_unlock_irqrestore(&stealth_lock, flags);
		return count;
	}
	if (strncmp(kbuf, "iso:", 4) == 0) {
		char *p = kbuf + 4;
		char *t1 = strsep(&p, ":\n\r ");
		char *t2 = strsep(&p, ":\n\r ");
		u32 iso_u = 0, own_u = 0;
		if (!t1 || !t2 || kstrtou32(t1, 10, &iso_u) != 0 ||
		    kstrtou32(t2, 10, &own_u) != 0 ||
		    (iso_u % 100000U) < 90000U || (own_u % 100000U) < 10000U)
			return -EINVAL;
		spin_lock_irqsave(&stealth_lock, flags);
		for (i = 0; i < MAX_ISO_UIDS; i++) {
			if (g_iso_map[i].used && g_iso_map[i].iso_uid == iso_u) {
				slot = i;
				break;
			}
			if (!g_iso_map[i].used && slot < 0)
				slot = i;
		}
		if (slot >= 0) {
			g_iso_map[slot].used = true;
			g_iso_map[slot].iso_uid = iso_u;
			g_iso_map[slot].owner_uid = own_u;
		}
		spin_unlock_irqrestore(&stealth_lock, flags);
		return count;
	}
	if (strncmp(kbuf, "iso_del:", 8) == 0) {
		u32 iso_u = 0;
		char *p = kbuf + 8;
		char *t1 = strsep(&p, ":\n\r ");
		if (!t1 || kstrtou32(t1, 10, &iso_u) != 0)
			return -EINVAL;
		spin_lock_irqsave(&stealth_lock, flags);
		for (i = 0; i < MAX_ISO_UIDS; i++) {
			if (g_iso_map[i].used && g_iso_map[i].iso_uid == iso_u) {
				g_iso_map[i].used = false;
				g_iso_map[i].iso_uid = 0;
				g_iso_map[i].owner_uid = 0;
			}
		}
		spin_unlock_irqrestore(&stealth_lock, flags);
		return count;
	}
	if (strncmp(kbuf, "global_uptime:", 14) == 0) {
		u64 gu = 0;
		char *p = kbuf + 14;
		size_t plen = strlen(p);
		while (plen > 0 && (p[plen - 1] == '\n' || p[plen - 1] == '\r' || p[plen - 1] == ' '))
			p[--plen] = '\0';
		if (plen == 0 || kstrtou64(p, 10, &gu) != 0)
			return -EINVAL;
		if (gu > 315360000ULL)
			gu = 315360000ULL;
		spin_lock_irqsave(&stealth_lock, flags);
		g_global_uptime_off = gu;
		spin_unlock_irqrestore(&stealth_lock, flags);
		return count;
	}
	if (strncmp(kbuf, "hide_dev:", 9) == 0 ||
	    strncmp(kbuf, "hide_al:", 8) == 0 ||
	    strncmp(kbuf, "strict_al:", 10) == 0 ||
	    strncmp(kbuf, "iso_storage:", 12) == 0 ||
	    strncmp(kbuf, "hidden_pkgs:", 12) == 0) {
		u32 tmp[MAX_HIDDEN_PKGS];
		int max_c = MAX_HIDE_ENROLLED;
		int cnt = 0;
		char *p = strchr(kbuf, ':') + 1;
		char *tok;
		if (strncmp(kbuf, "hidden_pkgs:", 12) == 0)
			max_c = MAX_HIDDEN_PKGS;
		while ((tok = strsep(&p, ", \t\r\n")) != NULL && cnt < max_c) {
			u32 v = 0;
			if (*tok && kstrtou32(tok, 10, &v) == 0 && v >= 10000U)
				tmp[cnt++] = v;
		}
		spin_lock_irqsave(&stealth_lock, flags);
		if (strncmp(kbuf, "hide_dev:", 9) == 0) {
			for (i = 0; i < cnt; i++) g_hide_dev_uids[i] = tmp[i];
			g_hide_dev_cnt = cnt;
		} else if (strncmp(kbuf, "hide_al:", 8) == 0) {
			for (i = 0; i < cnt; i++) g_hide_al_uids[i] = tmp[i];
			g_hide_al_cnt = cnt;
		} else if (strncmp(kbuf, "strict_al:", 10) == 0) {
			for (i = 0; i < cnt; i++) g_strict_al_uids[i] = tmp[i];
			g_strict_al_cnt = cnt;
		} else if (strncmp(kbuf, "iso_storage:", 12) == 0) {
			for (i = 0; i < cnt; i++) g_iso_storage_uids[i] = tmp[i];
			g_iso_storage_cnt = cnt;
		} else {
			for (i = 0; i < cnt; i++) g_hidden_appids[i] = tmp[i];
			g_hidden_appid_cnt = cnt;
		}
		spin_unlock_irqrestore(&stealth_lock, flags);
		return count;
	}

	{
		char *p = kbuf;
		char *tok;
		size_t klen = strlen(kbuf);
		while (klen > 0 && (kbuf[klen - 1] == '\n' || kbuf[klen - 1] == '\r'))
			kbuf[--klen] = '\0';

		tok = strsep(&p, "|");
		if (!tok || !*tok || kstrtou32(tok, 10, &uid) != 0 || uid < 10000)
			return -EINVAL;
		tok = strsep(&p, "|");
		if (tok && *tok) {
			rs_strcopy(hw, tok, sizeof(hw));
			for (i = 0; hw[i]; i++) {
				if (hw[i] == '_')
					hw[i] = ' ';
			}
		}
		tok = strsep(&p, "|");
		if (tok && *tok)
			rs_strcopy(serial, tok, sizeof(serial));
		tok = strsep(&p, "|");
		if (tok && *tok)
			rs_strcopy(bid, tok, sizeof(bid));
		tok = strsep(&p, "|");
		if (tok && *tok)
			(void)kstrtou64(tok, 10, &up);
		tok = strsep(&p, "|");
		if (tok && *tok)
			(void)kstrtou32(tok, 10, &ram_mb);
		tok = strsep(&p, "|");
		if (tok && *tok == '/')
			rs_strcopy(spath, tok, sizeof(spath));
		tok = strsep(&p, "|");
		if (tok && *tok)
			(void)kstrtou32(tok, 10, &storage_gb);
		tok = strsep(&p, "|");
		if (tok && *tok) {
			rs_strcopy(brand, tok, sizeof(brand));
			for (i = 0; brand[i]; i++) {
				if (brand[i] >= 'A' && brand[i] <= 'Z')
					brand[i] = (char)(brand[i] - 'A' + 'a');
			}
		}
	}

	spin_lock_irqsave(&stealth_lock, flags);
	for (i = 0; i < MAX_STEALTH_UIDS; i++) {
		if (g_uid_map[i].used && g_uid_map[i].uid == uid) {
			slot = i;
			break;
		}
		if (!g_uid_map[i].used && slot < 0)
			slot = i;
	}
	if (slot >= 0) {
		g_uid_map[slot].used = true;
		g_uid_map[slot].uid = uid;
		rs_strcopy(g_uid_map[slot].hw, hw, sizeof(g_uid_map[slot].hw));
		rs_strcopy(g_uid_map[slot].soc_serial, serial, sizeof(g_uid_map[slot].soc_serial));
		rs_strcopy(g_uid_map[slot].boot_id, bid, sizeof(g_uid_map[slot].boot_id));
		g_uid_map[slot].uptime_off = up;
		g_uid_map[slot].ram_mb = ram_mb;
		rs_strcopy(g_uid_map[slot].sprop_path, spath, sizeof(g_uid_map[slot].sprop_path));
		g_uid_map[slot].storage_gb = storage_gb;
		rs_strcopy(g_uid_map[slot].brand, brand, sizeof(g_uid_map[slot].brand));
	}
	spin_unlock_irqrestore(&stealth_lock, flags);
	return count;
}

static int stealth_uid_map_show(struct seq_file *m, void *v)
{
	unsigned long flags;
	int i;
	if (cur_uid() != 0 && cur_uid() != 1000)
		return -EACCES;
	spin_lock_irqsave(&stealth_lock, flags);
	if (g_global_uptime_off > 0)
		seq_printf(m, "global_uptime:%llu\n", g_global_uptime_off);
	for (i = 0; i < MAX_STEALTH_UIDS; i++) {
		if (g_uid_map[i].used) {
			seq_printf(m, "%u|%s|%s|%s|%llu|%u|%s|%u\n",
				   g_uid_map[i].uid, g_uid_map[i].hw,
				   g_uid_map[i].soc_serial, g_uid_map[i].boot_id,
				   g_uid_map[i].uptime_off, g_uid_map[i].ram_mb,
				   g_uid_map[i].sprop_path, g_uid_map[i].storage_gb);
		}
	}
	spin_unlock_irqrestore(&stealth_lock, flags);
	return 0;
}

static int stealth_uid_map_open(struct inode *inode, struct file *file)
{
	return single_open(file, stealth_uid_map_show, NULL);
}

#if LINUX_VERSION_CODE >= KERNEL_VERSION(5, 6, 0)
static const struct proc_ops stealth_uid_map_fops = {
	.proc_open = stealth_uid_map_open,
	.proc_read = seq_read,
	.proc_write = stealth_uid_map_write,
	.proc_lseek = seq_lseek,
	.proc_release = single_release,
};
#else
static const struct file_operations stealth_uid_map_fops = {
	.owner = THIS_MODULE,
	.open = stealth_uid_map_open,
	.read = seq_read,
	.write = stealth_uid_map_write,
	.llseek = seq_lseek,
	.release = single_release,
};
#endif

static int __init rom_stealth_init(void)
{
	struct proc_dir_entry *pde;

	pde = proc_create("stealth_uid_map", 0660, NULL, &stealth_uid_map_fops);
	if (pde)
		proc_set_user(pde, KUIDT_INIT(0), KGIDT_INIT(1000));
	return 0;
}
fs_initcall(rom_stealth_init);

/* === ROM Stealth v39.3: raw SVC #0 syscall hardening === */

void rom_stealth_adjust_sysinfo(struct sysinfo *info)
{
	u32 uid;
	u64 uoff = 0;
	u32 ram_mb = 0;

	if (!info || cur_appid() < 10000U)
		return;
	uid = cur_uid();
	if (stealth_lookup_uptime_off(uid, &uoff))
		info->uptime += uoff;
	if (stealth_lookup_ram_mb(uid, &ram_mb) && ram_mb >= 512 && info->totalram > 0) {
		unsigned long target_pages = ((unsigned long)ram_mb) << (20 - PAGE_SHIFT);
		unsigned long orig_total = info->totalram;

		info->totalram = target_pages;
		info->freeram = (unsigned long)(((u64)info->freeram * target_pages) / orig_total);
	}
}

static void rs_lower_copy(char *dst, size_t dst_sz, const char *src, size_t src_len)
{
	size_t i, n;

	if (!dst || dst_sz == 0)
		return;
	n = src_len < (dst_sz - 1) ? src_len : (dst_sz - 1);
	for (i = 0; i < n; i++) {
		char c = src[i];
		if (c == '\0')
			break;
		dst[i] = (c >= 'A' && c <= 'Z') ? (char)(c + 32) : c;
	}
	dst[i] = '\0';
}

bool rom_stealth_is_hidden_unix_name(const char *name, int len)
{
	char tmp[128];

	if (!name || len <= 0 || cur_appid() < 10000U)
		return false;
	rs_lower_copy(tmp, sizeof(tmp), name, (size_t)len);
	if (strstr(tmp, "adbd") ||
	    strstr(tmp, "magisk") ||
	    strstr(tmp, "kernelsu") ||
	    strstr(tmp, "bakasu") ||
	    strstr(tmp, "finasu") ||
	    strstr(tmp, "folkzygisk") ||
	    strstr(tmp, "susfs") ||
	    strstr(tmp, "frida") ||
	    strstr(tmp, "linjector") ||
	    strstr(tmp, "xposed") ||
	    strstr(tmp, "lsposed") ||
	    strstr(tmp, "zygisk") ||
	    strstr(tmp, "shamiko") ||
	    strstr(tmp, "sys_cfg") ||
	    strstr(tmp, "stealth"))
		return true;
	return false;
}

bool rom_stealth_is_hidden_tcp_port(u16 srcp, u16 destp)
{
	if (cur_appid() < 10000U)
		return false;
	if (srcp == 5555 || destp == 5555 ||
	    srcp == 5037 || destp == 5037 ||
	    srcp == 27042 || destp == 27042 ||
	    srcp == 27043 || destp == 27043 ||
	    srcp == 27047 || destp == 27047)
		return true;
	return false;
}

bool rom_stealth_is_suspicious_selinux_label(const char *buf, size_t len)
{
	char tmp[128];

	if (!buf || len == 0 || cur_appid() < 10000U)
		return false;
	rs_lower_copy(tmp, sizeof(tmp), buf, len);
	if (strstr(tmp, "sys_cfg_sync") ||
	    strstr(tmp, "stealth") ||
	    strstr(tmp, "ksu") ||
	    strstr(tmp, "magisk") ||
	    strstr(tmp, "bakasu") ||
	    strstr(tmp, "finasu") ||
	    strstr(tmp, "folkzygisk") ||
	    strstr(tmp, "susfs") ||
	    strstr(tmp, "adb_data"))
		return true;
	return false;
}

ssize_t rom_stealth_sanitize_selinux_xattr(char *kvalue, ssize_t len, size_t buf_size)
{
	static const char clean_label[] = "u:object_r:system_file:s0";
	size_t clean_len = sizeof(clean_label); /* includes NUL terminator (26 bytes) */

	if (!kvalue || len <= 0 || cur_appid() < 10000U)
		return len;
	if (!rom_stealth_is_suspicious_selinux_label(kvalue, (size_t)len))
		return len;
	if (buf_size > 0 && buf_size < clean_len)
		return -ERANGE;
	memcpy(kvalue, clean_label, clean_len);
	return (ssize_t)clean_len;
}

ssize_t rom_stealth_sanitize_proc_attr(const char *attr_name, char *buf, ssize_t len)
{
	char tmp[128];

	if (!attr_name || !buf || len <= 0 || cur_appid() < 10000U)
		return len;
	if (strcmp(attr_name, "prev") != 0 && strcmp(attr_name, "current") != 0)
		return len;
	rs_lower_copy(tmp, sizeof(tmp), buf, (size_t)len);
	if (strstr(tmp, "ksu") ||
	    strstr(tmp, "magisk") ||
	    strstr(tmp, "bakasu") ||
	    strstr(tmp, "finasu") ||
	    strstr(tmp, "folkzygisk") ||
	    strstr(tmp, "sys_cfg_sync") ||
	    strstr(tmp, ":su:")) {
		if (strcmp(attr_name, "prev") == 0)
			return 0;
		{
			static const char fallback[] = "u:r:untrusted_app:s0";
			size_t flen = sizeof(fallback);
			if ((size_t)len >= flen) {
				memcpy(buf, fallback, flen);
				return (ssize_t)flen;
			}
		}
	}
	return len;
}
