#!/usr/bin/env python3
"""
Patches Bionic SystemProperties implementation (NOT the thin __system_property_* C stubs)
for Android 10-14+ (both 32-bit ARM and 64-bit ARM64, both libc.so and static libc.a):
- Filters custom-ROM & USB/ADB properties for all user apps (uid >= 10000).
- Zero-trampoline per-profile property spoofing loaded directly from /data/data/<pkg>/.stealth_sprop
  via kernel prctl(0x53544C51U) (covers 32-bit, 64-bit, early Zygote/init_array, and child getprop
  processes without LD_PRELOAD) with /proc/self/cmdline fallback for userspace-only installs.
- Enforces cross-OEM property hiding (MIUI/Samsung/Oplus/vivo/Huawei) directly inside Bionic.
- Preserves ro.board.platform in Bionic so native GPU/gralloc/EGL/media HALs never crash,
  and preserves libandroid_prop_compat.so's ARM64 wrapper-stub decoding.
"""

from typing import List

from tools_common import AospEnvironment, PatchResult, apply_anchor_variants, audit_marker


REF = "userspace/patches/reference-aosp10/bionic_system_properties.patch"

BIONIC_HELPERS_BLOCK = """#define SERIAL_DIRTY(serial) ((serial)&1)
#define SERIAL_VALUE_LEN(serial) ((serial) >> 24)

namespace {
constexpr int kRsMaxOverrides = 256;
constexpr size_t kRsKeyMax = 96;
constexpr size_t kRsFullValMax = 256;

struct alignas(4) RomStealthPropEntry {
  uint32_t serial;
  char value[PROP_VALUE_MAX];
  char name[kRsKeyMax];
  char full_value[kRsFullValMax];
};
static_assert(offsetof(RomStealthPropEntry, serial) == 0, "serial offset must match prop_info");
static_assert(offsetof(RomStealthPropEntry, value) == 4, "value offset must match prop_info");
static_assert(offsetof(RomStealthPropEntry, name) == 96, "name offset must match prop_info");

static atomic_int g_rs_state;  // 0=uninit, 1=loading, 2=ready (BSS zero-init, no global ctor)
static atomic_int g_rs_pid;
static atomic_int g_rs_count;
static char g_rs_brand[32] = {0};
static RomStealthPropEntry g_rs_entries[kRsMaxOverrides];

inline bool rom_stealth_is_user_app() {
  return (getuid() % 100000) >= 10000;
}

static bool rom_stealth_is_transient_cmdline(const char* cmd) {
  if (!cmd || !cmd[0]) return true;
  if (strcmp(cmd, "zygote") == 0 || strcmp(cmd, "zygote64") == 0 ||
      strcmp(cmd, "<pre-initialized>") == 0 ||
      strncmp(cmd, "webview_zygote", 14) == 0 ||
      strncmp(cmd, "usap", 4) == 0) {
    return true;
  }
  return false;
}

static void rom_stealth_add_entry(int& count, const char* key, size_t klen,
                                  const char* val, size_t vlen) {
  if (!key || klen == 0 || klen >= kRsKeyMax || !val || vlen == 0) return;
  // Never override ro.board.platform in libc so native gralloc/EGL/Vulkan/media HALs stay safe.
  if (klen == 17 && memcmp(key, "ro.board.platform", 17) == 0) return;
  size_t full_len = vlen < (kRsFullValMax - 1) ? vlen : (kRsFullValMax - 1);
  size_t short_len = vlen < (PROP_VALUE_MAX - 1) ? vlen : (PROP_VALUE_MAX - 1);

  if (klen == 16 && memcmp(key, "ro.product.brand", 16) == 0) {
    size_t bl = short_len < sizeof(g_rs_brand) - 1 ? short_len : sizeof(g_rs_brand) - 1;
    for (size_t i = 0; i < bl; ++i) {
      char c = val[i];
      g_rs_brand[i] = (c >= 'A' && c <= 'Z') ? static_cast<char>(c + 32) : c;
    }
    g_rs_brand[bl] = '\\0';
  }

  for (int i = 0; i < count; ++i) {
    if (strncmp(g_rs_entries[i].name, key, klen) == 0 && g_rs_entries[i].name[klen] == '\\0') {
      memcpy(g_rs_entries[i].value, val, short_len);
      g_rs_entries[i].value[short_len] = '\\0';
      memcpy(g_rs_entries[i].full_value, val, full_len);
      g_rs_entries[i].full_value[full_len] = '\\0';
      g_rs_entries[i].serial = static_cast<uint32_t>(short_len) << 24;
      return;
    }
  }
  if (count >= kRsMaxOverrides) return;
  RomStealthPropEntry& e = g_rs_entries[count++];
  memcpy(e.name, key, klen);
  e.name[klen] = '\\0';
  memcpy(e.value, val, short_len);
  e.value[short_len] = '\\0';
  memcpy(e.full_value, val, full_len);
  e.full_value[full_len] = '\\0';
  e.serial = static_cast<uint32_t>(short_len) << 24;
}

static int rom_stealth_parse_sprop_buf(const char* buf, size_t len) {
  int count = 0;
  size_t pos = 0;
  while (pos < len) {
    size_t line_end = pos;
    while (line_end < len && buf[line_end] != '\\n') ++line_end;
    size_t trimmed_end = line_end;
    while (trimmed_end > pos && (buf[trimmed_end - 1] == '\\r' || buf[trimmed_end - 1] == ' ')) {
      --trimmed_end;
    }
    if (trimmed_end > pos && buf[pos] != '#') {
      const char* eq = static_cast<const char*>(memchr(buf + pos, '=', trimmed_end - pos));
      if (eq != nullptr) {
        size_t klen = static_cast<size_t>(eq - (buf + pos));
        const char* val = eq + 1;
        size_t vlen = static_cast<size_t>((buf + trimmed_end) - val);
        rom_stealth_add_entry(count, buf + pos, klen, val, vlen);
      }
    }
    pos = (line_end < len) ? (line_end + 1) : len;
  }
  return count;
}

static bool rom_stealth_ensure_profile_loaded() {
  if (!rom_stealth_is_user_app()) return false;
  int pid = static_cast<int>(getpid());
  if (atomic_load_explicit(&g_rs_state, memory_order_acquire) == 2 &&
      atomic_load_explicit(&g_rs_pid, memory_order_relaxed) == pid) {
    return true;
  }

  int expected = atomic_load_explicit(&g_rs_state, memory_order_acquire);
  if (expected == 1) return false;
  if (expected == 2 && atomic_load_explicit(&g_rs_pid, memory_order_relaxed) == pid) return true;
  if (!atomic_compare_exchange_strong_explicit(
          &g_rs_state, &expected, 1, memory_order_acq_rel, memory_order_acquire)) {
    return false;
  }

  atomic_store_explicit(&g_rs_count, 0, memory_order_release);
  g_rs_brand[0] = '\\0';
  int new_count = 0;
  bool finalize = true;
  char sprop_path[192];
  sprop_path[0] = '\\0';

  // 1. Primary path: kernel read-only prctl(0x53544C51U) (works at 0ms in 32/64-bit & child getprop)
  long pr = syscall(__NR_prctl, static_cast<uintptr_t>(0x53544C51U),
                    reinterpret_cast<uintptr_t>(sprop_path),
                    static_cast<uintptr_t>(sizeof(sprop_path)),
                    static_cast<uintptr_t>(0), static_cast<uintptr_t>(0));
  if (pr <= 0 || sprop_path[0] != '/') {
    // 2. Fallback for userspace-only installs: derive /data/data/<pkg>/.stealth_sprop from cmdline
    sprop_path[0] = '\\0';
    int cfd = open("/proc/self/cmdline", O_RDONLY | O_CLOEXEC);
    if (cfd >= 0) {
      char cmd[128];
      ssize_t cn = read(cfd, cmd, sizeof(cmd) - 1);
      close(cfd);
      if (cn > 0) {
        cmd[cn] = '\\0';
        for (ssize_t i = 0; i < cn; ++i) {
          if (cmd[i] == ':' || cmd[i] == '\\0') {
            cmd[i] = '\\0';
            break;
          }
        }
        if (rom_stealth_is_transient_cmdline(cmd)) {
          finalize = false;
        } else if (strchr(cmd, '.') != nullptr) {
          static constexpr char kPrefix[] = "/data/data/";
          static constexpr char kSuffix[] = "/.stealth_sprop";
          size_t clen = strlen(cmd);
          if (sizeof(kPrefix) - 1 + clen + sizeof(kSuffix) <= sizeof(sprop_path)) {
            memcpy(sprop_path, kPrefix, sizeof(kPrefix) - 1);
            memcpy(sprop_path + sizeof(kPrefix) - 1, cmd, clen);
            memcpy(sprop_path + sizeof(kPrefix) - 1 + clen, kSuffix, sizeof(kSuffix));
          }
        }
      } else {
        finalize = false;
      }
    }
  }

  if (sprop_path[0] == '/') {
    int fd = open(sprop_path, O_RDONLY | O_CLOEXEC);
    if (fd >= 0) {
      static char sprop_buf[32768];
      size_t total = 0;
      while (total < sizeof(sprop_buf) - 1) {
        ssize_t n = read(fd, sprop_buf + total, sizeof(sprop_buf) - 1 - total);
        if (n <= 0) break;
        total += static_cast<size_t>(n);
      }
      close(fd);
      sprop_buf[total] = '\\0';
      if (total > 0) {
        new_count = rom_stealth_parse_sprop_buf(sprop_buf, total);
      }
    } else {
      // Isolated processes (UID 90000-99999) cannot open /data/data/<pkg>/.stealth_sprop directly.
      static char sprop_kbuf[32768];
      long kn = syscall(__NR_prctl, static_cast<uintptr_t>(0x53544C53U),
                        reinterpret_cast<uintptr_t>(sprop_kbuf),
                        static_cast<uintptr_t>(sizeof(sprop_kbuf)),
                        static_cast<uintptr_t>(0), static_cast<uintptr_t>(0));
      if (kn > 0 && static_cast<size_t>(kn) < sizeof(sprop_kbuf)) {
        sprop_kbuf[kn] = '\\0';
        new_count = rom_stealth_parse_sprop_buf(sprop_kbuf, static_cast<size_t>(kn));
      }
    }
  }

  atomic_store_explicit(&g_rs_count, new_count, memory_order_release);
  atomic_store_explicit(&g_rs_pid, pid, memory_order_relaxed);
  atomic_store_explicit(&g_rs_state, finalize ? 2 : 0, memory_order_release);
  return finalize;
}

inline bool rom_stealth_is_fake_pi(const prop_info* pi) {
  uintptr_t p = reinterpret_cast<uintptr_t>(pi);
  uintptr_t base = reinterpret_cast<uintptr_t>(&g_rs_entries[0]);
  uintptr_t end = reinterpret_cast<uintptr_t>(&g_rs_entries[kRsMaxOverrides]);
  return p >= base && p < end;
}

inline const RomStealthPropEntry* rom_stealth_lookup_entry(const char* name) {
  if (!name || !name[0]) return nullptr;
  if (!rom_stealth_ensure_profile_loaded()) return nullptr;
  int cnt = atomic_load_explicit(&g_rs_count, memory_order_acquire);
  if (cnt <= 0) return nullptr;
  for (int i = 0; i < cnt; ++i) {
    if (strcmp(g_rs_entries[i].name, name) == 0) {
      return &g_rs_entries[i];
    }
  }
  return nullptr;
}

inline bool rom_stealth_is_hidden_prop(const char* name) {
  if (!name) return false;
  if (strncmp(name, "ro.nad.", 7) == 0 ||
      strncmp(name, "ro.lineage.", 11) == 0 ||
      strncmp(name, "ro.du.", 6) == 0 ||
      strncmp(name, "persist.sys.du.", 15) == 0 ||
      strcmp(name, "ro.modversion") == 0 ||
      strcmp(name, "init.svc.sys_cfg_sync") == 0) {
    return true;
  }
  if (!rom_stealth_ensure_profile_loaded() || !g_rs_brand[0]) return false;
  bool tgt_xiaomi = (strcmp(g_rs_brand, "xiaomi") == 0 ||
                     strcmp(g_rs_brand, "redmi") == 0 ||
                     strcmp(g_rs_brand, "poco") == 0);
  bool tgt_samsung = (strcmp(g_rs_brand, "samsung") == 0);
  bool tgt_oplus = (strcmp(g_rs_brand, "oppo") == 0 ||
                    strcmp(g_rs_brand, "realme") == 0 ||
                    strcmp(g_rs_brand, "oneplus") == 0);
  bool tgt_vivo = (strcmp(g_rs_brand, "vivo") == 0 ||
                   strcmp(g_rs_brand, "iqoo") == 0);
  bool tgt_huawei = (strcmp(g_rs_brand, "huawei") == 0 ||
                     strcmp(g_rs_brand, "honor") == 0);

  if (!tgt_xiaomi && (strncmp(name, "ro.ril.miui.", 12) == 0 ||
                      strncmp(name, "ro.miui.", 8) == 0 ||
                      strncmp(name, "ro.mi.os.", 9) == 0 ||
                      strncmp(name, "persist.sys.miui.", 17) == 0 ||
                      strncmp(name, "ro.vendor.miui.", 15) == 0)) {
    return true;
  }
  if (!tgt_samsung && (strncmp(name, "ro.csc.", 7) == 0 ||
                       strncmp(name, "ro.samsung.", 11) == 0 ||
                       strncmp(name, "ro.build.version.oneui", 22) == 0 ||
                       strncmp(name, "ro.boot.knox", 12) == 0 ||
                       strncmp(name, "ro.security.vaultkeeper", 23) == 0)) {
    return true;
  }
  if (!tgt_oplus && (strncmp(name, "ro.oplus.", 9) == 0 ||
                     strncmp(name, "ro.oppo.", 8) == 0 ||
                     strncmp(name, "ro.vendor.oplus.", 16) == 0 ||
                     strncmp(name, "ro.build.version.oplusrom", 25) == 0 ||
                     strncmp(name, "ro.build.version.opporom", 24) == 0 ||
                     strncmp(name, "ro.realme.", 10) == 0)) {
    return true;
  }
  if (!tgt_vivo && (strncmp(name, "ro.vivo.", 8) == 0 ||
                    strncmp(name, "persist.vivo.", 13) == 0)) {
    return true;
  }
  if (!tgt_huawei && (strncmp(name, "ro.huawei.", 10) == 0 ||
                      strncmp(name, "ro.hw.", 6) == 0 ||
                      strncmp(name, "ro.build.version.emui", 21) == 0 ||
                      strncmp(name, "ro.build.version.magic", 22) == 0 ||
                      strncmp(name, "ro.config.hw_", 13) == 0)) {
    return true;
  }
  if (strncmp(name, "ro.gn.", 6) == 0 ||
      strncmp(name, "ro.smartisan.", 13) == 0 ||
      strncmp(name, "ro.lenovo.", 10) == 0 ||
      strncmp(name, "ro.letv.", 8) == 0 ||
      strncmp(name, "ro.yunos.", 9) == 0 ||
      strncmp(name, "ro.aliyun.", 10) == 0 ||
      strncmp(name, "ro.sys.aliyun.", 14) == 0) {
    return true;
  }
  return false;
}

inline const char* rom_stealth_spoof_prop(const char* name, bool allow_long = false) {
  if (!name) return nullptr;
  if (strcmp(name, "sys.usb.config") == 0 ||
      strcmp(name, "sys.usb.state") == 0 ||
      strcmp(name, "persist.sys.usb.config") == 0) {
    return "mtp";
  }
  if (strcmp(name, "sys.usb.ffs.ready") == 0) {
    return "0";
  }
  if (strcmp(name, "init.svc.adbd") == 0 ||
      strcmp(name, "init.svc.adb_root") == 0) {
    return "stopped";
  }
  const RomStealthPropEntry* e = rom_stealth_lookup_entry(name);
  if (!e) return nullptr;
  return allow_long ? e->full_value : e->value;
}
}  // namespace"""


