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

The [private implementation](qcom/idle/freezer.h) restores the 11 missing functions from the pinned ARM64 module. The trial now covers 41/41 stock imports with matching versions, 14/14 tracked data relocations and the full function name set. Both cgroup helpers and the state reader match the resolved stock code exactly. Eight functions still differ in the original comparison. The [additional checks](idle_evidence.py) account for two of those eight without suppressing the raw differences. The remaining six were exercised against stock in emulation.

All 11 freezer functions have the same four-byte ARM64 KCFI type prefixes as the pinned stock module. The cgroup v2 helper and both event senders use stock-style external linkage within the module, with no new exported symbols. The sender reason parameter matches the vendor type and remains read-only in use. The unified_freezing wrapper holds RCU across the cgroup read. A separate throwaway copy with one altered prefix was rejected with status 2.

| Functions | Comparison |
| --- | --- |
| sendevent_handler | All 61 instructions agree after resolving the BSS address of dev by name and size. |
| send | After resolving dev, only the order of the state load and stack-local environment stores differs. The checker verifies the exact swap. |
| signal_catch_for_freeze and both Binder hooks | Retain protected task credential and cgroup reads and null handling. Instruction differences remain. |
| Both send_unfreeze_event variants | Separate allocation sites restore both vendor allocation tags by name, offset and size. Each allocation remains local to its producer. The stock global wsdata assignment is absent. The zero PID case is explicit. |
| unfreeze_show_state and unfreeze_set_state | The reader uses the stock 10-byte formatting buffer and snprintf return value. The writer keeps a checked parse followed by WRITE_ONCE. Invalid writes preserve state and return the input count. |

Additional tests cover missing targets, zero PID, two outstanding events drained in reverse after disabling, nonzero signed state, maximum signed state display, allocation failures and long test messages. The tests use mock kernel interfaces. They do not execute vendor machine code.

## ARM64 comparison

The [emulator](qcom/idle/compare-events.py) runs the compiled stock and trial functions in isolated Unicorn instances. It checks the stock SHA-256 values against vendor.tsv and resolves the relocations used by these specific modules in memory. Only run it with the pinned stock inputs and trusted local builds. Kernel services, allocations, queue delivery and formatting use test doubles. Event workers run synchronously. Tests do not cover live races, real firmware, enabled tracing or timing on hardware.

Both builds reproduced the same [emulation report](idle-emulation.txt).

- Each module passed the same expected event checks for 3,120 signal inputs, 576 Binder finish inputs and 2,880 Binder transaction inputs. The matrix includes all 16 legacy flag combinations, absent and present unified cgroups, UID and memory boundaries, and a 64-bit free-space value.
- Both senders were also called directly in 40 cases with enabled and disabled states and allocation failures. All 2,008 recorded log formats and arguments agreed.
- Ten state readbacks matched including return counts and padding. For values such as 100000000, stock formats nine digits and reports ten bytes. Regular sysfs attributes receive a cleared page from sysfs_kf_seq_show in fs/sysfs/file.c. This matters for the trailing zero bytes. The earlier build failed this check by returning nine. Keep the attribute on the regular sysfs path.
- The SLC counter reader agreed on 50 synthetic snapshots, including busy sequences, sequence changes during a copy, zero timestamps and varying counter counts.
- Cluster power down agreed on 3,072 combinations of state index, injected CPU latency budget, CPU mask, timer flags, predicted wakeup and remaining time. The test compares the return value, selected state fields and timer operations. CPU idle selection is tested separately below.

## Additional ARM64 comparisons

The [policy runner](qcom/idle/compare-policy.py) compares selected results from nine callbacks in eight modules. Two sets of build directories produced the same [report](policy-results.txt). Each row counts paired synthetic inputs once. The loader checks the stock module hashes in vendor.tsv. The tests model specific ARM64 layouts, kernel services and driver data. They use emulated memory and make no physical device writes.

