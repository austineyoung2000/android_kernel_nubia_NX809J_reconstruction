# NX809J WALT reconstruction

The live capture identifies 6.12.38-android16-OP-WILD. Its eleven /sys/nbia attribute names agree with the eleven stock attribute descriptors. Three captures cover all eleven attributes. The staged module includes all eleven descriptors. Their runtime behavior is only partially reconstructed. The separate vendor_boot sched-walt.ko matches the pinned Coding-BR module in vendor.tsv. The live module's identity remains unverified.

| Attribute | Live | Stock nbia_init |
| --- | ---: | ---: |
| sched_nbia_debug | 0 | 0 |
| sched_nbia_queuework_enable | 1 | 1 |
| sched_nbia_rate_tns | 0 | 0 |
| sched_nbia_rbuffer_size | 10000 | 10000 |
| sched_early_upmigrate | eight zeros | eight zeros |
| sched_early_downmigrate | eight zeros | eight zeros |
| sched_class_persisted_active_tms | 32000000 | 32000000 |
| sched_class_persisted_debug | 0 | 0 |

The stock entry at .text+0x3cae8 initializes the three flags and requests a 10000-entry buffer. Queue work and prediction boosting have distinct gates. No buffer or worker is needed for the prediction calculation alone.

## Prediction

In the pinned module, update_history calls nbia_task_demand_boost at .text+0x9a14 and retains the larger unsigned prediction. The helper at .text+0x3ba48 skips disabled WALT and a zero sysctl_sched_nbia_dp. Its 48-byte table holds four triples. The first matching nonzero thread ID selects a minimum prediction and shift. A nonzero threshold at or below the prediction and shift from 1 through 6 add the prediction shifted right by that amount. The task field at 0x708 corresponds to pid in the local 6.12.23 build. The source uses p->pid, without a fixed offset.

Both control and table are zero-initialized in the reference. No writer was identified in this module's named relocations. The staged build keeps them zero and adds no writable prediction settings. This means the calculation stays inactive during normal operation. Do not infer a live boost policy from queuework_enable. The prediction path adds no logging or trace events.

## Migration and class persistence

The eight scalars and arrays above support storage and readback at /sys/nbia using the stock 0664 modes. WALT initializes the group once after cluster initialization. The scalar and migration controls do not alter Qualcomm migration margins. Rate accepts 0 through 1000000000 and buffer size accepts 1 through 10000. No sample producer was identified. The build keeps the size setting without allocating an unused 10000-entry buffer or enabling vendor tracing.

The active timer accepts 0 through 60000 milliseconds. Stock multiplies by 1000000 at .text+0x3e9a8 and reports the resulting nanoseconds. The initialization constant 0x1e84800 is 32 ms. Debug accepts 0 or 1. The stock migration handler at .text+0x3c610 splits on @ and maps up to three values in WALT cluster order, omitting the last cluster. A string without @ leaves the values unchanged. The implementation rejects malformed tokens, excess fields, oversized writes and invalid CPU masks. Error handling is deliberately stricter than the vendor parser.

## Additional live observations

The third capture showed four zero pairs for sched_affinity_ctrl, four five-field zero records for sched_prio_adjusted_info and scp_data:0.0 for sched_class_persisted. See [task rules and limitations](TASK-RULES.md) for the reconstructed behavior, test coverage and security decisions.

## Frequency adjustment

The pinned sched_walt module declares four 0644 integer parameters. Its ELF initializers give safg_enable=0, safg_policy=4, safg_reduce_pct=90 and safg_reduce_maxutil_pct=100. All four live values agree. The staged build now includes the four parameters and keeps adjustment disabled. Stock registers its sample handler at .text+0x2d98 and calls safg_adjust_util at .text+0x24e04 before the WALT utilization clamp.

The reconstruction samples core and memory stall cycles on the scheduler tick after more than 8 ms. It converts deltas to kHz and scales by WALT capacity and maximum frequency. A zero core delta uses the observed 2000 kHz fallback. Policy 1 takes the larger of original and measured utilization, 3 uses measured utilization, 4 subtracts a bounded stall contribution from the original and 5 subtracts it from measured utilization with a floor of zero. Other policies keep the original value.

