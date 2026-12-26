# Qualcomm module build

The optional build links 28 platform modules, remoteproc common, IPCLite, Synx, MMRM and hardware fence. Together with the separately checked USB pair and IR, this gives 36 external module candidates. No modules were installed or loaded. The kernel Image and .config hashes remain identical to RESULTS.md.

## Reproduce

After the full build in README.md, run from the repository root. Supply a local copy of the pinned Coding-BR full_vendor_boot files to run comparisons. Omit NX_REFERENCES for compilation alone. Existing clones must contain the pinned commits.

```bash
export NX_REFERENCES=/path/to/full_vendor_boot
NX_PROVIDERS=1 NX_USB=1 bash nx809j/qcom/build.sh
# Set OBJECTS to the printed Objects directory
python3 nx809j/check-linked.py "$NX_REFERENCES" "$OBJECTS"
python3 nx809j/imports.py "$NX_REFERENCES" "$NX_OUT/Module.symvers" "$OBJECTS"
python3 nx809j/check-device.py "$DEVICE_DIR" "$NX_REFERENCES" "$NX_OUT/Module.symvers" "$OBJECTS"
```

DEVICE_DIR holds the nine local files in 20260709.sha256. See DEVICE-MODULES.md. NX_PROVIDER_REPO optionally points at a Git repository for the [platform provider sources](https://github.com/LineageOS/android_kernel_qcom_sm8850/tree/d0285f465f51504f74cdda503ceb405bbb389b95). The original common tree supplies kernel internals. The platform snapshot supplies external modules and their headers only. Its canoe_perf.bzl and module definitions informed the isolated configuration. The older snapshot improved GLINK, clock, Gunyah and firmware interface matches over the later mirror.

## Results

[Version comparison](linked-results.txt) covers 1,827 required entries and 637 exports across 33 linked modules. Counts include repeated dependencies. All reference versions match. 32 tables are identical. qcom_dma_heaps also imports cancel_delayed_work_sync to stop prefetch work during freeze. The checker reports that difference and fails on any other extra import, missing requirement or differing export. Both USB drivers and IR are outside this count.

| Previously blocked reference | Required versions now supplied | Linked |
|---|---:|---|
| rproc_qcom_common | 82/82 | Yes |
| msm-mmrm | 44/44 | Yes |
| msm_hw_fence | 108/108 | Yes |
| synx-driver | 105/105 | Yes |

Only generated Module.symvers files feed downstream modpost. No synthetic symbol values, forced loads or changes to kernel protections. The stock reference includes QTEE shared memory bridge exports and a separate TZMem allocator. The build keeps QTEE_SHM_BRIDGE in SCM and uses the common tree's generic TZMem default. This selection matches reference interfaces. Firmware policy, actual device configuration and secure memory behavior remain unverified. Local signing keys cannot establish OEM trust.

The clock patch reconstructs the two exported suspend tracing controls from the pinned clock module. It registers the trace callback during clock debug initialization, gates reporting on the debug flag and unregisters on exit. Suspend/resume and module teardown still require hardware testing. Treat this as experimental.

## Peripheral comparison

- The live display module now resolves 678/766 versions, up from 645. Missing examples include DisplayPort MST helpers and Type-C alternate mode. No panel or board variant was forced.
- The stock fan resolves 41/41 dependencies. The [isolated source trial](FAN.md) matches the four attribute interfaces and 32 stock imports. Physical timing remains unverified.
- The live AW22xxx LED module resolves 62/62 with the [isolated ZLOG providers](ZLOG.md), up from 59. The July Q6V5 and PAS modules resolve 47/47 and 142/142 respectively with the additional source builds. Coding-BR blob fc5ec22b99a0ea7e8b2edef0cb836122ef2d6269 compiled in isolation but only shared 48 of the 61 device imports. It lacks the device's threaded IRQ calls and uses different GPIO accessors. Excluded from the build.
- The phone's GLINK core, GLINK SMEM and SMD hashes match the pinned references. SMEM, clock and several other early modules were visible by loaded name only. Their file identities remain unconfirmed.