| Callback | Cases | Compared outputs |
| --- | ---: | --- |
| lpm_select | 3072 | Idle index, last state, next wake, bias and timer requests against latency and residency boundaries, disabled states, suspend, CPU off and scheduler veto |
| memlat_hrtimer_handler | 384 | Sampling timestamps, per-CPU snapshots and queued work with different counter masks, CPU masks and elapsed times |
| bwmon_jiffies_update_cb | 768 | Boost state, low-power threshold transitions, timestamps and work requests around the update deadline |
| store_max_low_power_cluster_freqs | 40 | Parsed limits, enable flag, errors and argument cleanup, including partial and zero inputs |
| msc_system_mon_alloc_info | 192 | Type and capability selection, missing arguments, provider dispatch and return value |
| hwmon_thermal_set_trips | 192 | Sensor capabilities, low and high writes and provider errors |
| btl_set_temp_thresholds | 384 | Two battery thermistor tables, validation, simulated write failures, register payloads and cached values |
| qptm_share_node_info_cb | 128 | Node IDs, optional names, output bytes, cursor advancement and log formats |
| sdam_full_irq_handler | 360 | IRQ return, sample state and recorded I/O. The [index failure path](TELEMETRY.md#amoled-sample-index-failure) intentionally omits the stock unmatched unlock. |

Use the previous [MPAM](MPAM.md) and corrected [telemetry](TELEMETRY.md) stage directories alongside the idle stage. Run with pyelftools and Unicorn 2.1.4.

```sh
python3 nx809j/qcom/idle/compare-policy.py "$BOOT_MODULES" "$STAGE" "$MPAM" "$TELEMETRY"
```

Idle selection starts with empty prediction history. The inputs use synthetic state tables and a single active CPU for that callback. Long-running prediction, concurrent CPU hotplug, real timer deadlines, physical ADC values, interrupt delivery and panel power behavior remain untested. The results do not establish full module equivalence.

## Other driver comparisons

The same relocation check accounts for both s2idle callbacks, msm_show_resume_irqs and an interior text reference in readl_relaxed. Probe and removal still differ. The original fingerprints remain enforced for the current trial.

For memlat_update_work, 509 of 510 resolved operations agree. The remaining pair zero-extends the same low 32 bits via AND or a W register move. For bwmon_update_cur_freq, 534 of 537 agree. Two differences form the same masked argument before the indirect call, though the scratch register can differ in its high bits. The third is another zero extension. The checker verifies the specific instruction pairs and positions. No frequency policy was changed.

## Stock interface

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

Deliberate differences include RCU protection for cgroup and credential reads, private allocations with explicit zero PID, and checked registration. The workqueue exists before sysfs exposure. Failure and removal paths detach callbacks, synchronize, remove sysfs and drain work before destroying the device. This adds five kernel imports listed in the report. No security configuration changed.

The SLC counter loop still differs. An experimental equality-based retry condition produced more instruction differences and was discarded. The staged source retains the original comparison.

## Reproduction

Use the prepared kernel output in NX_OUT and the performance, power and transport provider directories with their Module.symvers files. NX_SYSMON_REPO must point to a Git repository containing both pinned revisions, defaulting to the sysmon cache under NX_OUT/qcom-cache. Set STAGE to the isolated directory printed by the build and BOOT_MODULES to the extracted flat vendor_boot module directory.

```sh
bash nx809j/qcom/idle/build.sh "$PERF" "$POWER" "$TRANSPORT"
bash nx809j/qcom/idle/test.sh "$STAGE"
bash nx809j/qcom/idle/test-freezer.sh "$STAGE"
# Requires pyelftools and Unicorn 2.1.4 for the emulation step.
python3 nx809j/qcom/idle/compare-events.py "$BOOT_MODULES" "$STAGE"
python3 nx809j/check-idle.py "$BOOT_MODULES" "$STAGE" "$NX_OUT/Module.symvers" "$PERF" "$POWER" "$TRANSPORT"
```

The checker returns 1 for the documented differences. It checks pinned stock hashes, symbol versions and providers, selected metadata, data references and resolved code. Unexpected comparison changes return 2. The initial unpatched build was rejected with status 2. Fingerprints of differing functions track regressions and do not count as stock matches.

Host tests exercise extracted C with mock dependencies and undefined behavior sanitization. They cover bandwidth lookup, frequency clamping and firmware errors, idle restrictions, suspend and resume, hook registration failures and cleanup, monitor clocks and filter lookup. Hardware wake behavior, concurrent teardown and firmware interaction remain untested. No module was installed or loaded.
