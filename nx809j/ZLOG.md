# NX809J logging and remote processor source comparisons

These ARM64 builds are isolated from the kernel installation. Do not load them. The [comparison report](zlog-results.txt) checks source-built symbol versions against pinned modules. It does not test startup, shutdown, crash recovery, logging client lifetime or hardware access.

## Source and reference selection

The ZLOG script verifies five Git blobs from [Nubia's older kernel](https://github.com/nubia-8550-kernel/kernel_platform_msm-kernel/tree/8de9d7cd9c27d419b33569e2d0480a40911afb68/drivers/vendor/common/zlog), including the shared header under include/vendor/comdef. The only source edit corrects two size_t format specifiers in a diagnostic. Use the two [Coding-BR reference modules](https://github.com/Coding-BR/zte-kernel-nx809j-drivers/tree/d2e37ef321b63c71bba26a5b7d0a71fd0ffa3445/reference_modules/full_vendor_boot) for comparison.

The [SM8850 revision](https://github.com/LineageOS/android_kernel_qcom_sm8850/tree/4012e6925ca71bc6de5897c94d2dd68eb31c5553/drivers/remoteproc) predates an additional SYSMON retry path. Both notification timeouts are 10 seconds, consistent with the two 2,500 tick delays at 250 Hz. Only SYSMON and Q6V5 get the forced remote processor headers. Applying them to the RAM dump source changed four export versions while leaving executable bytes unchanged. With normal includes all six versions match. The build uses the compiler-generated versions throughout.

## Reproduction

Use the prepared ARM64 kernel output, platform object directory and provider stages from [the platform build](QUALCOMM.md). Set NUBIA_SOURCE to the kernel_platform_msm-kernel checkout above. NX_SYSMON_REPO can point to a local Git repository containing the pinned commit. Set ZLOG and SYSMON to the fresh output paths printed by the two builds. The reference, vendor_boot and July device directories must contain the corresponding flat module files. The checker requires pyelftools.

```bash
bash nx809j/qcom/zlog/build.sh "$NUBIA_SOURCE"
bash nx809j/qcom/rproc/sysmon.sh "$OBJECTS" "$TRANSPORT" "$POWER"
python3 nx809j/check-zlog.py "$NX_REFERENCES" "$BOOT_MODULES" "$DEVICE_DIR" \
    "$ZLOG" "$SYSMON" "$NX_OUT/Module.symvers" "$OBJECTS" \
    "$DISPLAY/Module.symvers" "$POWER/Module.symvers" "$PERF/Module.symvers" \
    "$GPU/Module.symvers" "$TRANSPORT/Module.symvers"
```

## Interpretation

The strict check still exits 1. ZLOG exception, SYSMON, PIL info and RAM dump match all import and export versions, selected metadata and raw executable sections. This leaves relocations, data and runtime behavior unverified. ZLOG common matches both version tables but zlog_register_client differs in the duplicate-client path.

The July LED, Q6V5 and PAS consumers resolve 62/62, 47/47 and 142/142 versions across the combined builds. PAS gains 11 matches from the Q6V5 trial. The trial itself shares 43 of 47 imports and 11 of 13 exports with the July Q6V5 driver. It lacks three ZLOG calls, strstr and the two subsystem panic buffer accessors. Their behavior remains open. No replacement crash handlers or placeholder exports were added.
