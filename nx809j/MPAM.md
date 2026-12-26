# NX809J memory partitioning and cache allocation

These isolated ARM64 builds use the [pinned Qualcomm platform sources](https://github.com/LineageOS/android_kernel_qcom_sm8850/tree/4012e6925ca71bc6de5897c94d2dd68eb31c5553/drivers/soc/qcom) unchanged. The MPAM core links mpam.o followed by mpam_rpmsg.o as specified in modules.bzl. The performance stage provides the SCMI client and WALT headers. No scheduler policy, cache setting, security check or installation list changed.

| Module | Matching imports | Matching exports | Matching executable sections |
| --- | ---: | ---: | ---: |
| mpam | 14 | 10 | 3/3 |
| cpu_mpam | 46 | 0 | 3/3 |
| mpam_msc | 8 | 15 | 2/3 |
| mpam_msc_slc | 31 | 0 | 3/3 |
| platform_mpam | 34 | 1 | 3/3 |
| slc_mpam | 35 | 0 | 3/3 |
| qcom_cache_allocation | 48 | 0 | 3/3 |

Two clean builds produced identical [reports](mpam-results.txt). The checker verifies pinned stock hashes, import and export versions, selected metadata, named data, 235 data relocations, initialization and exit references and resolved text functions.

## Remaining executable difference

Only msc_system_mon_alloc_info differs. Stock uses x9 for the list cursor and x8 for the callback. The trial reverses these register assignments. Both check the same callback type before the indirect call. The CFI trap encodes the corresponding target register. Stock prepares a zero result before checking the controller type. The trial branches to a separate zero-return block for a different type or a missing callback. The checker verifies the register changes, branch destinations, trap, call, return paths and relocation targets. It rejected 59 single-bit mutations in scratch tests, one per trial instruction. The strict comparison still returns 1 because the executable bytes differ.

## Reproduce

Use the prepared kernel and platform source cache from [ZLOG.md](ZLOG.md). NX_SYSMON_REPO can point at a Git checkout containing the linked revision. PERF is the performance directory printed by qcom/gpu.sh. Set STAGE to the printed module directory and BOOT_MODULES to the flat stock reference directory.

```bash
bash nx809j/qcom/mpam/build.sh "$PERF"
bash nx809j/qcom/mpam/test.sh "$STAGE"
python3 nx809j/check-mpam.py "$BOOT_MODULES" "$STAGE" "$NX_OUT/Module.symvers" "$PERF"
```

GCC host tests with undefined behavior sanitization exercise extracted functions using mock firmware and synthetic clients. They check CPU cache requests and failed updates, platform bandwidth monitor state, missing controllers and callbacks, client and partition validation, system cache query fields, and CPU/GPU allocation reads.

The platform monitor store returns the input count even on a failed firmware request. Its cached enabled state changes only on success. Device validation should confirm the effective state independently. The capability helper was tested directly with populated queries. End-to-end partition programming, live WALT interaction, DSP messaging and hardware behavior remain untested. No module was loaded.

Continue with [idle and performance monitoring](IDLE.md).
