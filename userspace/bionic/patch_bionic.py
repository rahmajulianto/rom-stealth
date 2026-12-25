#!/usr/bin/env python3
"""
Patches Bionic SystemProperties implementation (NOT the thin __system_property_* C stubs)
so native libc/Reflection/getprop all agree on USB/ADB + custom-ROM prop hiding for user apps
while preserving libandroid_prop_compat.so's ARM64 wrapper-stub decoding.
"""

from typing import List

from tools_common import AospEnvironment, PatchResult, apply_anchor_variants, audit_marker


REF = "userspace/patches/reference-aosp10/bionic_system_properties.patch"


def apply_bionic(env: AospEnvironment, dry_run: bool = False) -> List[PatchResult]:
    if not env.bionic_sysprop_cpp:
        return [PatchResult("bionic", "bionic/libc/system_properties/system_properties.cpp", "MISSING", "Not found", REF)]
    p = env.bionic_sysprop_cpp
    res: List[PatchResult] = []

    res.append(apply_anchor_variants(
        p,
        "bionic.helpers",
        "rom_stealth_is_user_app",
        [
            (
                "aosp10..14-serial-macros",
                "#define SERIAL_DIRTY(serial) ((serial)&1)\n#define SERIAL_VALUE_LEN(serial) ((serial) >> 24)",
                """#define SERIAL_DIRTY(serial) ((serial)&1)
#define SERIAL_VALUE_LEN(serial) ((serial) >> 24)

namespace {
inline bool rom_stealth_is_user_app() {
  return (getuid() % 100000) >= 10000;
}

inline bool rom_stealth_is_hidden_prop(const char* name) {
  if (!name) return false;
  return strncmp(name, "ro.nad.", 7) == 0 ||
         strncmp(name, "ro.lineage.", 11) == 0 ||
         strncmp(name, "ro.du.", 6) == 0 ||
         strncmp(name, "persist.sys.du.", 15) == 0 ||
         strcmp(name, "ro.modversion") == 0 ||
         strcmp(name, "init.svc.sys_cfg_sync") == 0;
}

inline const char* rom_stealth_spoof_prop(const char* name) {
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
  return nullptr;
}
}  // namespace""",
            ),
        ],
        dry_run=dry_run,
        reference_patch=REF,
    ))

    res.append(apply_anchor_variants(
        p,
        "bionic.Find",
        "if (rom_stealth_is_user_app() && rom_stealth_is_hidden_prop(name))",
        [
            (
                "aosp10..14-Find",
                "const prop_info* SystemProperties::Find(const char* name) {\n  if (!initialized_) {\n    return nullptr;\n  }",
                "const prop_info* SystemProperties::Find(const char* name) {\n  if (!initialized_) {\n    return nullptr;\n  }\n  if (rom_stealth_is_user_app() && rom_stealth_is_hidden_prop(name)) {\n    return nullptr;\n  }",
            ),
        ],
        dry_run=dry_run,
        reference_patch=REF,
    ))

    res.append(apply_anchor_variants(
        p,
        "bionic.Read",
        "if (pi != nullptr && rom_stealth_is_user_app())",
        [
            (
                "aosp10..14-Read",
                "int SystemProperties::Read(const prop_info* pi, char* name, char* value) {\n  while (true) {",
                """int SystemProperties::Read(const prop_info* pi, char* name, char* value) {
  if (pi != nullptr && rom_stealth_is_user_app()) {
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
  }
  while (true) {""",
            ),
        ],
        dry_run=dry_run,
        reference_patch=REF,
    ))

    res.append(apply_anchor_variants(
        p,
        "bionic.ReadCallback",
        "if (pi != nullptr && callback != nullptr && rom_stealth_is_user_app())",
        [
            (
                "aosp10..14-ReadCallback",
                "void SystemProperties::ReadCallback(const prop_info* pi,\n                                    void (*callback)(void* cookie, const char* name,\n                                                     const char* value, uint32_t serial),\n                                    void* cookie) {\n  // Read only properties don't need to copy the value to a temporary buffer, since it can never\n  // change.\n  if (is_read_only(pi->name)) {",
                """void SystemProperties::ReadCallback(const prop_info* pi,
                                    void (*callback)(void* cookie, const char* name,
                                                     const char* value, uint32_t serial),
                                    void* cookie) {
  if (pi != nullptr && callback != nullptr && rom_stealth_is_user_app()) {
    if (rom_stealth_is_hidden_prop(pi->name)) {
      callback(cookie, pi->name, "", Serial(pi));
      return;
    }
    const char* spoof = rom_stealth_spoof_prop(pi->name);
    if (spoof != nullptr) {
      callback(cookie, pi->name, spoof, Serial(pi));
      return;
    }
  }
  // Read only properties don't need to copy the value to a temporary buffer, since it can never
  // change.
  if (is_read_only(pi->name)) {""",
            ),
        ],
        dry_run=dry_run,
        reference_patch=REF,
    ))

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
        audit_marker(p, "bionic.helpers", "rom_stealth_spoof_prop"),
        audit_marker(p, "bionic.ReadCallback", "if (pi != nullptr && callback != nullptr && rom_stealth_is_user_app())"),
        audit_marker(p, "bionic.Foreach", "struct rom_stealth_foreach_ctx"),
    ]
