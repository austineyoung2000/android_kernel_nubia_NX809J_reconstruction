# Display support and Adreno build

The clean build produced 14 display and GPU dependencies, six performance modules and msm_kgsl.ko. Together with the earlier 36 external builds, this gives 57 distinct external candidates. This is a build count. Several modules are experimental and the count does not measure hardware coverage.

## Checks and outstanding differences

- All 14 display support modules matched the pinned reference required and exported symbol versions. These include display helpers, panel notification, HFI, sync fence, CoreSight, LLCC, IOMMU utilities, three GPU governors and IFAS callback storage. ZTE's kgsl.c supplies the six IFAS callback signatures and assignments. The reconstructed GPL-only exports match the pinned ifas_inner.ko. The live file was not available by path. Do not unload KGSL with callbacks in use.
- Five of six performance modules matched. The WALT scheduler is experimental. Compared with the pinned reference, the candidate lacks nine imports, adds two scheduler class references and differs in the version of sched_get_nr_running_avg. The check returns failure. No version override was used. A matching source revision or vendor changes are needed before integration.
- ZTE's graphics-kernel sources link against these outputs using the canoe performance options. The build uses platform CoreSight and Adreno SMMU headers for the corresponding external drivers. The governors build separately. The live KGSL file digest was captured, but no copy was available for direct comparison. Review runtime power policy, teardown and memory protections before deployment.
- The phone's msm_drm.ko resolves 741/766 required versions after these builds, with zero conflicts among resolved entries. This compares the live module to the generated symbols. The primary display driver is still unbuilt. Remaining requirements include HDCP, DisplayPort alternate mode, USB switching, GPIO and SPMI. Preserve the original checks and board routing.
- The 6.12.23 kernel Image and configuration still have the hashes recorded in RESULTS.md. No device testing, signing trust or load compatibility is implied.

## Reproduce

Use the [Qualcomm build](QUALCOMM.md) with NX_PROVIDERS=1 and NX_USB=1. Keep NX_OUT and any NX_PROVIDER_REPO override set. Set OBJECTS, DISPLAY, PERF and GPU to the corresponding paths printed by each build. The driver sources and headers are staged outside the tracked tree. Use the same kernel output for every step.

```bash
bash nx809j/qcom/display.sh "$OBJECTS"
python3 nx809j/check-graphics.py "$NX_REFERENCES" "$DISPLAY"
bash nx809j/qcom/gpu.sh "$OBJECTS" "$DISPLAY"
python3 nx809j/check-device.py "$DEVICE_DIR" "$NX_OUT/Module.symvers" "$OBJECTS" \
    "$DISPLAY/Module.symvers" "$PERF/Module.symvers" "$GPU/Module.symvers"
# This check currently fails on sched-walt.ko.
python3 nx809j/check-graphics.py "$NX_REFERENCES" "$DISPLAY" --perf "$PERF"
```

The [recorded comparison](graphics-results.txt) uses the pinned full_vendor_boot set. With a local copy of the July vendor GPU driver, add `--gpu "$GPU" --device-kgsl /path/to/msm_kgsl.ko` to the display comparison. The checker requires the digest observed in the first device capture. Keep the raw files outside the repository.

The platform's canoe_perf.bzl selects the non-exported sysstats compatibility option. Its upstream implementation reports zero for unavailable swap and vmalloc telemetry. That selection matches the reference imports. The precise device behavior remains unverified. No runtime fallback or replacement security control was added.
