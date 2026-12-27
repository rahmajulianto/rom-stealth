# Drop-in AOSP product makefile for ROM Stealth.
# Include from your device or vendor common product makefile:
#   $(call inherit-product, external/rom-stealth/device/rom_stealth.mk)
# And include from your device BoardConfig.mk (for rootless SELinux policy & rootfs folders):
#   -include external/rom-stealth/device/BoardConfigStealth.mk

PRODUCT_PACKAGES += \
    StealthProfiles \
    libandroid_prop_compat \
    sys_cfg_ctl \
    sys_cfg_sync \
    privapp-permissions-stealth.xml \
    stealth_devices.db \
    sqlite3
