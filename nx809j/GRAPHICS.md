# NX809J display, scheduling and firmware

The source build now links ZTE's msm_drm.ko and msm_kgsl.ko. The 36 earlier external candidates, 14 display helpers, six performance modules, six power modules, 16 transport and secure service modules and two graphics drivers total 80. This counts builds only. **Do not load or flash these outputs.** No hardware, signing trust, runtime security or boot test has passed yet.

## Display

Both device copies of msm_drm.ko have different executable bytes but agree on all 766 required and 35 exported versions. The clean driver matches both tables, 27 dependencies, 18 aliases and seven parameter names and types. Removing the transport symbol table makes the check fail on exactly the original 25 requirements. Adding it back resolves every entry without CRC conflicts.

| Provider | Newly resolved |
| --- | ---: |
| hdcp_qseecom_dlkm | 14 |
| altmode-glink | 5 |
| wcd_usbss_i2c | 3 |
| dwc3-msm | 1 |
| pinctrl-msm | 1 |
| spmi-pmic-arb | 1 |

The standalone Kbuild follows ZTE's display_modules.bzl, BUILD.bazel and targets/canoe.bzl with the seven ZTE sources and two display flags shared by zteqwbarley and zteqwjujube. Neither SKU is assumed. The separate rotator block requires CONFIG_MSM_SDE_ROTATOR, absent on Canoe. Nubia DP, CRM v2, lazy DMA mapping, IPC logging, memory permission queries and secure display calls are enabled. The staged copy selects platform LLCC and SCM declarations and expands the 64-bit DMA mask to its constant value. HDCP uses ZTE's securemsm sources. No forced CRCs or authentication shortcuts are used.

11 of 16 transport modules match both pinned version tables. Keep the following five blocked.

- qti_pmic_glink and altmode-glink agree internally but differ from stock on pmic_glink_register_client. Avoid mixing binaries.
- pinctrl-msm lacks ZTE GPIO and suspend diagnostics and differs on four exported versions.
- dwc3-msm lacks six device, class, event and parsing imports.
- qti-regmap-debugfs lacks stock write support. No additional register write interface was introduced.

PDR timeout panic is enabled with a 9000 ms setting. Treat timing and other vendor build options as provisional.

## Scheduler and firmware

The supplied vendor_boot contains 332 modules. 323 match the pinned Coding-BR inventory by SHA-256, including sched-walt and mdt_loader. Nine files differ, including DRM. The three zlog modules from the inventory were absent in this image.

The performance stage uses LineageOS/android_kernel_qcom_sm8850 at 425660c4af5603a8f96844836b6355dc1aef1bc1 for giant-task accounting. WALT's stats array now matches the observed 160 bytes and all 24 exports match, including sched_get_nr_running_avg. The rebuilt scheduler has 309 required versions versus 308 stock. Three are missing and four are extra. See the exact list below. Stock has Nubia NBIA affinity and demand logic. The candidate includes [prediction and frequency adjustment](SCHEDULER.md). All eleven NBIA descriptors match. See [task rules](TASK-RULES.md) for affinity, child priorities and the inactive class-persistence worker. Preserve scheduler class support and require evidence for policy changes. The other five performance modules match.

All six power modules match. The MDT loader matches 20 required and five exported versions. In qcom_mdt_pas_init the device module checks for the substring adsp after PAS initialization fails. It retries the same secure call once before releasing metadata. **A second failure triggers a kernel panic.** Other names retain the error return. This reconstruction is scoped to the staged loader. The host test exercises 12 mocked paths including both DMA modes, successful recovery and repeated failure. It cannot establish secure firmware behavior on hardware.

All 14 display helpers match the reference versions. KGSL still matches the captured 536 requirements, five exports, 18 dependencies, two aliases and four parameter types. IFAS callback storage remains reconstructed and the sysstats compatibility path can report zero for unavailable telemetry. Kernel Image and configuration hashes remain as recorded in RESULTS.md.

## Reproduce

Follow [the Qualcomm build](QUALCOMM.md) with NX_PROVIDERS=1 and NX_USB=1. Set OBJECTS, DISPLAY, POWER, PERF, GPU, TRANSPORT and DRM to their respective printed build directories as each step finishes. Keep NX_OUT and any NX_PROVIDER_REPO override set. NX_WALT_REPO optionally points to a local Git mirror containing the performance revision. DEVICE_DIR holds the July vendor modules, BOOT_MODULES the extracted vendor boot modules and NX_REFERENCES the pinned reference files. Keep all binaries outside Git.

```bash
bash nx809j/qcom/display.sh "$OBJECTS"
bash nx809j/qcom/transport.sh "$OBJECTS"
bash nx809j/qcom/gpu.sh "$OBJECTS" "$DISPLAY"
python3 nx809j/qcom/power/test-mdt.py "$POWER"
python3 nx809j/check-placement.py "$NX_REFERENCES" "$PERF"
bash nx809j/qcom/drm.sh "$OBJECTS" "$DISPLAY" "$TRANSPORT" "$PERF" "$POWER"
python3 nx809j/check-display.py "$DEVICE_DIR/msm_drm.ko" "$BOOT_MODULES/msm_drm.ko" "$DRM" \
    "$NX_OUT/Module.symvers" "$OBJECTS"/{,providers/,rproc/,usb/}Module.symvers \
    "$DISPLAY/Module.symvers" "$PERF/Module.symvers" "$POWER/Module.symvers" "$TRANSPORT/Module.symvers"
python3 nx809j/check-device.py "$DEVICE_DIR" "$NX_REFERENCES" "$NX_OUT/Module.symvers" "$OBJECTS" \
    "$DISPLAY/Module.symvers" "$POWER/Module.symvers" "$PERF/Module.symvers" "$GPU/Module.symvers" "$TRANSPORT/Module.symvers"
# This full comparison currently exits 1 for WALT and five transport modules.
python3 nx809j/check-graphics.py "$NX_REFERENCES" "$DISPLAY" --perf "$PERF" --power "$POWER" \
    --transport "$TRANSPORT" --gpu "$GPU" --device-kgsl "$NX_DEVICE_KGSL"
```

[Full comparison and both DRM checks](graphics-results.txt). The GPU file is separate from the nine July files. Set NX_DEVICE_KGSL to the matching local module or omit both GPU options.