Only the two counters used in the calculation are sampled. Vendor trace events and the additional diagnostic counters are omitted. The candidate guards against unavailable AMU hardware, uninitialized samples, invalid scale inputs and percentages outside 0 through 100. These safeguards can differ from stock for abnormal inputs. No on-device test has validated the enabled path. Leave the default unchanged.

## CPU placement

The performance build takes pipeline.c from LineageOS/android_kernel_qcom_sm8850 at d0285f465f51504f74cdda503ceb405bbb389b95. The staged patch selectively rolls back changes from 749afb349b3b, 5ec875e25145, 8bdf1b9aa04f, 2548c2d6d702 and 744c65a69a58 in that tree. It removes the newer sorting dependency, restores fixed demand scaling and searches non-prime idle CPUs for balancing, preferring tickless idle CPUs. Giant-task accounting and scheduler extensions remain enabled.

The restored activity tracker includes continuous_active. Verify private task layout across consumers before loading. The counter decrement uses signed arithmetic before clamping to zero to avoid unsigned wrap. This safeguard has not been verified against stock execution.

Run `python3 nx809j/check-placement.py "$NX_REFERENCES" "$PERF"` with the stock vendor_boot sched-walt.ko in the reference directory. The checker verifies its recorded digest, compares shared symbol versions and checks both functions before loading. pipeline_demand matches 184 bytes and 10 relocations. walt_find_new_ilb matches 408 bytes and 18 relocations. The previous build fails both comparisons. These checks depend on the toolchain and cover neither the entire module ABI nor runtime behavior.

## Wake hooks and task accounting

The performance stage reverses LineageOS/android_kernel_qcom_sm8850 changes 18b9da7aae, 79fd44a198 and 64aa780155 in the two WALT files. Those changes skip accounting for tasks managed by sched_ext. The pinned stock module lacks those checks. CONFIG_SCHED_CLASS_EXT stays enabled in the kernel. This changes which tasks WALT counts if an extension is active. Interaction with a running extension remains untested.

Run `python3 nx809j/check-walt-hooks.py "$VENDOR_BOOT_MODULES" "$PERF"` with the extracted modules in the first directory and sched-walt.ko directly under it. All nine hook comparisons fail before the patch and pass after it. The comparison retains the instructions and relocation types, resolves local BL destinations by function name, and compares references by symbol and offset or string content. It does not compare the bodies of all called functions.

The tool checks three known stock registration sites, scans ARM64 direct branches and ELF references to the persistence callback and looks for its name and queue helper in other supplied modules. Only sched-walt.ko is digest-pinned by this test. The 331 other vendor_boot modules contained neither name. No incoming direct branch, export or relocation outside unwind metadata was found for the callback. The observed wake hooks point to android_rvh_try_to_wake_up and android_rvh_ttwu_cond. The stock affinity registration points to nbia_sched_setaffinity_early. These are static observations. They cannot exclude runtime lookup, computed pointers or callers outside this sample. Automatic persistence remains inactive.

## Checks

Run the [graphics build](GRAPHICS.md) and then run the host tests from the repository root.

```bash
bash nx809j/qcom/perf/test.sh
```

The frequency test checks 1,051,650 policy 4 combinations plus policy and counter boundary cases. The prediction test covers 32,800 cases plus boundary checks. The control harness exercises the actual callbacks with simulated cluster masks, locks and kernel registration. It checks startup values, timer conversion, debug flags, partial initialization cleanup and rejection of invalid writes. It also checks simulated CPU masks, ID reuse, authorization failures, rule eviction, child priority restoration and class matching. It cannot validate concurrency or real scheduler behavior.

The clean ARM64 build matches all 24 stock export versions and 305 of 308 stock imports. Three imports are missing and four are extra. All eleven NBIA descriptors and their permission bits match. The checker also rejects the earlier four-attribute build. The [full interface check](graphics-results.txt) still fails as expected. No device execution has been performed.
