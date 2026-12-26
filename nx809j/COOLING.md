# NX809J CPU, GPU and DDR cooling

These isolated ARM64 builds use the [pinned Qualcomm thermal sources](https://github.com/LineageOS/android_kernel_qcom_sm8850/tree/4012e6925ca71bc6de5897c94d2dd68eb31c5553/drivers/thermal/qcom) unchanged. No frequency cap, thermal policy, device tree, security setting or installation list was edited. Do not load these trials.

## Vendor boot comparison

| Module | Stock imports matched | Raw executable sections matched | Named objects | Data relocations |
| --- | ---: | ---: | ---: | ---: |
| qti_cpufreq_cdev | 29/29 | 2/3 | 5 | 11 |
| qti_devfreq_cdev | 18/18 | 3/3 | 3 | 7 |
| ddr_cdev | 12/12 | 2/3 | 3 | 7 |

All named data comparisons and selected module metadata match. None of these drivers exports symbols. The [report](cooling-results.txt) checks the pinned vendor_boot hashes, kernel symbol versions, executable sections and resolved .text functions. The strict check returns 1 because CPU and DDR initialization differ. The cooling state callbacks match in all three builds.

The CPU probe searches the possible CPU mask for each device tree entry. Stock uses 32 as an end marker and the trial branches directly on an empty mask. Both skip to the next entry. The trial also loads the list address earlier. In the DDR probe, stock counts pairs up from a negative value and the trial counts down to zero. Both leave the same tail for scalar processing. The checker validates these specific ARM64 sequences, remaining instruction operands, branch destinations and relocation targets. It rejected four altered probe sequences in scratch tests.

## Reproduce

Use the prepared kernel output and platform source cache from [ZLOG.md](ZLOG.md). Alternatively set NX_SYSMON_REPO to a local Git checkout containing the pinned revision. Set COOLING to the stage printed by the build. BOOT_MODULES is the flat directory of stock references.

```bash
bash nx809j/qcom/cooling/build.sh
bash nx809j/qcom/cooling/test.sh "$COOLING"
python3 nx809j/check-cooling.py "$BOOT_MODULES" "$COOLING" "$NX_OUT/Module.symvers"
```

Two clean builds produced identical reports. GCC host tests with undefined behavior sanitization extract the actual state callbacks and DDR probe and removal functions. Mock services exercise duplicate and invalid requests, failed votes, state retention, inactive CPU QoS, 256 synthetic DDR tables and release of the DDR path. Separate arithmetic tests cover possible CPU mask positions and DDR loop boundaries.

The CPU driver records the requested state without issuing a vote if its QoS request is inactive. That source behavior is preserved. The tests do not establish effective hardware limits, CPU hotplug ordering, real GPU operating points, or sustained thermal behavior. No modules were installed or loaded.

Continue with [QMI thermal and userspace cooling](QMI-THERMAL.md).
