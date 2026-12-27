#!/usr/bin/env python3
"""
Hides custom-ROM binder services (lineage*, e.g. lineagelivedisplay & lineagehardware)
from ServiceManager.listServices() for user apps (app_id >= AID_APP / 10000).
Adapts automatically to Android 10 C service_manager.c AND Android 11+ C++ ServiceManager.cpp.
"""

from typing import List

from tools_common import AospEnvironment, PatchResult, apply_anchor_variants, audit_marker


REF = "userspace/patches/reference-aosp10/servicemanager.patch"


def apply_servicemanager(env: AospEnvironment, dry_run: bool = False) -> List[PatchResult]:
    if not env.servicemanager_path:
        return [PatchResult("servicemanager", "frameworks/native/cmds/servicemanager/", "MISSING", "Not found", REF)]
    p = env.servicemanager_path
    if env.servicemanager_kind == "c-a10":
        return [apply_anchor_variants(
            p,
            "servicemanager.hide_lineage",
            "hide_custom_svcs",
            [
                (
                    "android10-c-list-services",
                    """        si = svclist;
        // walk through the list of services n times skipping services that
        // do not support the requested priority
        while (si) {
            if (si->dumpsys_priority & req_dumpsys_priority) {
                if (n == 0) break;
                n--;
            }
            si = si->next;
        }""",
                    """        int hide_custom_svcs = (multiuser_get_app_id(txn->sender_euid) >= AID_APP);
        si = svclist;
        // walk through the list of services n times skipping services that
        // do not support the requested priority (and Lineage services for user apps)
        while (si) {
            if (si->dumpsys_priority & req_dumpsys_priority) {
                if (hide_custom_svcs && si->len >= 7 &&
                    strncmp(str8(si->name, si->len), "lineage", 7) == 0) {
                    si = si->next;
                    continue;
                }
                if (n == 0) break;
                n--;
            }
            si = si->next;
        }""",
                ),
            ],
            dry_run=dry_run,
            reference_patch=REF,
        )]
    # Android 11+ C++ ServiceManager.cpp
    return [apply_anchor_variants(
        p,
        "servicemanager.hide_lineage",
        "hide_custom_svcs",
        [
            (
                "android13..14-cpp-listServices",
                """    outList->reserve(toReserve);
    for (auto const& [name, service] : mNameToService) {
        (void) service;

        if (service.dumpPriority & dumpPriority) {
            outList->push_back(name);
        }
    }""",
                """    auto rs_ctx = mAccess->getCallingContext();
    bool hide_custom_svcs = ((rs_ctx.uid % 100000U) >= 10000U);
    outList->reserve(toReserve);
    for (auto const& [name, service] : mNameToService) {
        (void) service;

        if (service.dumpPriority & dumpPriority) {
            if (hide_custom_svcs && name.rfind("lineage", 0) == 0) continue;
            outList->push_back(name);
        }
    }""",
            ),
            (
                "android11..12-cpp-listServices",
                """    for (auto const& [name, service] : mNameToService) {
        if ((service.dumpPriority & dumpPriority) == 0) continue;""",
                """    bool hide_custom_svcs = ((ctx.uid % 100000U) >= 10000U);
    for (auto const& [name, service] : mNameToService) {
        if ((service.dumpPriority & dumpPriority) == 0) continue;
        if (hide_custom_svcs && name.rfind("lineage", 0) == 0) continue;""",
            ),
        ],
        dry_run=dry_run,
        reference_patch=REF,
    )]


def audit_servicemanager(env: AospEnvironment) -> List[PatchResult]:
    if not env.servicemanager_path:
        return [PatchResult("servicemanager", "frameworks/native/cmds/servicemanager/", "MISSING", "Not found")]
    return [audit_marker(env.servicemanager_path, "servicemanager.hide_lineage", "hide_custom_svcs")]
