# NX809J idle, resume and performance monitoring

Two isolated ARM64 builds produced identical [comparison reports](idle-results.txt). Both passed the seven host checks. Only msm_show_epoch and qcom_lpm_monitor matched all selected checks. These comparisons do not establish runtime equivalence.

| Module | Matching stock imports | Matching executable sections | Remaining differences |
| --- | ---: | ---: | --- |
| bwmon | 65/65 | 2/3 | Timing, frequency updates and low power cluster limits |
| memlat | 60/60 | 2/3 | Probe, timer and worker |
| msm_show_epoch | 5/5 | 2/2 | None detected |
| msm_show_resume_irq | 41/41 | 2/3 | Freezer code generation, resume paths and callback cleanup |
| qcom_lpm | 73/73 | 0/2 | Initialization, cluster power down and idle selection |
| qcom_lpm_monitor | 34/34 | 3/3 | None detected. The single export also matches |
| slc_perfmon | 43/43 | 2/3 | Counter dump retry loop |

## Source choices

The [Qualcomm platform baseline](https://github.com/LineageOS/android_kernel_qcom_sm8850/tree/4012e6925ca71bc6de5897c94d2dd68eb31c5553) supplies the drivers and headers except for memlat.c. The initial build differed in 36 shared memlat functions. Two subsequent changes [send clamped frequency limits to CPUCP](https://github.com/LineageOS/android_kernel_qcom_sm8850/commit/62291424b0) and [serialize sysfs access](https://github.com/LineageOS/android_kernel_qcom_sm8850/commit/b5430aa6f7c75c4ac44d09e9f14e3e4ec960ed21). With just that file updated, all 39 show and store callbacks match the resolved stock instructions.

The [resume patch](qcom/idle/thermal.patch) restores the stock debug mask default of 1 and the thermal suspend hook. The stock callback writes 1 to the wakeable flag. The reconstructed callback matches that code. This leaves thermal limits and security checks unchanged.

## Freezer reconstruction

The [private implementation](qcom/idle/freezer.h) restores the 11 missing functions from the pinned ARM64 module. The trial now covers 41/41 stock imports with matching versions, 14/14 tracked data relocations and the full function name set. Only cgroup_freezing of the eleven matches the resolved stock code exactly. Ten still differ. The stock binary remains the reference.

| Stock path | Recovered trigger and effect |
| --- | --- |
| Legacy freezer | The freezer subsystem state mask is 0x0e, including self, parent and frozen bits. |
| Unified hierarchy | Read the default cgroup freezer.freeze flag. |
| Signal hook | Signals 3, 6, 9 and 11 produce KILLUID=uid:pid for legacy freezing, otherwise KILLUID=uid for unified freezing. Signals 2, 19 and 20 only log. |
| Binder finish | A synchronous call to a freezing target with UID above 10000 queues BINDERUID=uid. |
| Binder transaction | A one-way call to the same target class queues BINDERUID=uid when free asynchronous space is at most 51200 bytes. |
| Worker | Send KOBJ_CHANGE to the unfreezer device in class cpufreezer. A zero PID omits the suffix. |
| state and test | Both have mode 0644. State starts at 1. Zero suppresses new events. An enabled test write queues KILLUID=1000 and directly emits UID= followed by the supplied string. |

These hooks report events to userspace. They do not directly thaw tasks or alter Binder transactions. The layout assertions check the task, credential, cgroup and Binder offsets against the prepared kernel. Host tests exercise 48 freezer combinations across 65 signal numbers and 24 Binder inputs per hook, plus allocation failure, state writes and event strings.

Deliberate differences include RCU protection for cgroup and credential reads, private allocations with explicit zero PID, bounded state read length and checked registration. The workqueue exists before sysfs exposure. Failure and removal paths detach callbacks, synchronize, remove sysfs and drain work before destroying the device. This adds five kernel imports listed in the report. No security configuration changed.

The SLC counter loop still differs. An experimental equality-based retry condition produced more instruction differences and was discarded. The staged source retains the original comparison.

## Reproduction

Use the prepared kernel output in NX_OUT and the performance, power and transport provider directories with their Module.symvers files. NX_SYSMON_REPO must point to a Git repository containing both pinned revisions, defaulting to the sysmon cache under NX_OUT/qcom-cache. Set STAGE to the isolated directory printed by the build and BOOT_MODULES to the extracted flat vendor_boot module directory.

```sh
bash nx809j/qcom/idle/build.sh "$PERF" "$POWER" "$TRANSPORT"
bash nx809j/qcom/idle/test.sh "$STAGE"
bash nx809j/qcom/idle/test-freezer.sh "$STAGE"
python3 nx809j/check-idle.py "$BOOT_MODULES" "$STAGE" "$NX_OUT/Module.symvers" "$PERF" "$POWER" "$TRANSPORT"
```

The checker returns 1 for the documented differences. It checks pinned stock hashes, symbol versions and providers, selected metadata, data references and resolved code. Unexpected comparison changes return 2. The initial unpatched build was rejected with status 2. Fingerprints of differing functions track regressions and do not count as stock matches.

Host tests exercise extracted C with mock dependencies and undefined behavior sanitization. They cover bandwidth lookup, frequency clamping and firmware errors, idle restrictions, suspend and resume, hook registration failures and cleanup, monitor clocks and filter lookup. Hardware wake behavior, concurrent teardown and firmware interaction remain untested. No module was installed or loaded.
