# NX809J WALT reconstruction

The live capture identifies 6.12.38-android16-OP-WILD. Its eleven /sys/nbia attribute names agree with the eleven stock attribute descriptors. Only four values were captured. The separate vendor_boot sched-walt.ko matches the pinned Coding-BR module in vendor.tsv. The live module's identity remains unverified.

| Attribute | Live | Stock nbia_init |
| --- | ---: | ---: |
| sched_nbia_debug | 0 | 0 |
| sched_nbia_queuework_enable | 1 | 1 |
| sched_nbia_rate_tns | 0 | 0 |
| sched_nbia_rbuffer_size | 10000 | 10000 |

The stock entry at .text+0x3cae8 initializes the three flags and requests a 10000-entry buffer. Queue work and prediction boosting have distinct gates. No buffer or worker is needed for the prediction calculation alone.

## Prediction

In the pinned module, update_history calls nbia_task_demand_boost at .text+0x9a14 and retains the larger unsigned prediction. The helper at .text+0x3ba48 skips disabled WALT and a zero sysctl_sched_nbia_dp. Its 48-byte table holds four triples. The first matching nonzero thread ID selects a minimum prediction and shift. A nonzero threshold at or below the prediction and shift from 1 through 6 add the prediction shifted right by that amount. The task field at 0x708 corresponds to pid in the local 6.12.23 build. The source uses p->pid, without a fixed offset.

Both control and table are zero-initialized in the reference. No writer was identified in this module's named relocations. The staged build keeps them zero and adds no writable settings. This means the calculation stays inactive during normal operation. Do not infer a live boost policy from queuework_enable. No replacement affinity rules, debug logging, trace events or sysfs attributes are installed.

## Checks

Run the [graphics build](GRAPHICS.md) and then run the host test from the repository root.

```bash
cc -std=c11 -O2 -Wall -Werror -fsanitize=undefined nx809j/qcom/perf/test-nbia.c -o "$NX_OUT/test-nbia"
"$NX_OUT/test-nbia"
```

32,800 cases cover four rule positions, shifts 0 through 7 and predictions 0 through 1024. Tests include disabled policy, mismatched IDs, duplicate IDs, a zero threshold and the unsigned floor. These are host tests of the reconstructed arithmetic. The rebuilt ARM64 module retains all 24 stock export versions and the same nine missing and three extra requirements listed in graphics-results.txt. No device execution has been performed.
