#define _GNU_SOURCE
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <stdio.h>
#include <time.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <dlfcn.h>
#include <link.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <pthread.h>
#include <jni.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#if defined(__aarch64__)
#ifndef __NR_openat
#define __NR_openat 56
#endif
#ifndef __NR_close
#define __NR_close 57
#endif
#ifndef __NR_faccessat
#define __NR_faccessat 48
#endif
#ifndef __NR_newfstatat
#define __NR_newfstatat 79
#endif
#ifndef __NR_readlinkat
#define __NR_readlinkat 78
#endif
#ifndef __NR_uname
#define __NR_uname 160
#endif
#ifndef __NR_execve
#define __NR_execve 221
#endif
#ifndef __NR_mincore
#define __NR_mincore 232
#endif
#ifndef __NR_clock_gettime
#define __NR_clock_gettime 113
#endif
#ifndef __NR_prctl
#define __NR_prctl 167
#endif
#define STEALTH_NR_FSTATAT __NR_newfstatat
#define STEALTH_LD_PRELOAD_STR "LD_PRELOAD=/system/lib64/libandroid_prop_compat.so"
#elif defined(__arm__)
#ifdef __NR_fstatat64
#define STEALTH_NR_FSTATAT __NR_fstatat64
#else
#define STEALTH_NR_FSTATAT 327
#endif
#ifndef __NR_clock_gettime
#define __NR_clock_gettime 263
#endif
#ifndef __NR_prctl
#define __NR_prctl 172
#endif
#define STEALTH_LD_PRELOAD_STR "LD_PRELOAD=/system/lib/libandroid_prop_compat.so"
#else
#ifdef __NR_newfstatat
#define STEALTH_NR_FSTATAT __NR_newfstatat
#else
#define STEALTH_NR_FSTATAT __NR_fstatat64
#endif
#define STEALTH_LD_PRELOAD_STR "LD_PRELOAD=/system/lib64/libandroid_prop_compat.so"
#endif
static long stealth_raw_syscall6(long nr, long a0, long a1, long a2, long a3, long a4, long a5);
static long stealth_ret_errno(long ret);

extern char **environ;

#define MAX_OVERRIDES 256
#define PROP_KEY_MAX 64
#define PROP_VAL_MAX 92

typedef struct {
    char key[PROP_KEY_MAX];
    char val[PROP_VAL_MAX];
} prop_ov_t;

static prop_ov_t g_ovs[MAX_OVERRIDES];
static int g_ov_count = 0;
static char g_conf_path[256] = {0};
static char g_target_brand[32] = {0};
static char g_spoof_otacerts_path[280] = {0};
static bool g_hooked = false;
static bool g_is_stock = false;
static bool g_isolate_storage = true;
static long long g_build_utc = 0;
static long long g_uptime_off_sec = 0;
static bool g_kernel_shifts_boottime = false;
static bool g_mediadrm_hooked = false;
static bool g_has_media_drm_id = false;
static uint8_t g_media_drm_id[32];
static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;

typedef int (*sysprop_get_impl_t)(void *this_ptr, const char *name, char *value);
typedef const void *(*sysprop_find_impl_t)(void *this_ptr, const char *name);
typedef int (*sysprop_read_impl_t)(void *this_ptr, const void *pi, char *name, char *value);
typedef void (*prop_cb_t)(void *cookie, const char *name, const char *value, uint32_t serial);
typedef void (*sysprop_readcb_impl_t)(void *this_ptr, const void *pi, prop_cb_t cb, void *cookie);
typedef jbyteArray (*mediadrm_get_bytes_t)(JNIEnv *env, jobject thiz, jstring jname);

typedef struct {
    uint32_t magic;
    int idx;
} fake_pi_t;

static fake_pi_t g_fake_pis[MAX_OVERRIDES];
static void *g_sysprop_this = NULL;
static sysprop_get_impl_t g_orig_get_impl = NULL;
static sysprop_find_impl_t g_orig_find_impl = NULL;
static sysprop_read_impl_t g_orig_read_impl = NULL;
static sysprop_readcb_impl_t g_orig_readcb_impl = NULL;
static mediadrm_get_bytes_t g_orig_mediadrm_get_bytes = NULL;

static void add_ov(const char *k, const char *v) {
    if (!k || !v || !k[0] || !v[0] || g_ov_count >= MAX_OVERRIDES) return;
    for (int i = 0; i < g_ov_count; i++) {
        if (strcmp(g_ovs[i].key, k) == 0) {
            snprintf(g_ovs[i].val, PROP_VAL_MAX, "%s", v);
            return;
        }
    }
    snprintf(g_ovs[g_ov_count].key, PROP_KEY_MAX, "%s", k);
    snprintf(g_ovs[g_ov_count].val, PROP_VAL_MAX, "%s", v);
    g_ov_count++;
}

static int lookup_ov_idx(const char *name) {
    if (!name || g_ov_count == 0) return -1;
    for (int i = 0; i < g_ov_count; i++) {
        if (strcmp(g_ovs[i].key, name) == 0) return i;
    }
    return -1;
}

static const char *lookup_ov(const char *name) {
    int idx = lookup_ov_idx(name);
    return idx >= 0 ? g_ovs[idx].val : NULL;
}

static bool is_fake_pi(const void *pi) {
    uintptr_t p = (uintptr_t)pi;
    uintptr_t base = (uintptr_t)&g_fake_pis[0];
    uintptr_t end = (uintptr_t)&g_fake_pis[MAX_OVERRIDES];
    if (p < base || p >= end) return false;
    const fake_pi_t *f = (const fake_pi_t *)pi;
    return f->magic == 0x53544C50u && f->idx >= 0 && f->idx < g_ov_count;
}

static void add_usb_adb_masks(void) {
    add_ov("persist.sys.usb.config", "mtp");
    add_ov("persist.vendor.usb.config", "diag,serial_cdev,rmnet,mtp");
    add_ov("sys.usb.config", "mtp");
    add_ov("sys.usb.state", "mtp");
    add_ov("sys.usb.ffs.ready", "0");
    add_ov("init.svc.adbd", "stopped");
    add_ov("init.svc.adb_root", "stopped");
    add_ov("init.svc.sys_cfg_sync", "");
    add_ov("service.adb.root", "0");
}