def apply_bionic(env: AospEnvironment, dry_run: bool = False) -> List[PatchResult]:
    if not env.bionic_sysprop_cpp:
        return [PatchResult("bionic", "bionic/libc/system_properties/system_properties.cpp", "MISSING", "Not found", REF)]
    p = env.bionic_sysprop_cpp
    res: List[PatchResult] = []

    # 0. Ensure required low-level POSIX headers exist (static libc.a + libc.so safe)
    res.append(apply_anchor_variants(
        p,
        "bionic.includes",
        "#include <sys/syscall.h>",
        [
            (
                "aosp10..14-after-unistd",
                "#include <unistd.h>",
                "#include <fcntl.h>\n#include <stddef.h>\n#include <sys/syscall.h>\n#include <unistd.h>",
            ),
            (
                "synthetic-before-serial-macros",
                "#define SERIAL_DIRTY(serial) ((serial)&1)",
                "#include <fcntl.h>\n#include <stddef.h>\n#include <sys/syscall.h>\n#include <unistd.h>\n\n#define SERIAL_DIRTY(serial) ((serial)&1)",
            ),
        ],
        dry_run=dry_run,
        reference_patch=REF,
    ))

    # 1. Per-profile + USB/ADB + cross-OEM helpers
    res.append(apply_anchor_variants(
        p,
        "bionic.helpers",
        "rom_stealth_ensure_profile_loaded",
        [
            (
                "aosp10..14-serial-macros",
                "#define SERIAL_DIRTY(serial) ((serial)&1)\n#define SERIAL_VALUE_LEN(serial) ((serial) >> 24)",
                BIONIC_HELPERS_BLOCK,
            ),
        ],
        dry_run=dry_run,
        reference_patch=REF,
    ))

    # 2. SystemProperties::Find: hide OEM/ROM props and synthesize layout-compatible prop_info for spoofed keys
    res.append(apply_anchor_variants(
        p,
        "bionic.Find",
        "/* rom_stealth_bionic_find */",
        [
            (
                "aosp10..14-Find-real",
                """const prop_info* SystemProperties::Find(const char* name) {
  if (!initialized_) {
    return nullptr;
  }

  prop_area* pa = contexts_->GetPropAreaForName(name);
  if (!pa) {
    async_safe_format_log(ANDROID_LOG_WARN, "libc", "Access denied finding property \\"%s\\"", name);
    return nullptr;
  }

  return pa->find(name);
}""",
                """const prop_info* SystemProperties::Find(const char* name) {
  if (!initialized_) {
    return nullptr;
  }
  /* rom_stealth_bionic_find */
  if (rom_stealth_is_user_app()) {
    if (rom_stealth_is_hidden_prop(name)) {
      return nullptr;
    }
    const RomStealthPropEntry* rs_e = rom_stealth_lookup_entry(name);
    if (rs_e != nullptr) {
      return reinterpret_cast<const prop_info*>(rs_e);
    }
  }

  prop_area* pa = contexts_->GetPropAreaForName(name);
  if (!pa) {
    async_safe_format_log(ANDROID_LOG_WARN, "libc", "Access denied finding property \\"%s\\"", name);
    return nullptr;
  }

  return pa->find(name);
}""",
            ),
            (
                "aosp10..14-Find-entry",
                "const prop_info* SystemProperties::Find(const char* name) {\n  if (!initialized_) {\n    return nullptr;\n  }",
                """const prop_info* SystemProperties::Find(const char* name) {
  if (!initialized_) {
    return nullptr;
  }
  /* rom_stealth_bionic_find */
  if (rom_stealth_is_user_app()) {
    if (rom_stealth_is_hidden_prop(name)) {
      return nullptr;
    }
    const RomStealthPropEntry* rs_e = rom_stealth_lookup_entry(name);
    if (rs_e != nullptr) {
      return reinterpret_cast<const prop_info*>(rs_e);
    }
  }""",
            ),
        ],
        dry_run=dry_run,
        reference_patch=REF,
    ))

    # 3. SystemProperties::Read (supports A10-11 while(true) AND A12-14 ReadMutablePropertyValue)
    read_guard = """  if (pi != nullptr && rom_stealth_is_user_app()) {
    if (rom_stealth_is_fake_pi(pi)) {
      const auto* rs_e = reinterpret_cast<const RomStealthPropEntry*>(pi);
      if (name != nullptr) strlcpy(name, rs_e->name, PROP_NAME_MAX);
      size_t slen = strlen(rs_e->value);
      if (value != nullptr) memcpy(value, rs_e->value, slen + 1);
      return static_cast<int>(slen);
    }
    if (rom_stealth_is_hidden_prop(pi->name)) {
      if (name != nullptr) strlcpy(name, pi->name, PROP_NAME_MAX);
      if (value != nullptr) value[0] = '\\0';
      return 0;
    }
    const char* spoof = rom_stealth_spoof_prop(pi->name);
    if (spoof != nullptr) {
      if (name != nullptr) strlcpy(name, pi->name, PROP_NAME_MAX);
      size_t slen = strlen(spoof);
      if (value != nullptr) memcpy(value, spoof, slen + 1);
      return static_cast<int>(slen);
    }
  }"""
    res.append(apply_anchor_variants(
        p,
        "bionic.Read",
        "rom_stealth_is_fake_pi(pi)",
        [
            (
                "aosp10..11-Read",
                "int SystemProperties::Read(const prop_info* pi, char* name, char* value) {\n  while (true) {",
                "int SystemProperties::Read(const prop_info* pi, char* name, char* value) {\n" + read_guard + "\n  while (true) {",
            ),
            (
                "aosp12..14-Read",
                "int SystemProperties::Read(const prop_info* pi, char* name, char* value) {\n  uint32_t serial = ReadMutablePropertyValue(pi, value);",
                "int SystemProperties::Read(const prop_info* pi, char* name, char* value) {\n" + read_guard + "\n  uint32_t serial = ReadMutablePropertyValue(pi, value);",
            ),
        ],
        dry_run=dry_run,
        reference_patch=REF,
    ))

    # 4. SystemProperties::ReadCallback (supports A10-11 AND A12-14 comment variants)
    rcb_guard = """  if (pi != nullptr && callback != nullptr && rom_stealth_is_user_app()) {
    if (rom_stealth_is_fake_pi(pi)) {
      const auto* rs_e = reinterpret_cast<const RomStealthPropEntry*>(pi);
      callback(cookie, rs_e->name, rs_e->full_value, rs_e->serial);
      return;
    }
    if (rom_stealth_is_hidden_prop(pi->name)) {
      callback(cookie, pi->name, "", Serial(pi));
      return;
    }
    const char* spoof = rom_stealth_spoof_prop(pi->name, true);
    if (spoof != nullptr) {
      callback(cookie, pi->name, spoof, Serial(pi));
      return;
    }
  }"""
    res.append(apply_anchor_variants(
        p,
        "bionic.ReadCallback",
        "if (pi != nullptr && callback != nullptr && rom_stealth_is_user_app())",
        [
            (
                "aosp10..11-ReadCallback",
                "void SystemProperties::ReadCallback(const prop_info* pi,\n                                    void (*callback)(void* cookie, const char* name,\n                                                     const char* value, uint32_t serial),\n                                    void* cookie) {\n  // Read only properties don't need to copy the value to a temporary buffer, since it can never\n  // change.\n  if (is_read_only(pi->name)) {",
                "void SystemProperties::ReadCallback(const prop_info* pi,\n                                    void (*callback)(void* cookie, const char* name,\n                                                     const char* value, uint32_t serial),\n                                    void* cookie) {\n" + rcb_guard + "\n  // Read only properties don't need to copy the value to a temporary buffer, since it can never\n  // change.\n  if (is_read_only(pi->name)) {",
            ),
            (
                "aosp12..14-ReadCallback",
                "void SystemProperties::ReadCallback(const prop_info* pi,\n                                    void (*callback)(void* cookie, const char* name,\n                                                     const char* value, uint32_t serial),\n                                    void* cookie) {\n  // Read only properties don't need to copy the value to a temporary buffer, since it can never\n  // change.  We use relaxed memory order on the serial load for the same reason.\n  if (is_read_only(pi->name)) {",
                "void SystemProperties::ReadCallback(const prop_info* pi,\n                                    void (*callback)(void* cookie, const char* name,\n                                                     const char* value, uint32_t serial),\n                                    void* cookie) {\n" + rcb_guard + "\n  // Read only properties don't need to copy the value to a temporary buffer, since it can never\n  // change.  We use relaxed memory order on the serial load for the same reason.\n  if (is_read_only(pi->name)) {",
            ),
        ],
        dry_run=dry_run,
        reference_patch=REF,
    ))

    # 5. SystemProperties::Get
    res.append(apply_anchor_variants(
        p,
        "bionic.Get",
        "int SystemProperties::Get(const char* name, char* value) {\n  if (rom_stealth_is_user_app())",
        [
            (
                "aosp10..14-Get",
                "int SystemProperties::Get(const char* name, char* value) {\n  const prop_info* pi = Find(name);",
                """int SystemProperties::Get(const char* name, char* value) {
  if (rom_stealth_is_user_app()) {
    if (rom_stealth_is_hidden_prop(name)) {
      if (value) value[0] = '\\0';
      return 0;
    }
    const char* spoof = rom_stealth_spoof_prop(name);
    if (spoof != nullptr) {
      size_t slen = strlen(spoof);
      if (value) memcpy(value, spoof, slen + 1);
      return static_cast<int>(slen);
    }
  }
  const prop_info* pi = Find(name);""",
            ),
        ],
        dry_run=dry_run,
        reference_patch=REF,
    ))

    # 6. SystemProperties::Foreach
    res.append(apply_anchor_variants(
        p,
        "bionic.Foreach",
        "struct rom_stealth_foreach_ctx",
        [
            (
                "aosp10..14-Foreach",
                """int SystemProperties::Foreach(void (*propfn)(const prop_info* pi, void* cookie), void* cookie) {
  if (!initialized_) {
    return -1;
  }

  contexts_->ForEach(propfn, cookie);

  return 0;
}""",
                """int SystemProperties::Foreach(void (*propfn)(const prop_info* pi, void* cookie), void* cookie) {
  if (!initialized_) {
    return -1;
  }

  if (rom_stealth_is_user_app() && propfn != nullptr) {
    struct rom_stealth_foreach_ctx {
      void (*fn)(const prop_info*, void*);
      void* ck;
    } ctx{propfn, cookie};
    contexts_->ForEach(
        [](const prop_info* pi, void* c) {
          auto* sc = reinterpret_cast<rom_stealth_foreach_ctx*>(c);
          if (pi != nullptr && rom_stealth_is_hidden_prop(pi->name)) {
            return;
          }
          sc->fn(pi, sc->ck);
        },
        &ctx);
    return 0;
  }

  contexts_->ForEach(propfn, cookie);

  return 0;
}""",
            ),
        ],
        dry_run=dry_run,
        reference_patch=REF,
    ))

    return res


def audit_bionic(env: AospEnvironment) -> List[PatchResult]:
    if not env.bionic_sysprop_cpp:
        return [PatchResult("bionic", "bionic/libc/system_properties/system_properties.cpp", "MISSING", "Not found")]
    p = env.bionic_sysprop_cpp
    return [
        audit_marker(p, "bionic.helpers", "rom_stealth_ensure_profile_loaded"),
        audit_marker(p, "bionic.Find", "rom_stealth_bionic_find"),
        audit_marker(p, "bionic.Read", "rom_stealth_is_fake_pi(pi)"),
        audit_marker(p, "bionic.ReadCallback", "if (pi != nullptr && callback != nullptr && rom_stealth_is_user_app())"),
        audit_marker(p, "bionic.Foreach", "struct rom_stealth_foreach_ctx"),
    ]
