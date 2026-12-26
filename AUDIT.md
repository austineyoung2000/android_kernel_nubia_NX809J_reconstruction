# NX809J kernel source audit

Reviewed December 25, 2026. The archive contains the Android 16 common kernel at 6.12.23 and meaningful device-specific work. It does not contain a self-contained stock NX809J vendor build. No percentage of completeness can be inferred from file counts.

## Evidence boundary

This is a static audit of the extracted release, with a path, mode and Git blob comparison against [Coding-BR’s kernel](https://github.com/Coding-BR/android_kernel_nubia_sm8850_qwjujube/tree/efee6f411184886b0fbdaf63fc9db36b3ed96036). The separate [driver inventory](https://github.com/Coding-BR/zte-kernel-nx809j-drivers/tree/d2e37ef321b63c71bba26a5b7d0a71fd0ffa3445) is evidence about a different set of candidates. It does not certify the copies in the kernel repository. No kernel build, module loading, device test or legal assessment was performed. Conditional includes and external dependencies mean a missing file need not break every configuration.

## What the release contains

- `kernel_platform/common/Makefile` declares 6.12.23. The arm64 configs include gki_defconfig. The generic ARM SCMI framework is present. Missing platform configuration alone cannot establish the cause of a boot failure.
- `vendor/qcom/proprietary/zte-devicetree/qwjujube/zte-qwjujube-overlay.dtsi` is byte-identical in both trees (blob `abc5a42e1067ecc5a2d479aa65ad7cf88c47f969`). It identifies the fan, infrared, haptics and other peripherals. Some nodes may depend on other overlays or firmware variants.
- There are Canoe-specific camera, display, fence and video settings, ZTE camera and display code, and the Synaptics TCM transport. The TCM compatible string matches a shipped driver. That leaves a separate question about the ZTE touchscreen integration.
- The archive includes 3,286 .ko paths across multiple versions and architectures. This is not a count of modules loaded on an NX809J.

## Gaps confirmed in the archive

| Area | Evidence and consequence |
|---|---|
| Platform | Neither tree contains canoe.fragment. ZTE supplies no nx809j_defconfig. Vendor-specific canoe_defconfig files cover individual components. The Kleaf file build/kernel/kleaf/kernel.bzl referenced by display-drivers/targets/zteqwjujube.bzl is external to the release. |
| Wi-Fi | wlan contains fw-api and wlan-devicetree. Neither kernel tree includes the qcacld-3.0 or qca-wifi-host-cmn directories. Decompiled material cannot stand in for a maintained matching source package. |
| Multimedia | mmrm-devicetree is present. mmrm-driver and synx-kernel are absent. Camera cam_soc_util.h line 29 includes linux/soc/qcom/msm_mmrm.h. Graphics kgsl_sync.c line 39 includes synx_api.h. synx_interop.h is also missing. |
| Additional headers | No matching mem-buf.h, msm_ion.h, msm_dma_iommu_mapping.h, qcom-iommu-util.h, minidump.h, battery_charger.h or qti-regmap-debugfs.h. A private securemsm-kernel/hdcp/hdcp_qseecom.h exists but includes the missing linux/hdcp_qseecom.h. |
| APIs | Vendor sources use rproc_set_state, msm_gpio_mpm_wake_set, msm_gpio_get_pin_address, socinfo_get_part_info, socinfo_get_part_count and socinfo_get_subpart_info. I found no corresponding names in kernel_platform/common/include. Examples include hfi_smmu.c line 111, msm-cdc-pinctrl.c line 200, dsi_display.c and msm_vidc_canoe.c. |
| ZTE modules | No build/source name hits for zte_charger_policy, zte_power_supply, zte_led, zte_fingerprint, zte_misc, zte_ir, zte_imem_info, zte_ramdisk_reboot, zte_reboot_ext, zte_sensor_sensitivity, zte_stats_info or zte_tpd. This is evidence of missing named targets. Alternate implementations under different names remain possible. |

The [inventory](evidence/module-inventory.md) includes the compatible strings and lookup counts. Of 17 distinct strings extracted from this particular board file, three have exact quoted matches in the scanned source set. This does not mean 14 devices are broken. Some drivers can bind through other mechanisms.

## What to use from Coding-BR

| Recommendation | Reason |
|---|---|
| Use the inventory format, reference hashes and offline test designs | Separate reference identity, compilation, matching interfaces and hardware behavior. The December 19 comparison covered 24 stock files, with 12 equal, seven different and five outside the observed set. It compared a 6.12.23 reference against files on a 6.12.38 OP-WILD device. |
| Start independent review with [zte_ir](https://github.com/Coding-BR/zte-kernel-nx809j-drivers/tree/d2e37ef321b63c71bba26a5b7d0a71fd0ffa3445/kernel_development/drivers/zte_ir) | The board entry at lines 378–385 specifies zte,zte_ir and 5 MHz SPI. Both code versions agree. Their locking and SPI lifetime handling differ. Use the standalone candidate and its matching tests as one unit. Its author reports 8/8 offline callback checks, with independent review and hardware testing pending. |
| Compare declarations individually | Coding-BR supplies candidate headers for the gaps above. Check exact struct layouts, exported symbols, version CRCs and ownership rules against the intended build before reuse. Declarations alone cannot supply missing implementations. |
| Keep [touchscreen work](https://github.com/Coding-BR/zte-kernel-nx809j-drivers/blob/d2e37ef321b63c71bba26a5b7d0a71fd0ffa3445/kernel_development/drivers/reconstructed/zte_tpd/STATUS.md) for analysis | 367 functions mapped. The December plan says 34 deviations while the status file says 35. Nine extra imports and missing remove_proc_entry remain documented. The stock file hash differed. Reconcile the target before porting. |
| Defer power, charging, fingerprint, haptics, LEDs and reboot | Missing or differing binaries, hardware safety and device state need module-specific evidence. A matching stock charger hash does not establish safe replacement behavior. |
| Exclude the broad compatibility changes | Under kernel_platform/common, kernel/module/signing.c accepts modules without the original validation, kernel/module/version.c changes version checks, and kernel/cfi.c weakens failure handling. drivers/soc/qcom/zte_parity.c lines 219–227 substitutes success for Synx operations including wait and signal. Keep the original protections and require real synchronization. |
| Exclude performance assumptions | vendor/qcom/opensource/mmrm-driver/msm_mmrm.c reports scaling support unconditionally. The nx809j_defconfig includes OP-WILD naming and KernelSU settings. Neither should define the stock baseline. |

## Acceptance criteria

Pin one intended stock firmware and its kernel config, DTB/DTBO, loaded-module inventory and ABI evidence. Resolve platform and WLAN sources from a matching release. Compare the actual build graph and symbols with that target. Only consider a replacement after reproducible compilation, independent review of departures from stock and controlled hardware tests with recovery available. No community code has been merged into the source baseline.