static void parse_fp_extras(const char *fp) {
    const char *p_slash1 = strchr(fp, '/');
    const char *c1 = strchr(fp, ':');
    if (!c1) return;
    const char *s1 = strchr(c1 + 1, '/');
    if (!s1) return;
    const char *s2 = strchr(s1 + 1, '/');
    if (!s2) return;
    const char *c2 = strchr(s2 + 1, ':');
    if (!c2) return;
    const char *s3 = strchr(c2 + 1, '/');

    char fp_prod[48] = {0};
    if (p_slash1 && p_slash1 < c1) {
        const char *p_slash2 = strchr(p_slash1 + 1, '/');
        if (p_slash2 && p_slash2 < c1) {
            size_t plen = (size_t)(p_slash2 - (p_slash1 + 1));
            if (plen > 0 && plen < sizeof(fp_prod)) {
                memcpy(fp_prod, p_slash1 + 1, plen);
            }
        }
    }

    char build_rel[32] = {0};
    char build_id[64] = {0};
    char build_inc[64] = {0};
    char build_type[32] = {0};
    const char *build_tags = "release-keys";

    size_t rel_len = (size_t)(s1 - (c1 + 1));
    size_t id_len = (size_t)(s2 - (s1 + 1));
    size_t inc_len = (size_t)(c2 - (s2 + 1));
    if (rel_len > 0 && rel_len < sizeof(build_rel)) {
        memcpy(build_rel, c1 + 1, rel_len);
        add_ov("ro.build.version.release", build_rel);
        add_ov("ro.build.version.release_or_codename", build_rel);
        add_ov("ro.system.build.version.release", build_rel);
        add_ov("ro.system.build.version.release_or_codename", build_rel);
        add_ov("ro.vendor.build.version.release", build_rel);
        add_ov("ro.vendor.build.version.release_or_codename", build_rel);
        add_ov("ro.product.build.version.release", build_rel);
        add_ov("ro.product.build.version.release_or_codename", build_rel);
        add_ov("ro.system_ext.build.version.release", build_rel);
        add_ov("ro.system_ext.build.version.release_or_codename", build_rel);
        add_ov("ro.odm.build.version.release", build_rel);
        add_ov("ro.odm.build.version.release_or_codename", build_rel);
        add_ov("ro.bootimage.build.version.release", build_rel);
        add_ov("ro.bootimage.build.version.release_or_codename", build_rel);
    }
    if (id_len > 0 && id_len < sizeof(build_id)) {
        memcpy(build_id, s1 + 1, id_len);
        add_ov("ro.build.id", build_id);
        add_ov("ro.build.display.id", build_id);
        add_ov("ro.system.build.id", build_id);
        add_ov("ro.vendor.build.id", build_id);
        add_ov("ro.product.build.id", build_id);
        add_ov("ro.system_ext.build.id", build_id);
        add_ov("ro.odm.build.id", build_id);
        add_ov("ro.bootimage.build.id", build_id);
    }
    if (inc_len > 0 && inc_len < sizeof(build_inc)) {
        memcpy(build_inc, s2 + 1, inc_len);
        add_ov("ro.build.version.incremental", build_inc);
        add_ov("ro.system.build.version.incremental", build_inc);
        add_ov("ro.vendor.build.version.incremental", build_inc);
        add_ov("ro.product.build.version.incremental", build_inc);
        add_ov("ro.system_ext.build.version.incremental", build_inc);
        add_ov("ro.odm.build.version.incremental", build_inc);
        add_ov("ro.bootimage.build.version.incremental", build_inc);
    }
    if (s3 && s3 > c2 + 1) {
        size_t type_len = (size_t)(s3 - (c2 + 1));
        if (type_len > 0 && type_len < sizeof(build_type)) {
            memcpy(build_type, c2 + 1, type_len);
            add_ov("ro.build.type", build_type);
            add_ov("ro.system.build.type", build_type);
            add_ov("ro.vendor.build.type", build_type);
            add_ov("ro.product.build.type", build_type);
            add_ov("ro.system_ext.build.type", build_type);
            add_ov("ro.odm.build.type", build_type);
            add_ov("ro.bootimage.build.type", build_type);
        }
        if (s3[1]) {
            build_tags = s3 + 1;
            add_ov("ro.build.tags", build_tags);
            add_ov("ro.system.build.tags", build_tags);
            add_ov("ro.vendor.build.tags", build_tags);
            add_ov("ro.product.build.tags", build_tags);
            add_ov("ro.system_ext.build.tags", build_tags);
            add_ov("ro.odm.build.tags", build_tags);
            add_ov("ro.bootimage.build.tags", build_tags);
        }
    }

    if (fp_prod[0] && build_type[0]) {
        char flavor[64];
        snprintf(flavor, sizeof(flavor), "%s-%s", fp_prod, build_type);
        add_ov("ro.build.flavor", flavor);
        if (build_rel[0] && build_id[0] && build_inc[0]) {
            char desc[PROP_VAL_MAX];
            snprintf(desc, sizeof(desc), "%s %s %s %s %s", flavor, build_rel, build_id, build_inc, build_tags);
            add_ov("ro.build.description", desc);
        }
    }

    add_ov("ro.crypto.state", "encrypted");
    add_ov("ro.oem_unlock_supported", "0");
    add_ov("sys.oem_unlock_allowed", "0");
    add_ov("ro.boot.verifiedbootstate", "green");
    add_ov("ro.boot.veritymode", "enforcing");
    add_ov("ro.boot.flash.locked", "1");
    add_ov("ro.boot.vbmeta.device_state", "locked");
    add_ov("vendor.boot.vbmeta.device_state", "locked");
    {
        uint32_t h = 2166136261u;
        for (const unsigned char *p = (const unsigned char *)fp; *p; p++) {
            h ^= (uint32_t)(*p);
            h *= 16777619u;
        }
        int major = 10;
        if (build_rel[0]) {
            major = atoi(build_rel);
            if (major <= 0) major = 10;
        }
        long long base_utc;
        if (major >= 14) base_utc = 1704067200LL;
        else if (major == 13) base_utc = 1672531200LL;
        else if (major == 12) base_utc = 1640995200LL;
        else if (major == 11) base_utc = 1609459200LL;
        else if (major == 10) base_utc = 1577836800LL;
        else if (major == 9) base_utc = 1546300800LL;
        else if (major == 8) base_utc = 1514764800LL;
        else base_utc = 1483228800LL;
        g_build_utc = base_utc + (long long)(h % 15552000u);
        char utc_str[32];
        snprintf(utc_str, sizeof(utc_str), "%lld", g_build_utc);
        char date_str[64] = "Wed Jan 01 00:00:00 UTC 2020";
        time_t tval = (time_t)g_build_utc;
        struct tm gtm;
        if (gmtime_r(&tval, &gtm)) {
            strftime(date_str, sizeof(date_str), "%a %b %d %H:%M:%S UTC %Y", &gtm);
        }
        add_ov("ro.build.date", date_str);
        add_ov("ro.system.build.date", date_str);
        add_ov("ro.vendor.build.date", date_str);
        add_ov("ro.product.build.date", date_str);
        add_ov("ro.system_ext.build.date", date_str);
        add_ov("ro.odm.build.date", date_str);
        add_ov("ro.bootimage.build.date", date_str);
        add_ov("ro.build.date.utc", utc_str);
        add_ov("ro.system.build.date.utc", utc_str);
        add_ov("ro.vendor.build.date.utc", utc_str);
        add_ov("ro.product.build.date.utc", utc_str);
        add_ov("ro.system_ext.build.date.utc", utc_str);
        add_ov("ro.odm.build.date.utc", utc_str);
        add_ov("ro.bootimage.build.date.utc", utc_str);
    }
    add_usb_adb_masks();
}

