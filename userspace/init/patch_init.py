#!/usr/bin/env python3
"""
Hardens system/core/init/property_service.cpp workaround_snet_properties():
- Never injects ro.build.selinux=0 (avoids System Properties high-risk flag & prop_area hole).
- Only calls property_set() when current value differs, preserving stock initial prop_info
  serials (0) on ro.build.type, ro.build.tags, ro.debuggable, ro.secure.
"""

from typing import List

from tools_common import AospEnvironment, PatchResult, apply_anchor_variants, audit_marker


REF = "userspace/patches/reference-aosp10/init_property_service.patch"


def apply_init(env: AospEnvironment, dry_run: bool = False) -> List[PatchResult]:
    if not env.init_prop_service_cpp:
        return [PatchResult("init", "system/core/init/property_service.cpp", "MISSING", "Not found", REF)]
    p = env.init_prop_service_cpp
    txt = p.read_text(encoding="utf-8", errors="ignore")
    if "workaround_snet_properties" not in txt:
        return [PatchResult("init", str(p), "SKIPPED", "ROM init does not contain workaround_snet_properties (stock init clean)", REF)]

    res = [apply_anchor_variants(
        p,
        "init.snet_serial_safe",
        "android::base::GetProperty(snet_prop_key[i], \"\") != snet_prop_value[i]",
        [
            (
                "nad-lineage-snet-block",
                """\t"ro.system.build.tags",
\t"ro.build.selinux",
\tNULL
};

static const char *snet_prop_value[] = {
\t"locked",
\t"green",
\t"1",
\t"enforcing",
\t"enforcing",
\t"0",
\t"0",
\t"0",
\t"1",
\t"user",
\t"release-keys",
\t"release-keys",
\t"release-keys",
\t"0",
\tNULL
};

static void workaround_snet_properties() {
\tLOG(INFO) << "snet: Hiding sensitive props";

\t// Hide all sensitive props
\tfor (int i = 0; snet_prop_key[i]; ++i) {
\t\tproperty_set(snet_prop_key[i], snet_prop_value[i]);
\t}
}""",
                """\t"ro.system.build.tags",
\tNULL
};

static const char *snet_prop_value[] = {
\t"locked",
\t"green",
\t"1",
\t"enforcing",
\t"enforcing",
\t"0",
\t"0",
\t"0",
\t"1",
\t"user",
\t"release-keys",
\t"release-keys",
\t"release-keys",
\tNULL
};

static void workaround_snet_properties() {
\tLOG(INFO) << "snet: Hiding sensitive props";

\t// Only override properties whose current value actually differs, so user/release-keys
\t// build props keep pristine initial serials (0) instead of bumped serials (2).
\tfor (int i = 0; snet_prop_key[i]; ++i) {
\t\tif (android::base::GetProperty(snet_prop_key[i], "") != snet_prop_value[i]) {
\t\t\tproperty_set(snet_prop_key[i], snet_prop_value[i]);
\t\t}
\t}

\t// Unified bootloader guard: avoid ro.bootloader=unknown on devices omitting androidboot.bootloader
\tstd::string cur_bl = android::base::GetProperty("ro.bootloader", "");
\tif (cur_bl.empty() || cur_bl == "unknown") {
\t\tstd::string dev = android::base::GetProperty("ro.product.device", "");
\t\tstd::string bid = android::base::GetProperty("ro.build.id", "");
\t\tstd::string derived = (!dev.empty() && !bid.empty()) ? (dev + "-" + bid) : "release-boot";
\t\tproperty_set("ro.bootloader", derived.c_str());
\t\tproperty_set("ro.boot.bootloader", derived.c_str());
\t}
}""",
            ),
        ],
        dry_run=dry_run,
        reference_patch=REF,
    )]
    res.append(apply_anchor_variants(
        p,
        "init.bootloader_non_unknown",
        'if (cur_bl.empty() || cur_bl == "unknown")',
        [
            (
                "append-to-existing-serial-safe-snet",
                """\tfor (int i = 0; snet_prop_key[i]; ++i) {
\t\tif (android::base::GetProperty(snet_prop_key[i], "") != snet_prop_value[i]) {
\t\t\tproperty_set(snet_prop_key[i], snet_prop_value[i]);
\t\t}
\t}
}""",
                """\tfor (int i = 0; snet_prop_key[i]; ++i) {
\t\tif (android::base::GetProperty(snet_prop_key[i], "") != snet_prop_value[i]) {
\t\t\tproperty_set(snet_prop_key[i], snet_prop_value[i]);
\t\t}
\t}

\t// Unified bootloader guard: avoid ro.bootloader=unknown on devices omitting androidboot.bootloader
\tstd::string cur_bl = android::base::GetProperty("ro.bootloader", "");
\tif (cur_bl.empty() || cur_bl == "unknown") {
\t\tstd::string dev = android::base::GetProperty("ro.product.device", "");
\t\tstd::string bid = android::base::GetProperty("ro.build.id", "");
\t\tstd::string derived = (!dev.empty() && !bid.empty()) ? (dev + "-" + bid) : "release-boot";
\t\tproperty_set("ro.bootloader", derived.c_str());
\t\tproperty_set("ro.boot.bootloader", derived.c_str());
\t}
}""",
            ),
        ],
        dry_run=dry_run,
        reference_patch=REF,
    ))
    return res


def audit_init(env: AospEnvironment) -> List[PatchResult]:
    if not env.init_prop_service_cpp:
        return [PatchResult("init", "system/core/init/property_service.cpp", "MISSING", "Not found")]
    txt = env.init_prop_service_cpp.read_text(encoding="utf-8", errors="ignore")
    if "workaround_snet_properties" not in txt:
        return [PatchResult("init", str(env.init_prop_service_cpp), "OK", "Stock init without snet mutator")]
    res = [
        audit_marker(env.init_prop_service_cpp, "init.snet_serial_safe", "GetProperty(snet_prop_key[i]"),
        audit_marker(env.init_prop_service_cpp, "init.bootloader_non_unknown", 'if (cur_bl.empty() || cur_bl == "unknown")'),
    ]
    if '"ro.build.selinux"' in txt:
        res.append(PatchResult("init.no_ro_build_selinux", str(env.init_prop_service_cpp), "FAIL", "Still sets ro.build.selinux"))
    else:
        res.append(PatchResult("init.no_ro_build_selinux", str(env.init_prop_service_cpp), "OK", "No ro.build.selinux override"))
    return res
