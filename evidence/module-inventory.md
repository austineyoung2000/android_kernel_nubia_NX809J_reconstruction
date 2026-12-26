# Stock and community evidence

The scan below used ZTE tree `0a989e2aeb3baa618d02b8787b70e398f41ccd9b`. Counts are files with a literal substring in C, headers, assembly (.S), Rust, .mk, .bzl, Makefile, Kbuild or Kconfig files. For board compatible values only exact double-quoted strings count. The last column is one example path. These are discovery results. A hit may be unrelated, inactive or a consumer. A miss cannot exclude dynamic names, aliases or another source distribution. Repeated board strings reflect multiple nodes.

```text
aw86320 0
aw9620x 0
fp_goodix 0
ftmmod 0
gpio_keys_nubia 0
haptic_86938 0
nubia_hw_version 0
rdbg 6 kernel_platform/common/arch/x86/kernel/callthunks.c
soc_fan 0
zlog_common 1 vendor/qcom/opensource/display-drivers/msm/zte_disp/zte_disp_zlog.h
zlog_exception 0
zlog_test 0
zte_charger_policy 0
zte_fingerprint 0
zte_imem_info 0
zte_ir 0
zte_led 0
zte_misc 0
zte_power_supply 0
zte_ramdisk_reboot 0
zte_reboot_ext 0
zte_sensor_sensitivity 0
zte_stats_info 0
zte_tpd 0
msm_mmrm.h 6 vendor/qcom/opensource/camera-kernel/drivers/cam_utils/cam_soc_util.h
synx_api.h 10 vendor/qcom/opensource/camera-kernel/drivers/cam_sync/cam_sync.c
synx_interop.h 4 vendor/qcom/opensource/graphics-kernel/kgsl_sync.c
mem-buf.h 11 vendor/qcom/opensource/camera-kernel/drivers/cam_req_mgr/cam_mem_mgr.c
msm_ion.h 10 vendor/qcom/opensource/audio-kernel/include/dsp/msm_audio_ion.h
msm_dma_iommu_mapping.h 5 vendor/qcom/opensource/camera-kernel/drivers/cam_smmu/cam_smmu_api.c
qcom-iommu-util.h 9 vendor/qcom/opensource/camera-kernel/drivers/cam_utils/cam_compat.c
minidump.h 6 vendor/qcom/opensource/camera-kernel/drivers/cam_utils/cam_common_util.c
hdcp_qseecom.h 7 vendor/qcom/opensource/display-drivers/msm/sde_hdcp.h
battery_charger.h 1 vendor/qcom/opensource/audio-kernel/asoc/codecs/swr-haptics.c
qti-regmap-debugfs.h 10 vendor/qcom/opensource/audio-kernel/asoc/codecs/bolero/bolero-cdc.c
nubia_hw_gpio_ctrl 0
gpio-keys_nubia 0
zte_tp 0
awinic,haptic_hv 0
goodix,fingerprint 0
st,st21nfc 0
awinic,aw9620x_sar_0 0
awinic,aw9620x_sar_1 0
st,st54spi 0
synaptics,tcm-spi 1 vendor/qcom/opensource/touch-drivers/synaptics_tcm/synaptics_tcm_spi.c
zte,zte_ir 0
awinic,aw22xxx_led 0
zte,awp1921 0
awinic,aw86320 0
awinic,aw882xx_smartpa 1 vendor/qcom/opensource/audio-kernel/dsp/aw882xx/aw882xx.c
awinic,aw882xx_smartpa 1 vendor/qcom/opensource/audio-kernel/dsp/aw882xx/aw882xx.c
qcom,pm8350c-pwm 1 kernel_platform/common/drivers/leds/rgb/leds-qcom-lpg.c
soc,fan 0
```

## December 19 stock file inventory

[Source JSON](https://github.com/Coding-BR/zte-kernel-nx809j-drivers/blob/d2e37ef321b63c71bba26a5b7d0a71fd0ffa3445/reverse_engineering/validation/reconstructed/live_stock_comparison_20261219.json). Recomputed from the supplied SHA-256 strings. No attached phone was queried. Reference kernel `6.12.23-android16-5-gf1bdb13583da-ab13761046-4k`, sampled kernel `6.12.38-android16-OP-WILD`. Only `/vendor_dlkm/lib/modules` was checked. Neither matching hashes nor loading a module proves a reconstruction is correct.

| Module | Stock file vs reference |
|---|---|
| aw86320 | Different |
| aw9620x | Match |
| fp_goodix | Not at path |
| ftmmod | Match |
| gpio_keys_nubia | Match |
| haptic_86938 | Different |
| nubia_hw_version | Match |
| rdbg | Match |
| soc_fan | Match |
| zlog_common | Not at path |
| zlog_exception | Not at path |
| zlog_test | Not at path |
| zte_charger_policy | Match |
| zte_fingerprint | Different |
| zte_imem_info | Different |
| zte_ir | Match |
| zte_led | Different |
| zte_misc | Match |
| zte_power_supply | Match |
| zte_ramdisk_reboot | Not at path |
| zte_reboot_ext | Match |
| zte_sensor_sensitivity | Match |
| zte_stats_info | Different |
| zte_tpd | Different |
