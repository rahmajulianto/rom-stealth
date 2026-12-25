LOCAL_PATH := $(call my-dir)

include $(CLEAR_VARS)
LOCAL_MODULE := StealthProfiles
LOCAL_SRC_FILES := prebuilt/StealthProfiles_v27_api29.apk
LOCAL_MODULE_CLASS := APPS
LOCAL_MODULE_SUFFIX := $(COMMON_ANDROID_PACKAGE_SUFFIX)
LOCAL_CERTIFICATE := platform
LOCAL_PRIVILEGED_MODULE := true
LOCAL_REQUIRED_MODULES := libandroid_prop_compat sys_cfg_ctl sys_cfg_sync stealth_devices.db
include $(BUILD_PREBUILT)
