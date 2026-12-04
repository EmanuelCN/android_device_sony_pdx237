#
# Copyright (C) 2018 The LineageOS Project
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#

# Inherit from those products. Most specific first.
$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit_only.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/full_base_telephony.mk)

# Inherit from device.mk
$(call inherit-product, $(LOCAL_PATH)/device.mk)

# Inherit some common Lineage stuff.
$(call inherit-product, vendor/octavi/config/common_full_phone.mk)

IS_PHONE := true

PRODUCT_BUILD_PROP_OVERRIDES := \
    DeviceName=XQ-DE54 \
    DeviceProduct=XQ-DE54 \
    SystemDevice=XQ-DE54 \
    SystemName=XQ-DE54 \
    BuildFingerprint=Sony/XQ-DE54_EEA/XQ-DE54:14/67.1.A.2.307/067001A002030700523109309:user/release-keys \
    BuildDesc="XQ-DE54_EEA-user 14 67.1.A.2.307 067001A002030700523109309 release-keys"

PRODUCT_NAME := octavi_pdx237
PRODUCT_DEVICE := pdx237
PRODUCT_MANUFACTURER := Sony
PRODUCT_BRAND := Sony
PRODUCT_MODEL := XQ-DE54

PRODUCT_SYSTEM_NAME := XQ-DE54
PRODUCT_SYSTEM_DEVICE := XQ-DE54

PRODUCT_GMS_CLIENTID_BASE := android-sonymobile
PRODUCT_PACKAGES := $(filter-out vendor.qti.hardware.fm@1.0,$(PRODUCT_PACKAGES))
