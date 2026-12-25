#ifndef _LINUX_ROM_STEALTH_H
#define _LINUX_ROM_STEALTH_H

#include <linux/types.h>
#include <linux/fs.h>

long rom_stealth_dev_prctl(unsigned long cmd, unsigned long arg);
bool rom_stealth_is_hide_dev_current(void);
bool rom_stealth_is_hide_applist_current(void);
bool rom_stealth_is_hidden_pkg_appid(u32 appid);
bool rom_stealth_is_hidden_app_inode(struct inode *inode);
bool rom_stealth_is_hidden_dirent(struct file *dir_file, const char *name, int namlen);
bool rom_stealth_is_hidden_map_file(struct file *file);
bool rom_stealth_is_blocked_name(const char __user *filename);
struct file *rom_stealth_maybe_wrap_prop_file(struct file *orig);

bool stealth_lookup_hw(u32 uid, char *out, size_t len);
bool stealth_lookup_soc_serial(u32 uid, char *out, size_t len);
bool stealth_lookup_boot_id(u32 uid, char *out, size_t len);
bool stealth_lookup_uptime_off(u32 uid, u64 *out);
bool stealth_lookup_ram_mb(u32 uid, u32 *out);

#endif
