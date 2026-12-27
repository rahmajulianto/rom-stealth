# Drop-in AOSP BoardConfig fragment for ROM Stealth (Android 10-14+).
# Include from your device BoardConfig.mk (Kati requires BOARD_* and SYSTEM_EXT_*
# sepolicy variables to be set in BoardConfig.mk rather than product makefiles):
#   -include external/rom-stealth/device/BoardConfigStealth.mk

ifneq ($(wildcard external/stealth_native/sepolicy/private/sys_cfg_sync.te),)
    ROM_STEALTH_SEPOLICY_DIR := external/stealth_native/sepolicy/private
else ifneq ($(wildcard external/rom-stealth/sepolicy/private/sys_cfg_sync.te),)
    ROM_STEALTH_SEPOLICY_DIR := external/rom-stealth/sepolicy/private
endif

ifdef ROM_STEALTH_SEPOLICY_DIR
    ifneq ($(filter 29,$(PLATFORM_SDK_VERSION)),)
        BOARD_PLAT_PRIVATE_SEPOLICY_DIRS += $(ROM_STEALTH_SEPOLICY_DIR)
    else
        SYSTEM_EXT_PRIVATE_SEPOLICY_DIRS += $(ROM_STEALTH_SEPOLICY_DIR)
    endif
endif

# Ensure clean stock rootfs paths exist (prevents over-hiding tells on A10)
BOARD_ROOT_EXTRA_FOLDERS += metadata linkerconfig
