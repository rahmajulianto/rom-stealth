# Drop-in AOSP product makefile for ROM Stealth.
# Include from your device or vendor common makefile:
#   $(call inherit-product, external/rom-stealth/device/rom_stealth.mk)

PRODUCT_PACKAGES += \
    StealthProfiles \
    libandroid_prop_compat \
    sys_cfg_ctl \
    sys_cfg_sync \
    init.sys_cfg.rc \
    privapp-permissions-stealth.xml \
    stealth_devices.db

# Ensure clean stock rootfs paths exist (prevents over-hiding tells on A10)
BOARD_ROOT_EXTRA_FOLDERS += metadata linkerconfig
