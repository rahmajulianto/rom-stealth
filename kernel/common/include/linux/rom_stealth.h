#ifndef _LINUX_ROM_STEALTH_H
#define _LINUX_ROM_STEALTH_H

#include <linux/types.h>
#include <linux/fs.h>
#include <linux/cred.h>
#include <linux/uidgid.h>
#include <linux/statfs.h>

long rom_stealth_dev_prctl(unsigned long cmd, unsigned long arg);
long rom_stealth_get_sprop_prctl(unsigned long ubuf, unsigned long ulen);
long rom_stealth_get_sprop_data_prctl(unsigned long ubuf, unsigned long ulen);
long rom_stealth_get_conf_data_prctl(unsigned long ubuf, unsigned long ulen);
long rom_stealth_get_uptime_off_prctl(unsigned long uout, unsigned long uflags);
u64 rom_stealth_get_boottime_off_for_clock(int which_clock);
extern int rom_stealth_boottime_hook_present;
bool rom_stealth_is_hide_dev_current(void);
bool rom_stealth_is_hide_applist_current(void);
bool rom_stealth_is_strict_applist_current(void);
bool rom_stealth_is_iso_storage_current(void);
bool rom_stealth_is_hidden_pkg_appid(u32 appid);
bool rom_stealth_is_hidden_app_inode(struct inode *inode);
bool rom_stealth_is_hidden_dirent(struct file *dir_file, const char *name, int namlen);
bool rom_stealth_is_hidden_map_file(struct file *file);
bool rom_stealth_is_blocked_name(const char __user *filename);
bool rom_stealth_is_blocked_kpath(const char *path);
int rom_stealth_check_open_path(const char __user *filename, int flags);
bool rom_stealth_is_matching_oem_name(const char __user *filename);
bool rom_stealth_is_matching_oem_kpath(const char *path);
void rom_stealth_fill_oem_kstat(struct kstat *stat);
struct file *rom_stealth_open_oem_marker_file(const char *path);
void rom_stealth_adjust_statfs(const char __user *pathname, struct kstatfs *st);
struct file *rom_stealth_maybe_wrap_prop_file(struct file *orig);
extern dev_t g_rs_props_dev;

bool stealth_is_enrolled_uid(u32 uid);
bool stealth_lookup_hw(u32 uid, char *out, size_t len);
bool stealth_lookup_soc_serial(u32 uid, char *out, size_t len);
bool stealth_lookup_boot_id(u32 uid, char *out, size_t len);
bool stealth_lookup_net_mac(u32 uid, const char *dev_name, unsigned char out_mac[6]);
bool stealth_lookup_uptime_off(u32 uid, u64 *out);
bool stealth_lookup_ram_mb(u32 uid, u32 *out);
bool stealth_lookup_storage_gb(u32 uid, u32 *out);
bool stealth_lookup_sprop_path(u32 uid, char *out, size_t len);

void rom_stealth_sanitize_uts_release(const char *orig, char *out, size_t len);
void rom_stealth_sanitize_uts_version(const char *orig, char *out, size_t len);
void rom_stealth_format_proc_version(const char *sysname, const char *release,
				     const char *version, char *out, size_t len);

struct sysinfo;
void rom_stealth_adjust_sysinfo(struct sysinfo *info);
bool rom_stealth_is_hidden_unix_name(const char *name, int len);
bool rom_stealth_is_hidden_tcp_port(u16 srcp, u16 destp);
bool rom_stealth_is_suspicious_selinux_label(const char *buf, size_t len);
struct super_block;
u64 rom_stealth_adjust_inode(struct super_block *sb, u64 ino);
bool rom_stealth_get_mmc_cid(u32 uid, u32 out_cid[4]);
ssize_t rom_stealth_sanitize_selinux_xattr(char *kvalue, ssize_t len, size_t buf_size);
ssize_t rom_stealth_sanitize_proc_attr(const char *attr_name, char *buf, ssize_t len);

#endif