static int hex_nibble(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static bool parse_hex_32(const char *hex, uint8_t out[32]) {
    if (!hex || strlen(hex) < 64) return false;
    for (int i = 0; i < 32; i++) {
        int hi = hex_nibble(hex[i * 2]);
        int lo = hex_nibble(hex[i * 2 + 1]);
        if (hi < 0 || lo < 0) return false;
        out[i] = (uint8_t)((hi << 4) | lo);
    }
    return true;
}

static bool load_conf_stream(FILE *f) {
    char line[256];
    g_ov_count = 0;
    g_is_stock = false;
    g_isolate_storage = true;
    g_uptime_off_sec = 0;
    g_has_media_drm_id = false;
    bool deep_native = true;
    bool has_platform = false;
    char board_fallback[PROP_VAL_MAX] = {0};
    char boot_id_seed[64] = {0};
    char ssaid_seed[32] = {0};

    while (fgets(line, sizeof(line), f)) {
        size_t n = strlen(line);
        while (n > 0 && (line[n - 1] == '\n' || line[n - 1] == '\r')) line[--n] = 0;
        if (n == 0 || line[0] == '#') continue;
        char *eq = strchr(line, '=');
        if (!eq) continue;
        *eq = 0;
        const char *k = line;
        const char *v = eq + 1;
        if (!v[0]) continue;
        if (strcmp(k, "PRESET") == 0) {
            if (strcmp(v, "stock") == 0) g_is_stock = true;
        } else if (strcmp(k, "DEEP_NATIVE") == 0) {
            if (strcmp(v, "0") == 0) deep_native = false;
        } else if (strcmp(k, "STORAGE_ISOLATION") == 0) {
            g_isolate_storage = (strcmp(v, "0") != 0);
        } else if (strcmp(k, "UPTIME_OFF") == 0) {
            long long uo = atoll(v);
            if (uo > 0 && uo < 315360000LL) g_uptime_off_sec = uo;
        } else if (strcmp(k, "MODEL") == 0) {
            add_ov("ro.product.model", v);
            add_ov("ro.product.system.model", v);
            add_ov("ro.product.vendor.model", v);
            add_ov("ro.product.odm.model", v);
            add_ov("ro.product.product.model", v);
            add_ov("ro.product.system_ext.model", v);
            add_ov("ro.product.marketname", v);
            add_ov("persist.sys.exif.model", v);
            add_ov("persist.vendor.camera.exif.model", v);
            add_ov("net.bt.name", v);
        } else if (strcmp(k, "BRAND") == 0) {
            add_ov("ro.product.brand", v);
            add_ov("ro.product.system.brand", v);
            add_ov("ro.product.vendor.brand", v);
            add_ov("ro.product.odm.brand", v);
            add_ov("ro.product.product.brand", v);
            add_ov("ro.product.system_ext.brand", v);
            if (strcasecmp(v, "samsung") == 0) {
                add_ov("ro.build.user", "dpi");
                add_ov("ro.boot.warranty_bit", "0");
                add_ov("ro.warranty_bit", "0");
                add_ov("ro.vendor.boot.warranty_bit", "0");
                add_ov("ro.vendor.warranty_bit", "0");
            } else if (strcasecmp(v, "xiaomi") == 0 || strcasecmp(v, "redmi") == 0 || strcasecmp(v, "poco") == 0) {
                add_ov("ro.build.user", "builder");
            } else if (strcasecmp(v, "realme") == 0) {
                add_ov("ro.build.user", "root");
                add_ov("ro.boot.realme.lockstate", "1");
                add_ov("ro.boot.realmebootstate", "green");
                add_ov("ro.boot.flash.locked", "1");
            } else if (strcasecmp(v, "oppo") == 0 || strcasecmp(v, "oneplus") == 0) {
                add_ov("ro.build.user", "root");
                add_ov("ro.is_ever_orange", "0");
            } else {
                add_ov("ro.build.user", "android-build");
            }
            char cid[48];
            size_t bi = 0;
            for (; v[bi] && bi < 32; bi++) {
                char ch = v[bi];
                if (ch >= 'A' && ch <= 'Z') ch = (char)(ch + 32);
                cid[bi] = ch;
            }
            cid[bi] = 0;
            if (cid[0]) {
                snprintf(g_target_brand, sizeof(g_target_brand), "%s", cid);
                char clientid[64];
                snprintf(clientid, sizeof(clientid), "android-%s", cid);
                add_ov("ro.com.google.clientidbase", clientid);
                const char *bhost = "android-build-01";
                if (strcmp(cid, "samsung") == 0) bhost = "SWDG4612";
                else if (strcmp(cid, "google") == 0) bhost = "abfarm-us-west1-c-0042";
                else if (strcmp(cid, "xiaomi") == 0 || strcmp(cid, "redmi") == 0 || strcmp(cid, "poco") == 0) bhost = "c3-miui-ota-bd12.bj";
                else if (strcmp(cid, "oppo") == 0 || strcmp(cid, "realme") == 0 || strcmp(cid, "oneplus") == 0) bhost = "dg02-pool03-kvm48";
                else if (strcmp(cid, "vivo") == 0 || strcmp(cid, "iqoo") == 0) bhost = "compiler-bj-04";
                else if (strcmp(cid, "huawei") == 0 || strcmp(cid, "honor") == 0) bhost = "cn-central-hcd-2a-18";
                add_ov("ro.build.host", bhost);
                add_ov("ro.system.build.host", bhost);
                add_ov("ro.vendor.build.host", bhost);
                add_ov("ro.product.build.host", bhost);
                add_ov("ro.odm.build.host", bhost);
                add_ov("ro.system_ext.build.host", bhost);
                add_ov("ro.bootimage.build.host", bhost);
            }
        } else if (strcmp(k, "MANUFACTURER") == 0) {
            add_ov("ro.product.manufacturer", v);
            add_ov("ro.product.system.manufacturer", v);
            add_ov("ro.product.vendor.manufacturer", v);
            add_ov("ro.product.odm.manufacturer", v);
            add_ov("ro.product.product.manufacturer", v);
            add_ov("ro.product.system_ext.manufacturer", v);
            add_ov("persist.sys.exif.make", v);
            add_ov("persist.vendor.camera.exif.make", v);
        } else if (strcmp(k, "DEVICE") == 0) {
            add_ov("ro.product.device", v);
            add_ov("ro.product.system.device", v);
            add_ov("ro.product.vendor.device", v);
            add_ov("ro.product.odm.device", v);
            add_ov("ro.product.product.device", v);
            add_ov("ro.product.system_ext.device", v);
            add_ov("ro.build.product", v);
            add_ov("ro.boot.hwdevice", v);
            char bl[64];
            snprintf(bl, sizeof(bl), "%s-BL-202401", v);
            add_ov("ro.bootloader", bl);
            add_ov("ro.boot.bootloader", bl);
            add_ov("ro.baseband", "msm");
        } else if (strcmp(k, "PRODUCT") == 0) {
            add_ov("ro.product.name", v);
            add_ov("ro.product.system.name", v);
            add_ov("ro.product.vendor.name", v);
            add_ov("ro.product.odm.name", v);
            add_ov("ro.product.product.name", v);
            add_ov("ro.product.system_ext.name", v);
        } else if (strcmp(k, "FINGERPRINT") == 0) {
            add_ov("ro.build.fingerprint", v);
            add_ov("ro.system.build.fingerprint", v);
            add_ov("ro.vendor.build.fingerprint", v);
            add_ov("ro.odm.build.fingerprint", v);
            add_ov("ro.product.build.fingerprint", v);
            add_ov("ro.system_ext.build.fingerprint", v);
            add_ov("ro.bootimage.build.fingerprint", v);
            parse_fp_extras(v);
        } else if (strcmp(k, "SERIAL") == 0) {
            add_ov("ro.serialno", v);
            add_ov("ro.boot.serialno", v);
        } else if (strcmp(k, "BOARD") == 0) {
            add_ov("ro.product.board", v);
            snprintf(board_fallback, sizeof(board_fallback), "%s", v);
        } else if (strcmp(k, "PLATFORM") == 0) {
            add_ov("ro.board.platform", v);
            has_platform = true;
            if (strcmp(v, "gs101") == 0) {
                add_ov("gsm.version.baseband", "g5123b-102855-230614-B-10339972");
            } else if (strcmp(v, "mt6877") == 0) {
                add_ov("gsm.version.baseband", "MOLY.NR15.R3.MP.V118.P12,MOLY.NR15.R3.MP.V118.P12");
            } else if (strcmp(v, "exynos2100") == 0) {
                add_ov("gsm.version.baseband", "G991BXXS9EWK2,G991BXXS9EWK2");
            } else if (strcmp(v, "kirin990") == 0) {
                add_ov("gsm.version.baseband", "21C20B369S000C000,21C20B369S000C000");
            } else {
                add_ov("gsm.version.baseband", "MPSS.HI.4.3.1-01245-LAHAINA_GEN_PACK-1,MPSS.HI.4.3.1-01245-LAHAINA_GEN_PACK-1");
            }
        } else if (strcmp(k, "HARDWARE") == 0) {
            add_ov("ro.hardware", v);
            add_ov("ro.boot.hardware", v);
        } else if (strcmp(k, "MEDIA_DRM_ID") == 0) {
            if (parse_hex_32(v, g_media_drm_id)) {
                g_has_media_drm_id = true;
            }
        } else if (strcmp(k, "BOOT_ID") == 0) {
            snprintf(boot_id_seed, sizeof(boot_id_seed), "%s", v);
        } else if (strcmp(k, "SSAID") == 0) {
            snprintf(ssaid_seed, sizeof(ssaid_seed), "%s", v);
        }
    }
    fclose(f);

    if (!deep_native) {
        g_ov_count = 0;
        g_has_media_drm_id = false;
        return false;
    }

    if (g_is_stock) {
        g_ov_count = 0;
        g_has_media_drm_id = false;
        add_usb_adb_masks();
        return true;
    }

    if (!has_platform && board_fallback[0]) {
        add_ov("ro.board.platform", board_fallback);
    }

    if (!g_has_media_drm_id && (boot_id_seed[0] || ssaid_seed[0])) {
        uint8_t tmp[32];
        memset(tmp, 0x5A, sizeof(tmp));
        size_t blen = strlen(boot_id_seed);
        size_t slen = strlen(ssaid_seed);
        for (size_t i = 0; i < 32; i++) {
            uint8_t b = blen ? (uint8_t)boot_id_seed[i % blen] : (uint8_t)(i * 17);
            uint8_t s = slen ? (uint8_t)ssaid_seed[i % slen] : (uint8_t)(i * 31);
            tmp[i] = (uint8_t)(b ^ (s + (uint8_t)(i * 13)));
        }
        memcpy(g_media_drm_id, tmp, 32);
        g_has_media_drm_id = true;
    }

    return g_ov_count > 0;
}

static bool load_conf_file(const char *path) {
    FILE *f = fopen(path, "r");
    if (!f) return false;
    return load_conf_stream(f);
}

static bool load_conf_from_kernel_prctl(char *out_buf, size_t out_max, size_t *out_len) {
    if (!out_buf || out_max < 16) return false;
    long n = stealth_raw_syscall6(__NR_prctl, (long)0x53544C54UL,
                                  (long)out_buf, (long)out_max, 0, 0, 0);
    if (n <= 0 || (size_t)n >= out_max) return false;
    out_buf[n] = 0;
    if (out_len) *out_len = (size_t)n;
    FILE *mf = fmemopen(out_buf, (size_t)n, "r");
    if (!mf) return false;
    return load_conf_stream(mf);
}

static bool is_render_thread(void) {
    char tname[32] = {0};
    if (pthread_getname_np(pthread_self(), tname, sizeof(tname)) == 0) {
        if (strncmp(tname, "RenderThread", 12) == 0 || strncmp(tname, "hwui", 4) == 0) {
            return true;
        }
    }
    return false;
}

static bool is_graphics_hal_caller(void *ret_addr) {
    if (is_render_thread()) return true;
    Dl_info dli;
    if (!ret_addr || !dladdr(ret_addr, &dli) || !dli.dli_fname) return false;
    const char *f = dli.dli_fname;
    if (strncmp(f, "/vendor/", 8) == 0) return true;
    if (strstr(f, "libEGL") || strstr(f, "libGLES") || strstr(f, "libhardware") ||
        strstr(f, "libhwui") || strstr(f, "libvulkan") || strstr(f, "libgui") ||
        strstr(f, "libui.so") || strstr(f, "gralloc") || strstr(f, "adreno") ||
        strstr(f, "libcutils") || strstr(f, "libqd") || strstr(f, "libmedia")) {
        return true;
    }
    return false;
}

static bool is_hidden_oem_prop(const char *name) {
    if (!name) return false;
    if (strncmp(name, "ro.nad.", 7) == 0 ||
        strncmp(name, "ro.lineage.", 11) == 0 ||
        strncmp(name, "ro.du.", 6) == 0 ||
        strncmp(name, "persist.sys.du.", 15) == 0 ||
        strcmp(name, "ro.modversion") == 0 ||
        strcmp(name, "init.svc.sys_cfg_sync") == 0) {
        return true;
    }
    if (g_is_stock) return false;
    bool tgt_xiaomi = (strcmp(g_target_brand, "xiaomi") == 0 ||
                       strcmp(g_target_brand, "redmi") == 0 ||
                       strcmp(g_target_brand, "poco") == 0);
    bool tgt_samsung = (strcmp(g_target_brand, "samsung") == 0);
    bool tgt_oplus = (strcmp(g_target_brand, "oppo") == 0 ||
                      strcmp(g_target_brand, "realme") == 0 ||
                      strcmp(g_target_brand, "oneplus") == 0);
    bool tgt_vivo = (strcmp(g_target_brand, "vivo") == 0 ||
                     strcmp(g_target_brand, "iqoo") == 0);
    bool tgt_huawei = (strcmp(g_target_brand, "huawei") == 0 ||
                       strcmp(g_target_brand, "honor") == 0);

    if (!tgt_xiaomi && (strncmp(name, "ro.ril.miui.", 12) == 0 ||
                        strncmp(name, "ro.miui.", 8) == 0 ||
                        strncmp(name, "persist.sys.miui.", 17) == 0 ||
                        strncmp(name, "ro.vendor.miui.", 15) == 0)) {
        return true;
    }
    if (!tgt_samsung && (strncmp(name, "ro.csc.", 7) == 0 ||
                         strncmp(name, "ro.samsung.", 11) == 0 ||
                         strncmp(name, "ro.boot.knox", 12) == 0 ||
                         strncmp(name, "ro.security.vaultkeeper", 23) == 0)) {
        return true;
    }
    if (!tgt_oplus && (strncmp(name, "ro.oplus.", 9) == 0 ||
                       strncmp(name, "ro.oppo.", 8) == 0 ||
                       strncmp(name, "ro.vendor.oplus.", 16) == 0 ||
                       strncmp(name, "ro.realme.", 10) == 0)) {
        return true;
    }
    if (!tgt_vivo && (strncmp(name, "ro.vivo.", 8) == 0 ||
                      strncmp(name, "persist.vivo.", 13) == 0)) {
        return true;
    }
    if (!tgt_huawei && (strncmp(name, "ro.huawei.", 10) == 0 ||
                        strncmp(name, "ro.hw.", 6) == 0 ||
                        strncmp(name, "ro.config.hw_", 13) == 0)) {
        return true;
    }
    return false;
}

static int hook_sysprop_get(const char *name, char *value) {
    if (is_hidden_oem_prop(name)) {
        if (value) value[0] = 0;
        return 0;
    }
    const char *ov = lookup_ov(name);
    if (ov && value) {
        if (strcmp(name, "ro.board.platform") == 0 && is_graphics_hal_caller(__builtin_return_address(0))) {
            return g_orig_get_impl(g_sysprop_this, name, value);
        }
        size_t len = strlen(ov);
        if (len >= PROP_VAL_MAX) len = PROP_VAL_MAX - 1;
        memcpy(value, ov, len);
        value[len] = 0;
        return (int)len;
    }
    return g_orig_get_impl(g_sysprop_this, name, value);
}

static const void *hook_sysprop_find(const char *name) {
    if (is_hidden_oem_prop(name)) {
        return NULL;
    }
    const void *real_pi = g_orig_find_impl ? g_orig_find_impl(g_sysprop_this, name) : NULL;
    if (real_pi) return real_pi;
    int idx = lookup_ov_idx(name);
    if (idx >= 0) {
        g_fake_pis[idx].magic = 0x53544C50u;
        g_fake_pis[idx].idx = idx;
        return (const void *)&g_fake_pis[idx];
    }
    return NULL;
}

static int hook_sysprop_read(const void *pi, char *name_out, char *value_out) {
    if (is_fake_pi(pi)) {
        const fake_pi_t *f = (const fake_pi_t *)pi;
        const char *k = g_ovs[f->idx].key;
        const char *v = g_ovs[f->idx].val;
        if (name_out) {
            size_t klen = strlen(k);
            if (klen >= PROP_KEY_MAX) klen = PROP_KEY_MAX - 1;
            memcpy(name_out, k, klen);
            name_out[klen] = 0;
        }
        if (value_out) {
            size_t vlen = strlen(v);
            if (vlen >= PROP_VAL_MAX) vlen = PROP_VAL_MAX - 1;
            memcpy(value_out, v, vlen);
            value_out[vlen] = 0;
            return (int)vlen;
        }
        return (int)strlen(v);
    }
    char tmp_name[PROP_KEY_MAX];
    tmp_name[0] = 0;
    int r = g_orig_read_impl(g_sysprop_this, pi, name_out ? name_out : tmp_name, value_out);
    const char *n = name_out ? name_out : tmp_name;
    if (is_hidden_oem_prop(n)) {
        if (value_out) value_out[0] = 0;
        return 0;
    }
    const char *ov = lookup_ov(n);
    if (ov && value_out) {
        if (strcmp(n, "ro.board.platform") == 0 && is_graphics_hal_caller(__builtin_return_address(0))) {
            return r;
        }
        size_t len = strlen(ov);
        if (len >= PROP_VAL_MAX) len = PROP_VAL_MAX - 1;
        memcpy(value_out, ov, len);
        value_out[len] = 0;
        return (int)len;
    }
    return r;
}

typedef struct {
    prop_cb_t user_cb;
    void *user_cookie;
    bool bypass_platform;
} cb_wrap_t;

static void wrapped_prop_cb(void *cookie, const char *name, const char *value, uint32_t serial) {
    cb_wrap_t *w = (cb_wrap_t *)cookie;
    if (is_hidden_oem_prop(name)) {
        return;
    }
    if (w->bypass_platform && name && strcmp(name, "ro.board.platform") == 0) {
        w->user_cb(w->user_cookie, name, value, serial);
        return;
    }
    const char *ov = lookup_ov(name);
    w->user_cb(w->user_cookie, name, ov ? ov : value, serial);
}

static void hook_sysprop_readcb(const void *pi, prop_cb_t cb, void *cookie) {
    if (!cb) {
        if (!is_fake_pi(pi) && g_orig_readcb_impl) {
            g_orig_readcb_impl(g_sysprop_this, pi, cb, cookie);
        }
        return;
    }
    if (is_fake_pi(pi)) {
        const fake_pi_t *f = (const fake_pi_t *)pi;
        cb(cookie, g_ovs[f->idx].key, g_ovs[f->idx].val, 1);
        return;
    }
    cb_wrap_t w = { cb, cookie, is_graphics_hal_caller(__builtin_return_address(0)) };
    g_orig_readcb_impl(g_sysprop_this, pi, wrapped_prop_cb, &w);
}

// vfork-safe & async-signal-safe execve wrapper: injects LD_PRELOAD + ANDROID_PROP_COMPAT_CFG
// ONLY into child execve() without polluting the parent app's environ / System.getenv().
static int hook_execve(const char *pathname, char *const argv[], char *const envp[]) {
    char *const *src = envp ? envp : environ;
    char *new_env[192];
    char cfg_buf[300];
    int idx = 0;
    if (src) {
        for (int i = 0; src[i] && idx < 188; i++) {
            if (strncmp(src[i], "LD_PRELOAD=", 11) == 0 ||
                strncmp(src[i], "ANDROID_PROP_COMPAT_CFG=", 24) == 0) {
                continue;
            }
            new_env[idx++] = src[i];
        }
    }
    if (g_conf_path[0]) {
        new_env[idx++] = STEALTH_LD_PRELOAD_STR;
        snprintf(cfg_buf, sizeof(cfg_buf), "ANDROID_PROP_COMPAT_CFG=%s", g_conf_path);
        new_env[idx++] = cfg_buf;
    }
    new_env[idx] = NULL;
    long ret = stealth_raw_syscall6(__NR_execve, (long)pathname, (long)argv, (long)new_env, 0, 0, 0);
    return (int)stealth_ret_errno(ret);
}

static char *hook_getenv(const char *name) {
    if (!name || !name[0]) return NULL;
    if (strcmp(name, "LD_PRELOAD") == 0 || strcmp(name, "ANDROID_PROP_COMPAT_CFG") == 0) {
        return NULL;
    }
    char **env = environ;
    if (!env) return NULL;
    size_t len = strlen(name);
    for (int i = 0; env[i]; i++) {
        if (strncmp(env[i], name, len) == 0 && env[i][len] == '=') {
            return env[i] + len + 1;
        }
    }
    return NULL;
}

#if defined(__aarch64__)
static bool decode_wrapper_stub(uintptr_t fn_addr, int max_insns, void **out_this, uintptr_t *out_target) {
    uint32_t *ins = (uint32_t *)fn_addr;
    uintptr_t reg_base = 0;
    uint32_t tracked_reg = 32;
    bool have_adrp = false;
    bool have_add = false;
    for (int i = 0; i < max_insns; i++) {
        uint32_t w = ins[i];
        uintptr_t pc = fn_addr + (uintptr_t)(i * 4);
        if (!have_adrp && (w & 0x9F000000u) == 0x90000000u) {
            uint32_t rd = w & 0x1Fu;
            int64_t immhi = (int64_t)((w >> 5) & 0x7FFFFu);
            int64_t immlo = (int64_t)((w >> 29) & 0x3u);
            int64_t imm = (immhi << 2) | immlo;
            if (imm & (1LL << 20)) imm |= ~((1LL << 21) - 1);
            reg_base = (pc & ~0xFFFULL) + (uintptr_t)(imm << 12);
            tracked_reg = rd;
            have_adrp = true;
        } else if (have_adrp && !have_add && (w & 0xFF800000u) == 0x91000000u) {
            uint32_t rn = (w >> 5) & 0x1Fu;
            if (rn == tracked_reg) {
                uint32_t imm12 = (w >> 10) & 0xFFFu;
                uint32_t shift = (w >> 22) & 0x1u;
                reg_base += shift ? ((uintptr_t)imm12 << 12) : (uintptr_t)imm12;
                have_add = true;
            }
        } else if ((w & 0xFC000000u) == 0x14000000u) {
            int32_t imm26 = (int32_t)(w & 0x03FFFFFFu);
            if (imm26 & (1 << 25)) imm26 |= ~((1 << 26) - 1);
            *out_target = pc + (uintptr_t)((int64_t)imm26 << 2);
            if (have_add) {
                *out_this = (void *)reg_base;
                return true;
            }
        }
    }
    return false;
}

static void flush_icache_arm64(uintptr_t start, uintptr_t end) {
    uintptr_t p;
    for (p = start & ~63ULL; p < end; p += 64) {
        __asm__ volatile("dc cvau, %0" :: "r"(p) : "memory");
    }
    __asm__ volatile("dsb ish" ::: "memory");
    for (p = start & ~63ULL; p < end; p += 64) {
        __asm__ volatile("ic ivau, %0" :: "r"(p) : "memory");
    }
    __asm__ volatile("dsb ish; isb" ::: "memory");
}

static bool patch_arm64_abs_jmp(uintptr_t fn_addr, uintptr_t dst_addr) {
    long ps = sysconf(_SC_PAGESIZE);
    if (ps <= 0) ps = 4096;
    uintptr_t page = fn_addr & ~((uintptr_t)ps - 1);
    size_t span = ((fn_addr + 16) > (page + (uintptr_t)ps)) ? (size_t)(ps * 2) : (size_t)ps;
    if (mprotect((void *)page, span, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) return false;
    uint32_t *code = (uint32_t *)fn_addr;
    code[0] = 0x58000050u; // ldr x16, #8
    code[1] = 0xD61F0200u; // br x16
    uint64_t *lit = (uint64_t *)(fn_addr + 8);
    *lit = (uint64_t)dst_addr;
    flush_icache_arm64(fn_addr, fn_addr + 16);
    mprotect((void *)page, span, PROT_READ | PROT_EXEC);
    return true;
}
#else
static bool decode_wrapper_stub(uintptr_t fn_addr, int max_insns, void **out_this, uintptr_t *out_target) {
    (void)fn_addr; (void)max_insns; (void)out_this; (void)out_target;
    return false;
}
static bool patch_arm64_abs_jmp(uintptr_t fn_addr, uintptr_t dst_addr) {
    (void)fn_addr; (void)dst_addr;
    return false;
}
#endif

static jbyteArray hook_mediadrm_get_bytes(JNIEnv *env, jobject thiz, jstring jname) {
    if (g_has_media_drm_id && jname != NULL) {
        const char *name = (*env)->GetStringUTFChars(env, jname, NULL);
        if (name) {
            bool is_dev_uid = (strcmp(name, "deviceUniqueId") == 0);
            (*env)->ReleaseStringUTFChars(env, jname, name);
            if (is_dev_uid) {
                jbyteArray arr = (*env)->NewByteArray(env, 32);
                if (arr) {
                    (*env)->SetByteArrayRegion(env, arr, 0, 32, (const jbyte *)g_media_drm_id);
                    return arr;
                }
            }
        }
    }
    if (g_orig_mediadrm_get_bytes) {
        return g_orig_mediadrm_get_bytes(env, thiz, jname);
    }
    return NULL;
}

typedef struct {
    uintptr_t min_addr;
    uintptr_t max_addr;
    uintptr_t ro_start[16];
    uintptr_t ro_end[16];
    int ro_count;
} media_jni_scan_t;

static int find_media_jni_cb(struct dl_phdr_info *info, size_t size, void *data) {
    (void)size;
    if (!info->dlpi_name || !strstr(info->dlpi_name, "libmedia_jni.so")) return 0;
    media_jni_scan_t *sc = (media_jni_scan_t *)data;
    sc->min_addr = UINTPTR_MAX;
    sc->max_addr = 0;
    sc->ro_count = 0;
    for (int i = 0; i < info->dlpi_phnum; i++) {
        const ElfW(Phdr) *ph = &info->dlpi_phdr[i];
        if (ph->p_type != PT_LOAD) continue;
        uintptr_t s = (uintptr_t)info->dlpi_addr + (uintptr_t)ph->p_vaddr;
        uintptr_t e = s + (uintptr_t)ph->p_memsz;
        if (s < sc->min_addr) sc->min_addr = s;
        if (e > sc->max_addr) sc->max_addr = e;
        if ((ph->p_flags & PF_R) && !(ph->p_flags & PF_X) && sc->ro_count < 16) {
            sc->ro_start[sc->ro_count] = s;
            sc->ro_end[sc->ro_count] = e;
            sc->ro_count++;
        }
    }
    return 1;
}

static void hook_mediadrm(JNIEnv *env) {
    if (g_mediadrm_hooked || !env || g_is_stock || !g_has_media_drm_id) return;
    jclass drm_cls = (*env)->FindClass(env, "android/media/MediaDrm");
    if (!drm_cls) {
        if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
        return;
    }

    media_jni_scan_t sc;
    memset(&sc, 0, sizeof(sc));
    if (!dl_iterate_phdr(find_media_jni_cb, &sc) || sc.ro_count == 0) {
        (*env)->DeleteLocalRef(env, drm_cls);
        return;
    }

    void *orig_fn = NULL;
    for (int r = 0; r < sc.ro_count && !orig_fn; r++) {
        uintptr_t p = (sc.ro_start[r] + sizeof(void *) - 1) & ~(sizeof(void *) - 1);
        uintptr_t end = sc.ro_end[r];
        while (p + sizeof(JNINativeMethod) <= end) {
            const JNINativeMethod *m = (const JNINativeMethod *)p;
            uintptr_t n_ptr = (uintptr_t)m->name;
            uintptr_t s_ptr = (uintptr_t)m->signature;
            uintptr_t f_ptr = (uintptr_t)m->fnPtr;
            if (n_ptr >= sc.min_addr && n_ptr + 24 <= sc.max_addr &&
                s_ptr >= sc.min_addr && s_ptr + 24 <= sc.max_addr &&
                f_ptr >= sc.min_addr && f_ptr < sc.max_addr) {
                if (strcmp(m->name, "getPropertyByteArray") == 0 &&
                    strcmp(m->signature, "(Ljava/lang/String;)[B") == 0) {
                    orig_fn = m->fnPtr;
                    break;
                }
            }
            p += sizeof(void *);
        }
    }

    if (orig_fn && orig_fn != (void *)hook_mediadrm_get_bytes) {
        g_orig_mediadrm_get_bytes = (mediadrm_get_bytes_t)orig_fn;
        JNINativeMethod hook_m = {
            "getPropertyByteArray",
            "(Ljava/lang/String;)[B",
            (void *)hook_mediadrm_get_bytes
        };
        if ((*env)->RegisterNatives(env, drm_cls, &hook_m, 1) == JNI_OK) {
            g_mediadrm_hooked = true;
        } else if ((*env)->ExceptionCheck(env)) {
            (*env)->ExceptionClear(env);
        }
    }
    (*env)->DeleteLocalRef(env, drm_cls);
}


// --- Safe user-space libc + syscall() hooks (no Seccomp RET_TRAP, so execve/popen children never crash) ---
static char g_spoof_buildprop_path[280] = {0};

#if defined(__aarch64__)
__attribute__((naked, noinline))
static long stealth_raw_syscall6(long nr, long a0, long a1, long a2, long a3, long a4, long a5) {
    __asm__ volatile(
        "mov x8, x0\n"
        "mov x0, x1\n"
        "mov x1, x2\n"
        "mov x2, x3\n"
        "mov x3, x4\n"
        "mov x4, x5\n"
        "mov x5, x6\n"
        "svc #0\n"
        "ret\n"
    );
}
#else
static long stealth_raw_syscall6(long nr, long a0, long a1, long a2, long a3, long a4, long a5) {
    long r = syscall(nr, a0, a1, a2, a3, a4, a5);
    return (r == -1) ? -errno : r;
}
#endif

static bool str_contains_ci(const char *hay, const char *needle) {
    if (!hay || !needle || !needle[0]) return false;
    for (const char *h = hay; *h; h++) {
        const char *a = h;
        const char *b = needle;
        while (*a && *b) {
            char ca = *a, cb = *b;
            if (ca >= 'A' && ca <= 'Z') ca = (char)(ca + 32);
            if (cb >= 'A' && cb <= 'Z') cb = (char)(cb + 32);
            if (ca != cb) break;
            a++; b++;
        }
        if (!*b) return true;
    }
    return false;
}

static const char *strip_sdcard_prefix(const char *p) {
    static const char * const prefixes[] = {
        "/sdcard",
        "/mnt/sdcard",
        "/storage/emulated/0",
        "/storage/self/primary",
        "/mnt/user/0/primary",
        "/data/media/0",
    };
    for (size_t i = 0; i < sizeof(prefixes) / sizeof(prefixes[0]); i++) {
        size_t plen = strlen(prefixes[i]);
        if (strncmp(p, prefixes[i], plen) == 0) {
            const char *rest = p + plen;
            if (*rest == '\0') return "";
            if (*rest == '/') {
                while (*rest == '/') rest++;
                return rest;
            }
        }
    }
    return NULL;
}

static bool has_dotdot_rel(const char *rel) {
    const char *p = rel;
    while (*p) {
        if (p[0] == '.' && p[1] == '.' && (p[2] == '\0' || p[2] == '/')) return true;
        while (*p && *p != '/') p++;
        while (*p == '/') p++;
    }
    return false;
}

static bool is_allowed_isolated_sdcard_rel(const char *rel) {
    if (!rel || has_dotdot_rel(rel)) return false;
    if (strcmp(rel, "Android") == 0) return true;
    if (strncmp(rel, "Android/data", 12) == 0 && (rel[12] == '\0' || rel[12] == '/')) return true;
    if (strncmp(rel, "Android/obb", 11) == 0 && (rel[11] == '\0' || rel[11] == '/')) return true;
    if (strncmp(rel, "Android/media", 13) == 0 && (rel[13] == '\0' || rel[13] == '/')) return true;
    return false;
}

static bool is_blocked_stealth_path(const char *p) {
    if (!p || !p[0]) return false;
    if (strncmp(p, "/system/addon.d", 15) == 0 ||
        strncmp(p, "/data/adb", 9) == 0 ||
        strncmp(p, "/data/misc/stealth_profiles", 27) == 0 ||
        strcmp(p, "/proc/stealth_uid_map") == 0 ||
        strncmp(p, "/sbin/su", 8) == 0 ||
        strncmp(p, "/system/bin/su", 14) == 0 ||
        strncmp(p, "/system/xbin/su", 15) == 0 ||
        strncmp(p, "/data/local/xbin/su", 19) == 0 ||
        strncmp(p, "/data/local/bin/su", 18) == 0 ||
        strncmp(p, "/system/sd/xbin/su", 18) == 0 ||
        strncmp(p, "/system/bin/failsafe/su", 23) == 0 ||
        strncmp(p, "/data/local/su", 14) == 0 ||
        strncmp(p, "/su/bin/su", 10) == 0 ||
        strncmp(p, "/vendor/bin/su", 14) == 0 ||
        strncmp(p, "/odm/bin/su", 11) == 0 ||
        strncmp(p, "/system/app/Superuser.apk", 25) == 0 ||
        strncmp(p, "/system/app/SuperSU", 19) == 0) {
        return true;
    }
    const char *sd_rel = strip_sdcard_prefix(p);
    if (sd_rel && sd_rel[0]) {
        if ((strncmp(sd_rel, "StealthBackups", 14) == 0 && (sd_rel[14] == '\0' || sd_rel[14] == '/')) ||
            (strncmp(sd_rel, "KuySpoof", 8) == 0 && (sd_rel[8] == '\0' || sd_rel[8] == '/'))) {
            return true;
        }
        if (g_isolate_storage && !is_allowed_isolated_sdcard_rel(sd_rel)) {
            return true;
        }
    }
    if (strncmp(p, "/data/", 6) == 0 || strncmp(p, "/sbin/", 6) == 0 ||
        strncmp(p, "/system/", 8) == 0 || strncmp(p, "/vendor/", 8) == 0 ||
        strncmp(p, "/dev/", 5) == 0 || strncmp(p, "/sdcard/", 8) == 0 ||
        strncmp(p, "/storage/", 9) == 0) {
        if (str_contains_ci(p, "magisk") || str_contains_ci(p, "kernelsu") ||
            str_contains_ci(p, "finasu") || str_contains_ci(p, "folkzygisk") ||
            str_contains_ci(p, "apatch") || str_contains_ci(p, "lsposed") ||
            str_contains_ci(p, "edxposed") || str_contains_ci(p, "frida") ||
            str_contains_ci(p, "xposed") || str_contains_ci(p, "rootcloak") ||
            str_contains_ci(p, "kinguser") || str_contains_ci(p, "easyroot") ||
            str_contains_ci(p, "rootgenius") || str_contains_ci(p, "user2root") ||
            str_contains_ci(p, "hh.root") || str_contains_ci(p, "redfinger") ||
            str_contains_ci(p, "lglocation") || str_contains_ci(p, "com.migu.") ||
            str_contains_ci(p, "qihoo.permmgr") || str_contains_ci(p, "org.appspot.apprtc")) {
            return true;
        }
    }
    return false;
}

static bool is_buildprop_path(const char *p) {
    if (!p) return false;
    return strcmp(p, "/system/build.prop") == 0 ||
           strcmp(p, "/vendor/build.prop") == 0 ||
           strcmp(p, "/product/build.prop") == 0 ||
           strcmp(p, "/system_ext/build.prop") == 0 ||
           strcmp(p, "/odm/build.prop") == 0 ||
           strcmp(p, "/default.prop") == 0;
}

static void write_spoof_buildprop_file(const char *conf_path) {
    if (!conf_path || !conf_path[0] || g_is_stock || g_ov_count == 0) return;
    char out_path[280];
    snprintf(out_path, sizeof(out_path), "%s", conf_path);
    char *slash = strrchr(out_path, '/');
    if (!slash) return;
    size_t dir_len = (size_t)(slash - out_path);
    if (dir_len + 16 >= sizeof(out_path)) return;
    memcpy(slash + 1, ".stealth_sprop", 15);
    FILE *f = fopen(out_path, "w");
    if (!f) return;
    for (int i = 0; i < g_ov_count; i++) {
        fprintf(f, "%s=%s\n", g_ovs[i].key, g_ovs[i].val);
    }
    fclose(f);
    chmod(out_path, 0600);
    snprintf(g_spoof_buildprop_path, sizeof(g_spoof_buildprop_path), "%s", out_path);

    char ota_path[280];
    snprintf(ota_path, sizeof(ota_path), "%s", conf_path);
    char *oslash = strrchr(ota_path, '/');
    if (oslash && (size_t)(oslash - ota_path) + 24 < sizeof(ota_path)) {
        memcpy(oslash + 1, ".stealth_otacerts.zip", 22);
        snprintf(g_spoof_otacerts_path, sizeof(g_spoof_otacerts_path), "%s", ota_path);
    }
}

static bool is_readable_user_ptr(const char *p) {
    uintptr_t addr = (uintptr_t)p;
#if UINTPTR_MAX > 0xFFFFFFFFULL
    if (addr < 0x10000ULL || ((uint64_t)addr >> 48) != 0) return false;
#else
    if (addr < 0x10000U) return false;
#endif
    unsigned char vec[2] = {0, 0};
    uintptr_t pg = addr & ~((uintptr_t)0xFFFU);
    size_t len = ((addr & (uintptr_t)0xFFFU) > 3840U) ? 8192U : 4096U;
    return stealth_raw_syscall6(__NR_mincore, (long)pg, (long)len, (long)vec, 0, 0, 0) == 0;
}

static long stealth_dispatch_syscall(long nr, long a0, long a1, long a2, long a3, long a4, long a5) {
    if (nr == __NR_uname) {
        long ret = stealth_raw_syscall6(__NR_uname, a0, a1, a2, a3, a4, a5);
        if (ret == 0 && a0 != 0 && !g_is_stock) {
            struct utsname *u = (struct utsname *)a0;
            snprintf(u->sysname, sizeof(u->sysname), "Linux");
            snprintf(u->nodename, sizeof(u->nodename), "localhost");
#if defined(__aarch64__)
            snprintf(u->machine, sizeof(u->machine), "aarch64");
#elif defined(__arm__)
            snprintf(u->machine, sizeof(u->machine), "armv8l");
#endif
            if (g_build_utc > 86400) {
                time_t kt = (time_t)(g_build_utc - 86400);
                struct tm ktm;
                if (gmtime_r(&kt, &ktm)) {
                    char kdate[48];
                    strftime(kdate, sizeof(kdate), "%a %b %d %H:%M:%S UTC %Y", &ktm);
                    snprintf(u->version, sizeof(u->version), "#1 SMP PREEMPT %s", kdate);
                }
            }
        }
        return ret;
    }

    if (nr == __NR_openat || nr == __NR_faccessat || nr == STEALTH_NR_FSTATAT || nr == __NR_readlinkat) {
        const char *path = (const char *)a1;
        if (is_readable_user_ptr(path)) {
            if (is_blocked_stealth_path(path)) {
                return (long)(-ENOENT);
            }
            if (nr == __NR_openat && !g_is_stock && g_spoof_buildprop_path[0] && is_buildprop_path(path)) {
                a1 = (long)g_spoof_buildprop_path;
            } else if (nr == __NR_openat && g_spoof_otacerts_path[0] &&
                       strcmp(path, "/system/etc/security/otacerts.zip") == 0 &&
                       stealth_raw_syscall6(__NR_faccessat, AT_FDCWD, (long)g_spoof_otacerts_path, R_OK, 0, 0, 0) == 0) {
                a1 = (long)g_spoof_otacerts_path;
            }
        }
        return stealth_raw_syscall6(nr, a0, a1, a2, a3, a4, a5);
    }

    return stealth_raw_syscall6(nr, a0, a1, a2, a3, a4, a5);
}

static long stealth_ret_errno(long ret) {
    if ((unsigned long)ret >= (unsigned long)(-4095L)) {
        errno = (int)(-ret);
        return -1;
    }
    return ret;
}

__attribute__((unused)) static long hook_syscall(long nr, long a0, long a1, long a2, long a3, long a4, long a5) {
    return stealth_ret_errno(stealth_dispatch_syscall(nr, a0, a1, a2, a3, a4, a5));
}

static int hook_uname(struct utsname *buf) {
    return (int)stealth_ret_errno(stealth_dispatch_syscall(__NR_uname, (long)buf, 0, 0, 0, 0, 0));
}

static int hook_clock_gettime(clockid_t clk_id, struct timespec *tp) {
    long ret = stealth_raw_syscall6(__NR_clock_gettime, (long)clk_id, (long)tp, 0, 0, 0, 0);
    if (ret == 0 && tp != NULL && !g_kernel_shifts_boottime && g_uptime_off_sec > 0) {
        if (clk_id == CLOCK_BOOTTIME
#ifdef CLOCK_BOOTTIME_ALARM
            || clk_id == CLOCK_BOOTTIME_ALARM
#endif
        ) {
            tp->tv_sec += (time_t)g_uptime_off_sec;
        }
    }
    return (int)stealth_ret_errno(ret);
}

__attribute__((unused)) static int hook_access(const char *p, int mode) {
    return (int)stealth_ret_errno(stealth_dispatch_syscall(__NR_faccessat, AT_FDCWD, (long)p, mode, 0, 0, 0));
}

__attribute__((unused)) static int hook_faccessat(int dfd, const char *p, int mode, int flags) {
    return (int)stealth_ret_errno(stealth_dispatch_syscall(__NR_faccessat, dfd, (long)p, mode, flags, 0, 0));
}

__attribute__((unused)) static int hook_stat(const char *p, struct stat *st) {
    return (int)stealth_ret_errno(stealth_dispatch_syscall(STEALTH_NR_FSTATAT, AT_FDCWD, (long)p, (long)st, 0, 0, 0));
}

__attribute__((unused)) static int hook_lstat(const char *p, struct stat *st) {
    return (int)stealth_ret_errno(stealth_dispatch_syscall(STEALTH_NR_FSTATAT, AT_FDCWD, (long)p, (long)st, AT_SYMLINK_NOFOLLOW, 0, 0));
}

__attribute__((unused)) static int hook_fstatat(int dfd, const char *p, struct stat *st, int flags) {
    return (int)stealth_ret_errno(stealth_dispatch_syscall(STEALTH_NR_FSTATAT, dfd, (long)p, (long)st, flags, 0, 0));
}

__attribute__((unused)) static ssize_t hook_readlinkat(int dfd, const char *p, char *buf, size_t sz) {
    return (ssize_t)stealth_ret_errno(stealth_dispatch_syscall(__NR_readlinkat, dfd, (long)p, (long)buf, (long)sz, 0, 0));
}

__attribute__((unused)) static int hook_openat(int dfd, const char *p, int flags, mode_t mode) {
    return (int)stealth_ret_errno(stealth_dispatch_syscall(__NR_openat, dfd, (long)p, flags, mode, 0, 0));
}

static int hook___open_2(const char *p, int flags) {
    return (int)stealth_ret_errno(stealth_dispatch_syscall(__NR_openat, AT_FDCWD, (long)p, flags, 0, 0, 0));
}

static int parse_fopen_flags(const char *mode) {
    if (!mode || !mode[0]) return -1;
    int flags = 0;
    int plus = (strchr(mode, '+') != NULL);
    switch (mode[0]) {
        case 'r': flags = plus ? O_RDWR : O_RDONLY; break;
        case 'w': flags = (plus ? O_RDWR : O_WRONLY) | O_CREAT | O_TRUNC; break;
        case 'a': flags = (plus ? O_RDWR : O_WRONLY) | O_CREAT | O_APPEND; break;
        default: return -1;
    }
    if (strchr(mode, 'e') != NULL) flags |= O_CLOEXEC;
    return flags;
}

static FILE *hook_fopen(const char *path, const char *mode) {
    int flags = parse_fopen_flags(mode);
    if (flags < 0) {
        errno = EINVAL;
        return NULL;
    }
    long fd = stealth_dispatch_syscall(__NR_openat, AT_FDCWD, (long)path, flags, 0666, 0, 0);
    if ((unsigned long)fd >= (unsigned long)(-4095L)) {
        errno = (int)(-fd);
        return NULL;
    }
    FILE *fp = fdopen((int)fd, mode);
    if (!fp) {
        int saved = errno;
        stealth_raw_syscall6(__NR_close, fd, 0, 0, 0, 0, 0);
        errno = saved;
    }
    return fp;
}

int stealth_prop_init(const char *conf_path) {
    pthread_mutex_lock(&g_lock);
    bool loaded_from_kernel = false;
    if (conf_path && conf_path[0]) {
        snprintf(g_conf_path, sizeof(g_conf_path), "%s", conf_path);
        if (!load_conf_file(conf_path)) {
            static char kconf_buf[16384];
            if (load_conf_from_kernel_prctl(kconf_buf, sizeof(kconf_buf), NULL)) {
                loaded_from_kernel = true;
            } else {
                g_conf_path[0] = 0;
                pthread_mutex_unlock(&g_lock);
                return 0;
            }
        }
    } else {
        static char kconf_buf[16384];
        if (!load_conf_from_kernel_prctl(kconf_buf, sizeof(kconf_buf), NULL)) {
            pthread_mutex_unlock(&g_lock);
            return 0;
        }
        loaded_from_kernel = true;
    }
    {
        uint64_t koff = 0;
        uint32_t kflags = 0;
        long pr = stealth_raw_syscall6(__NR_prctl, (long)0x53544C52UL, (long)&koff, (long)&kflags, 0, 0, 0);
        g_kernel_shifts_boottime = (pr == 0 && (kflags & 1U) != 0);
    }
    if (!g_hooked && g_ov_count > 0) {
        void *sym_get = dlsym(RTLD_DEFAULT, "__system_property_get");
        void *sym_find = dlsym(RTLD_DEFAULT, "__system_property_find");
        void *sym_rd  = dlsym(RTLD_DEFAULT, "__system_property_read");
        void *sym_rcb = dlsym(RTLD_DEFAULT, "__system_property_read_callback");
        void *sym_execve = dlsym(RTLD_DEFAULT, "execve");
        void *sym_getenv = dlsym(RTLD_DEFAULT, "getenv");
        void *sym_uname = dlsym(RTLD_DEFAULT, "uname");
        void *sym_clk = dlsym(RTLD_DEFAULT, "clock_gettime");
        void *sym_open_2 = dlsym(RTLD_DEFAULT, "__open_2");
        void *sym_fopen = dlsym(RTLD_DEFAULT, "fopen");
        void *this1 = NULL, *this_find = NULL, *this2 = NULL, *this3 = NULL;
        uintptr_t tgt_get = 0, tgt_find = 0, tgt_rd = 0, tgt_rcb = 0;
        if (sym_get && decode_wrapper_stub((uintptr_t)sym_get, 8, &this1, &tgt_get)) {
            g_sysprop_this = this1;
            g_orig_get_impl = (sysprop_get_impl_t)tgt_get;
            patch_arm64_abs_jmp((uintptr_t)sym_get, (uintptr_t)hook_sysprop_get);
        }
        if (sym_find && decode_wrapper_stub((uintptr_t)sym_find, 8, &this_find, &tgt_find)) {
            if (!g_sysprop_this) g_sysprop_this = this_find;
            g_orig_find_impl = (sysprop_find_impl_t)tgt_find;
            patch_arm64_abs_jmp((uintptr_t)sym_find, (uintptr_t)hook_sysprop_find);
        }
        if (sym_rd && decode_wrapper_stub((uintptr_t)sym_rd, 8, &this2, &tgt_rd)) {
            if (!g_sysprop_this) g_sysprop_this = this2;
            g_orig_read_impl = (sysprop_read_impl_t)tgt_rd;
            patch_arm64_abs_jmp((uintptr_t)sym_rd, (uintptr_t)hook_sysprop_read);
        }
        if (sym_rcb && decode_wrapper_stub((uintptr_t)sym_rcb, 8, &this3, &tgt_rcb)) {
            if (!g_sysprop_this) g_sysprop_this = this3;
            g_orig_readcb_impl = (sysprop_readcb_impl_t)tgt_rcb;
            patch_arm64_abs_jmp((uintptr_t)sym_rcb, (uintptr_t)hook_sysprop_readcb);
        }
        if (sym_execve) {
            patch_arm64_abs_jmp((uintptr_t)sym_execve, (uintptr_t)hook_execve);
        }
        if (sym_getenv) patch_arm64_abs_jmp((uintptr_t)sym_getenv, (uintptr_t)hook_getenv);
        if (sym_uname) patch_arm64_abs_jmp((uintptr_t)sym_uname, (uintptr_t)hook_uname);
        if (sym_clk) patch_arm64_abs_jmp((uintptr_t)sym_clk, (uintptr_t)hook_clock_gettime);
        if (sym_open_2) patch_arm64_abs_jmp((uintptr_t)sym_open_2, (uintptr_t)hook___open_2);
        if (sym_fopen) patch_arm64_abs_jmp((uintptr_t)sym_fopen, (uintptr_t)hook_fopen);
        g_hooked = true;
    }
    if (g_conf_path[0] && !loaded_from_kernel) write_spoof_buildprop_file(g_conf_path);
    pthread_mutex_unlock(&g_lock);
    return g_ov_count;
}

__attribute__((constructor))
static void stealth_auto_ctor(void) {
    // Check raw environ directly so we can read ANDROID_PROP_COMPAT_CFG and immediately scrub it + LD_PRELOAD
    const char *env_conf = NULL;
    static char ctor_cfg[256];
    if (environ) {
        for (int i = 0; environ[i]; i++) {
            if (strncmp(environ[i], "ANDROID_PROP_COMPAT_CFG=", 24) == 0) {
                snprintf(ctor_cfg, sizeof(ctor_cfg), "%s", environ[i] + 24);
                env_conf = ctor_cfg;
                break;
            }
        }
    }
    if (env_conf && env_conf[0] && access(env_conf, R_OK) == 0) {
        unsetenv("LD_PRELOAD");
        unsetenv("ANDROID_PROP_COMPAT_CFG");
        stealth_prop_init(env_conf);
        return;
    }

    char cmd[128] = {0};
    FILE *f = fopen("/proc/self/cmdline", "r");
    if (!f) return;
    size_t r = fread(cmd, 1, sizeof(cmd) - 1, f);
    fclose(f);
    if (r == 0) return;
    cmd[r] = 0;
    char *colon = strchr(cmd, ':');
    if (colon) *colon = 0;
    if (cmd[0] == 0) return;

    char path[256];
    snprintf(path, sizeof(path), "/data/data/%s/.stealth_profile.conf", cmd);
    if (access(path, R_OK) == 0) {
        stealth_prop_init(path);
    } else {
        stealth_prop_init(NULL);
    }
}

JNIEXPORT jstring JNICALL
Java_android_app_StealthProfileHook_nativeReadKernelConf(JNIEnv *env, jclass clazz) {
    (void)clazz;
    char kconf_buf[16384];
    long n = stealth_raw_syscall6(__NR_prctl, (long)0x53544C54UL,
                                  (long)kconf_buf, (long)sizeof(kconf_buf), 0, 0, 0);
    if (n <= 0 || (size_t)n >= sizeof(kconf_buf)) return NULL;
    kconf_buf[n] = 0;
    return (*env)->NewStringUTF(env, kconf_buf);
}

JNIEXPORT jint JNICALL
Java_android_app_StealthProfileHook_nativeApplyConfig(JNIEnv *env, jclass clazz, jstring jpath) {
    (void)clazz;
    if (!jpath) return -1;
    const char *path = (*env)->GetStringUTFChars(env, jpath, NULL);
    if (!path) return -1;
    int cnt = stealth_prop_init(path);
    (*env)->ReleaseStringUTFChars(env, jpath, path);
    if (cnt > 0 && !g_is_stock && g_has_media_drm_id) {
        hook_mediadrm(env);
    }
    return (jint)cnt;
}
