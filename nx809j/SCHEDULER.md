# NX809J WALT reconstruction

The live capture identifies 6.12.38-android16-OP-WILD. Its eleven /sys/nbia attribute names agree with the eleven stock attribute descriptors. Two captures cover eight attributes. The separate vendor_boot sched-walt.ko matches the pinned Coding-BR module in vendor.tsv. The live module's identity remains unverified.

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

Both control and table are zero-initialized in the reference. No writer was identified in this module's named relocations. The staged build keeps them zero and adds no writable prediction settings. This means the calculation stays inactive during normal operation. Do not infer a live boost policy from queuework_enable. No replacement affinity rules, debug logging, or trace events are installed.

## Migration and class persistence

The last four rows now have sysfs storage and readback at /sys/nbia using the stock 0664 modes. WALT initializes the group once after cluster initialization. This is an experimental partial interface. Writes only change NBIA state, with no change to task placement, priorities or Qualcomm migration margins. The other seven attributes remain unimplemented.

The active timer accepts 0 through 60000 milliseconds. Stock multiplies by 1000000 at .text+0x3e9a8 and reports the resulting nanoseconds. The initialization constant 0x1e84800 is 32 ms. Debug accepts 0 or 1. The stock migration handler at .text+0x3c610 splits on @ and maps up to three values in WALT cluster order, omitting the last cluster. A string without @ leaves the values unchanged. The implementation rejects malformed tokens, excess fields, oversized writes and invalid CPU masks. Error handling is deliberately stricter than the vendor parser.

## Other stock parameters

The pinned sched_walt module declares four 0644 integer parameters. Its ELF initializers give safg_enable=0, safg_policy=4, safg_reduce_pct=90 and safg_reduce_maxutil_pct=100. Runtime overrides are unknown. The stock frequency path calls safg_adjust_util. These parameters and the associated utilization policy have not been added.

## Checks

Run the [graphics build](GRAPHICS.md) and then run the host tests from the repository root.

```bash
bash nx809j/qcom/perf/test.sh
```

The prediction test covers 32,800 cases plus boundary checks. The control harness exercises the actual callbacks with simulated cluster masks, locks and kernel registration. It checks startup values, timer conversion, debug flags, partial initialization cleanup and rejection of invalid writes. It cannot validate concurrency or real scheduler behavior.

The clean ARM64 build matches all 24 stock export versions and 303 of 308 stock imports. Five imports are missing and three are extra. The [full interface check](graphics-results.txt) still fails as expected. No device execution has been performed.
