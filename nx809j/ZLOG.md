# NX809J logging and remote processor source comparisons

These ARM64 builds are isolated from the kernel installation. Do not load them. The [comparison report](zlog-results.txt) checks source-built symbol versions against pinned modules. It does not test startup, shutdown, crash recovery, logging client lifetime or hardware access.

## Source and reference selection

The ZLOG script verifies five Git blobs from [Nubia's older kernel](https://github.com/nubia-8550-kernel/kernel_platform_msm-kernel/tree/8de9d7cd9c27d419b33569e2d0480a40911afb68/drivers/vendor/common/zlog), including the shared header under include/vendor/comdef. The only source edit corrects two size_t format specifiers in a diagnostic. Use the two [Coding-BR reference modules](https://github.com/Coding-BR/zte-kernel-nx809j-drivers/tree/d2e37ef321b63c71bba26a5b7d0a71fd0ffa3445/reference_modules/full_vendor_boot) for comparison.

The [SM8850 revision](https://github.com/LineageOS/android_kernel_qcom_sm8850/tree/4012e6925ca71bc6de5897c94d2dd68eb31c5553/drivers/remoteproc) predates an additional SYSMON retry path. Both notification timeouts are 10 seconds, consistent with the two 2,500 tick delays at 250 Hz. SYSMON, Q6V5 and PAS get the forced remote processor headers. Applying them to the RAM dump source changed four export versions while leaving executable bytes unchanged. With normal includes all six versions match. The build uses the compiler-generated versions throughout.

## Reproduction

Use the prepared ARM64 kernel output, platform object directory and provider stages from [the platform build](QUALCOMM.md). Set NUBIA_SOURCE to the kernel_platform_msm-kernel checkout above. NX_SYSMON_REPO can point to a local Git repository containing the pinned commit. Set ZLOG and SYSMON to the fresh output paths printed by the two builds. The reference, vendor_boot and July device directories must contain the corresponding flat module files. The checker requires pyelftools.

```bash
bash nx809j/qcom/zlog/build.sh "$NUBIA_SOURCE"
bash nx809j/qcom/rproc/sysmon.sh "$OBJECTS" "$TRANSPORT" "$POWER" "$ZLOG"
bash nx809j/qcom/rproc/test.sh "$ZLOG" "$SYSMON"
bash nx809j/qcom/rproc/test-lifecycle.sh "$SYSMON"
python3 nx809j/check-zlog.py "$NX_REFERENCES" "$BOOT_MODULES" "$DEVICE_DIR" \
    "$ZLOG" "$SYSMON" "$NX_OUT/Module.symvers" "$OBJECTS" \
    "$DISPLAY/Module.symvers" "$POWER/Module.symvers" "$PERF/Module.symvers" \
    "$GPU/Module.symvers" "$TRANSPORT/Module.symvers"
```

## Interpretation

The strict check still exits 1. ZLOG exception, SYSMON, PIL info and RAM dump match all import and export versions, selected metadata and raw executable sections. This leaves relocations, data and runtime behavior unverified. ZLOG common matches both version tables but zlog_register_client differs in the duplicate-client path.

The July LED, Q6V5 and PAS consumers resolve 62/62, 47/47 and 142/142 versions across the combined builds.

### Q6V5 diagnostics

The patch applies to the pinned platform source with zero fuzz. It leaves the recovery policy, stop logic, panic work and firmware authentication unchanged. Both non-GPL panic accessors use u8, matching the stock type words, function bodies and generated export versions. The module starts at ASCII 9. A successful restart clears a matching tag to ASCII 2. A timeout disables the handover IRQ and preserves the tag. Different subsystems normally preserve each other's tags. The stock shared tag and separate read and write can still race during overlapping failures.

| Name fragment in priority order | Tag |
| --- | --- |
| remoteproc-mss | M |
| remoteproc-adsp | A |
| remoteproc-slpi | S |
| remoteproc-cdsp | C |
| remoteproc-spss | E |
| remoteproc-soccp | O |
| Other name | U |
| Missing name or context | 9 |

The July module registers the shared Q6V5 client after the fatal IRQ and before the ready IRQ at .text+0x764. Registration failure is nonfatal. Both handlers record valid modem reasons after conditional recovery and notify event 256. The tag update also runs without a message. The staged source preserves the shared client reload before notification. ZLOG handles a null notification client. Parallel registration and teardown remain untested.

The ARM64 trial matches all 47 imports and 13 exports. The checker compares 245 relocations across the accessors, name lookup, wait, initialization and both interrupt handlers. Only qcom_q6v5_request_stop differs in function bytes. The stock acknowledged path explicitly sets the result to zero before branching to the epilogue. The trial shares a zero-return block with the non-running path. Both keep the 1,250 tick wait.

### ZLOG registration and PAS

The registration checker maps the moved duplicate-client block from 0x38c to 0x470, resolves string references and checks branch destinations. It compares the two forms of slot bounds checks for indices 0 through 32. Both builds use 32 slots. The reference compiler is Android Clang 19.0.1 and the trial used Debian Clang 19.1.7. No instructions or versions were overwritten to obtain matches.

The host test uses GCC with undefined behavior sanitization, the staged ZLOG registration functions, the patched wait function and mocked kernel services. It checks 1,792 timeout and recovery pairs, six subsystem names, unknown and missing names, modem-only routing, duplicate lookup across every slot, allocation failure and a full table.

The PAS source trial matches 142 imports, one export and 164 aliases. Six function bodies differ, including probe, removal, power transitions, handover and panic handling. Investigate those paths before considering integration. The static checks cannot establish hardware behavior or full binary equivalence.

### Shutdown and PAS verification

The [offline checker](rproc_compare.py) resolves local ARM64 direct calls by function name, compares external calls with their ELF targets, and resolves string pointers by content. The Q6V5 stop routine matches after accounting for the acknowledged branch described above. A modified stop instruction and an altered Canoe modem resource were each rejected in separate scratch tests.

PAS matches all 24,032 bytes in .data and .rodata and all 407 relocations in those sections. This covers the Canoe ADSP, CDSP, modem and SOCCP resource tables and their firmware names. The referenced firmware itself was not tested. The adsp_stop and rproc_panic_handler instruction differences disappear after resolving calls. Four .text functions still differ. Probe has a different block order, and start, removal and handover have different power domain loop instructions. Matching direct call counts cannot establish ordering or timing. The PAS source remains unmodified.

The [host lifecycle test](qcom/rproc/test-lifecycle.sh) extracts the staged C functions. It exercises all eight combinations of acknowledgement, running state and completion, checking the 1,250 tick timeout and stop bit cleanup. Power tests cover zero to three domains, a preattached domain and rollback at each attach and runtime power failure. They cover the helpers used by the four PAS paths. They do not execute the complete probe or exercise real regulators.

### Microdump and DSP statistics

Supply microdump_collector.ko and sysmon_subsystem_stats.ko from the pinned vendor_boot set in BOOT_MODULES. The collector matches 14 imports, all three executable sections and the checked data and relocations. No dump was requested or collected.

The reference creates /proc/master_cdsp_stats then /proc/master_adsp_stats with mode zero, which the kernel maps to 0444. The trial restores the existing debugfs readers through read-only proc operations. Both return empty output if shared memory initialization still fails. The stock checks are at .text+0x2828 and .text+0x236c. Access policy and debugfs controls are unchanged.

The trial deliberately unwinds partial registration and propagates errors. In particular the stock second proc creation failure can return without removing the first entry. Host tests verify normal teardown and seven injected failures, including both proc entries. The trial matches all 28 imports, seven exports, 984 data bytes and 20 data relocations. Initialization differs. After direct call resolution, copy_powerstats and the two statistics readers still differ in .text. Check values and concurrent reads on hardware before integration.

The strict comparison continues to report raw byte differences. No module is added to the installation list.

The [sleep and telemetry builds](SLEEP.md) use this SYSMON stage for ADSP monitoring and compare eight more drivers with vendor_boot.
