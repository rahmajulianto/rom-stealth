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
#include <linux/dcache.h>
#include <linux/file.h>
#include <linux/vmalloc.h>
#include <linux/shmem_fs.h>
#include <linux/rom_stealth.h>

#define MAX_STEALTH_UIDS 128
#define MAX_HIDDEN_PKGS 256
#define MAX_HIDE_ENROLLED 128

#define RS_PRCTL_SET_HIDE_DEV     1
#define RS_PRCTL_SET_HIDE_APPLIST 2
#define RS_PRCTL_SET_HIDDEN_PKGS  3

struct stealth_uid_entry {
	bool used;
	u32 uid;
	char hw[96];
	char soc_serial[32];
	char boot_id[48];
	u64 uptime_off;
	u32 ram_mb;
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

static DEFINE_SPINLOCK(stealth_lock);
static struct stealth_uid_entry g_uid_map[MAX_STEALTH_UIDS];
static u32 g_hide_dev_uids[MAX_HIDE_ENROLLED];
static int g_hide_dev_cnt = 0;
static u32 g_hide_al_uids[MAX_HIDE_ENROLLED];
static int g_hide_al_cnt = 0;
static u32 g_hidden_appids[MAX_HIDDEN_PKGS];
static int g_hidden_appid_cnt = 0;

static u32 cur_uid(void)
{
	return from_kuid(&init_user_ns, current_uid());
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
	u32 uid = cur_uid();
	unsigned long flags;
	bool res;
	if (uid < 10000)
		return false;
	spin_lock_irqsave(&stealth_lock, flags);
	res = uid_in_list(uid, g_hide_dev_uids, g_hide_dev_cnt);
	spin_unlock_irqrestore(&stealth_lock, flags);
	return res;
}

bool rom_stealth_is_hide_applist_current(void)
{
	u32 uid = cur_uid();
	unsigned long flags;
	bool res;
	if (uid < 10000)
		return false;
	spin_lock_irqsave(&stealth_lock, flags);
	res = uid_in_list(uid, g_hide_al_uids, g_hide_al_cnt);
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

	if (cmd == RS_PRCTL_SET_HIDE_DEV || cmd == RS_PRCTL_SET_HIDE_APPLIST) {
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
		} else {
			for (i = 0; i < (int)cnt; i++) g_hide_al_uids[i] = tmp[i];
			g_hide_al_cnt = (int)cnt;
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
	if (!inode || cur_uid() < 10000)
		return false;
	if (!rom_stealth_is_hide_applist_current())
		return false;
	ino_appid = from_kuid(&init_user_ns, inode->i_uid) % 100000U;
	if (ino_appid >= 10000 && ino_appid != (cur_uid() % 100000U))
		return rom_stealth_is_hidden_pkg_appid(ino_appid);
	if (ino_appid < 10000U && rs_is_hidden_sdcard_dir_inode(inode))
		return true;
	return false;
}

bool rom_stealth_is_hidden_dirent(struct file *dir_file, const char *name, int namlen)
{
	u32 uid = cur_uid();
	if (uid < 10000 || !name || namlen <= 0)
		return false;
	if (namlen == 15 && memcmp(name, "stealth_uid_map", 15) == 0)
		return true;
	if (namlen == 3 && memcmp(name, "adb", 3) == 0 && dir_file &&
	    dir_file->f_path.dentry && dir_file->f_path.dentry->d_name.len == 4 &&
	    memcmp(dir_file->f_path.dentry->d_name.name, "data", 4) == 0)
		return true;
	if (namlen == 2 && memcmp(name, "su", 2) == 0)
		return true;
	return false;
}

bool rom_stealth_is_hidden_map_file(struct file *file)
{
	struct dentry *d, *parent;
	int depth;
	bool hit = false;
	if (!file || cur_uid() < 10000)
		return false;
	rcu_read_lock();
	d = file->f_path.dentry;
	if (d && d->d_name.name) {
		if (strnstr(d->d_name.name, "frida", d->d_name.len) ||
		    strnstr(d->d_name.name, "lsposed", d->d_name.len) ||
		    strnstr(d->d_name.name, "magisk", d->d_name.len) ||
		    strnstr(d->d_name.name, "stealth_prop", d->d_name.len)) {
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

static void rs_patch_prop_area_usb(char *buf, size_t sz)
{
	static const char * const keys[] = {
		"persist.sys.usb.config",
		"sys.usb.config",
		"sys.usb.state",
	};
	size_t off, k;

	/* prop_area header is 128 bytes; prop_info is 4B serial + 92B value + name[] (96B) */
	if (sz < 512)
		return;
	for (off = 128 + 96; off + 24 < sz; off += 4) {
		for (k = 0; k < ARRAY_SIZE(keys); k++) {
			size_t klen = strlen(keys[k]);
			if (off + klen + 1 > sz)
				continue;
			if (memcmp(buf + off, keys[k], klen + 1) == 0) {
				size_t pi_off = off - 96;
				u32 serial = *(u32 *)(buf + pi_off);
				u32 vlen = serial >> 24;
				char *val = buf + pi_off + 4;
				if (vlen < 92 && val[vlen] == '\0' && strstr(val, "adb") != NULL) {
					memset(val, 0, 92);
					memcpy(val, "mtp", 4);
					*(u32 *)(buf + pi_off) = (3U << 24) | (serial & 0x00FFFFFFU);
				}
			}
		}
	}
}

struct file *rom_stealth_maybe_wrap_prop_file(struct file *orig)
{
	struct dentry *d, *parent;
	loff_t sz;
	char *buf;
	struct file *nf;
	ssize_t r, w;
#if LINUX_VERSION_CODE >= KERNEL_VERSION(4, 14, 0)
	loff_t rpos = 0, wpos = 0;
#endif

	if (!orig || IS_ERR(orig) || cur_uid() < 10000U)
		return orig;

	d = orig->f_path.dentry;
	if (!d || !d->d_name.name || d->d_name.len != 25 ||
	    memcmp(d->d_name.name, "u:object_r:system_prop:s0", 25) != 0)
		return orig;

	parent = d->d_parent;
	if (!parent || !parent->d_name.name || parent->d_name.len != 14 ||
	    memcmp(parent->d_name.name, "__properties__", 14) != 0)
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

	rs_patch_prop_area_usb(buf, (size_t)sz);

	nf = shmem_kernel_file_setup("u:object_r:system_prop:s0", sz, 0);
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

bool rom_stealth_is_blocked_name(const char __user *filename)
{
	char buf[64];
	long n;
	if (!filename || cur_uid() < 10000)
		return false;
	n = strncpy_from_user(buf, filename, sizeof(buf) - 1);
	if (n <= 0)
		return false;
	buf[sizeof(buf) - 1] = 0;
	if (strncmp(buf, "/data/adb", 9) == 0 ||
	    strncmp(buf, "/system/addon.d", 15) == 0 ||
	    strcmp(buf, "/proc/stealth_uid_map") == 0 ||
	    strcmp(buf, "/dev/socket/adbd") == 0 ||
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
	    strcmp(buf, "/system/app/Superuser.apk") == 0)
		return true;
	return false;
}

bool stealth_lookup_hw(u32 uid, char *out, size_t len)
{
	unsigned long flags;
	int i;
	bool found = false;
	spin_lock_irqsave(&stealth_lock, flags);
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

bool stealth_lookup_uptime_off(u32 uid, u64 *out)
{
	unsigned long flags;
	int i;
	bool found = false;
	spin_lock_irqsave(&stealth_lock, flags);
	for (i = 0; i < MAX_STEALTH_UIDS; i++) {
		if (g_uid_map[i].used && g_uid_map[i].uid == uid && g_uid_map[i].uptime_off > 0) {
			*out = g_uid_map[i].uptime_off;
			found = true;
			break;
		}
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

static ssize_t stealth_uid_map_write(struct file *file, const char __user *ubuf, size_t count, loff_t *ppos)
{
	char kbuf[256];
	u32 uid = 0, ram_mb = 0;
	u64 up = 0;
	char hw[96] = {0}, serial[32] = {0}, bid[48] = {0};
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
		spin_unlock_irqrestore(&stealth_lock, flags);
		return count;
	}
	if (strncmp(kbuf, "hide_dev:", 9) == 0 ||
	    strncmp(kbuf, "hide_al:", 8) == 0 ||
	    strncmp(kbuf, "hidden_pkgs:", 12) == 0) {
		u32 tmp[MAX_HIDDEN_PKGS];
		int max_c = MAX_HIDE_ENROLLED;
		int cnt = 0;
		char *p = strchr(kbuf, ':') + 1;
		char *tok;
		if (kbuf[0] == 'h' && kbuf[4] == 'e')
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
	for (i = 0; i < MAX_STEALTH_UIDS; i++) {
		if (g_uid_map[i].used) {
			seq_printf(m, "%u|%s|%s|%s|%llu|%u\n",
				   g_uid_map[i].uid, g_uid_map[i].hw,
				   g_uid_map[i].soc_serial, g_uid_map[i].boot_id,
				   g_uid_map[i].uptime_off, g_uid_map[i].ram_mb);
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
	proc_create("stealth_uid_map", 0600, NULL, &stealth_uid_map_fops);
	return 0;
}
fs_initcall(rom_stealth_init);
