# NX809J sleep and telemetry driver comparison

These eight isolated ARM64 module builds use [the pinned Qualcomm platform mirror](https://github.com/LineageOS/android_kernel_qcom_sm8850/tree/4012e6925ca71bc6de5897c94d2dd68eb31c5553). They use the same revision as the [remote processor builds](ZLOG.md). The build applies two changes in a temporary directory. No firmware, binary module, installation list or kernel configuration is modified. Do not load these trials.

## Results

The [report](sleep-results.txt) compares pinned vendor_boot modules against generated ELF files. All 300 required version entries and all 14 export versions match, counting repeated imports across drivers. All selected module metadata matches. The strict check exits 1 because three modules have executable differences.

| Driver | Stock imports | Stock exports | Raw executable sections |
| --- | ---: | ---: | --- |
| boot_stats | 9 | 0 | Match |
| cpuss_telemetry | 35 | 2 | Match |
| qcom_cpuss_sleep_stats_v4 | 22 | 0 | Match |
| lmh_stats | 34 | 0 | Match |
| smp2p_sleepstate | 16 | 0 | Match |
| smp2p | 60 | 0 | One zero-extension instruction differs |
| adsp_sleepmon | 71 | 1 | Status display and local call offsets differ |
| qcom_stats | 53 | 11 | Suspend diagnostics and other differences remain |

The checker pairs named objects in .data and .rodata, resolves their pointers and compares direct calls by target. This accounts for differences in object order, including LMH trace fields. The first seven modules match on these named data comparisons. This does not verify every ELF section or hardware behavior.

### SMP2P and ADSP

The vendor_boot sleep-state handler unwinds the PM notifier if wakeup source registration fails. The trial restores this path and removes a call to __pm_relax after the source has been unregistered. The 200 ms wakeup, shared memory record 512 and awake bit 12 are retained.

In the separate SMP2P core the interrupt routine clears the upper half of x24 with an AND in stock and a write to w24 in the trial. The checker permits only this specific instruction difference in that routine. After resolving calls and data references, the remaining ADSP difference is in read_adsp_panic_state_show. No panic or recovery policy was edited.

### Qualcomm suspend diagnostics

The reference selects the aosd counter at .text+0x141c and registers the trace callback at 0x16e8. At 0x17fc it filters for positive machine_suspend start events. An unchanged count triggers subsystem diagnostics and enables clock debugging. A changed count updates the stored value and disables clock debugging. This observes suspend attempts without forcing a sleep state. The trial keeps up to 20 ss-name positions, checks the returned shared memory length and skips registration when aosd is unavailable.

The trial uses per-device callback state. It unregisters the callback and waits for outstanding readers before removal. This intentionally adds tracepoint_probe_unregister, tracepoint_srcu, synchronize_srcu and synchronize_rcu. The second stock pointer for cxsd is outside the observed counter path and was not reconstructed. Differences in probe, register reads, DDR voting and island statistics remain open. Trace ordering with the clock driver and actual suspend residency require device testing.

## Reproduce

Use the prepared kernel output, provider stages and Git cache from ZLOG.md. Set BOOT_MODULES to the flat vendor_boot directory. Set SLEEP to the temporary directory printed by the first command.

```bash
bash nx809j/qcom/sleep/build.sh "$OBJECTS" "$POWER" "$SYSMON"
bash nx809j/qcom/sleep/test.sh "$SLEEP"
python3 nx809j/check-sleep.py "$BOOT_MODULES" "$SLEEP" "$NX_OUT/Module.symvers" "$OBJECTS" "$POWER" "$SYSMON"
```

Two clean builds produced identical comparison reports. The GCC host tests use undefined behavior sanitization and mocked services. They exercise 64 ADSP status cases, suspend filtering, changed and unchanged counts, duration calculation, short and unavailable shared memory, notifier and IRQ errors, and SMP2P suspend and resume. They do not execute device firmware or the real tracepoint teardown.

The [battery limit and thermal sensor trials](THERMAL.md) compare three additional drivers against vendor_boot.
