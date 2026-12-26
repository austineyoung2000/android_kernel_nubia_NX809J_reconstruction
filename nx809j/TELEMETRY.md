# NX809J power telemetry and hardware monitoring

Seven external ARM64 modules use [pinned Qualcomm sources](https://github.com/LineageOS/android_kernel_qcom_sm8850/tree/4012e6925ca71bc6de5897c94d2dd68eb31c5553/drivers). The [AMOLED index error correction](qcom/telemetry/index-error.patch) is the only source change in this stage. Module definitions stay local to the isolated build. No kernel configuration, voltage, frequency, thermal policy or installation changes were made.

| Module | Matching imports | Matching exports | Matching executable sections |
| --- | ---: | ---: | ---: |
| hwmon | 65 | 11 | 2/3 |
| qti_btl | 17 | 0 | 2/3 |
| qti_amoled_ecm | 39 | 0 | 2/3 |
| qcom_voltage_adj | 24 | 2 | 3/3 |
| qcom_fdcvs | 18 | 0 | 3/3 |
| qti_power_telemetry | 50 | 0 | 3/3 |
| qti_ptd_share | 24 | 0 | 2/3 |

Two clean builds produced identical [reports](telemetry-results.txt). The checker verifies pinned stock hashes, provider versions, selected module metadata, named data objects, 302 data relocations and resolved instruction references. It compares initialization strings by value and resolves the second AMOLED abort rate limiter despite its compiler-generated suffix. The strict comparison exits 1 for four remaining executable differences.

## Instruction review

- Battery temperature thresholds differ at one instruction. Stock masks x11 to 32 bits. The trial writes w11 to itself, also clearing the upper half of x11.
- In the AMOLED interrupt handler both builds reject unsigned modes above 1. On the abort path, stock tests bit zero and the trial compares against 1. These select the same branch for both permitted values. The checker verifies the surrounding instructions, branch destinations and references, including the separate index error return. The two instruction checks rejected six altered sequences in scratch tests.
- The hardware monitor thermal trip callback differs in how it returns errors. The telemetry sharing callback advances a pointer where stock uses an index. Their direct call counts by target match. Trial fingerprints detect changes while full equivalence remains open.

## AMOLED sample-index failure

In sdam_full_irq_handler, get_sdam_index runs before mutex_lock. The original error branch logs and jumps to irq_exit, which unlocks sdam_lock even though this path never acquired it. The pinned vendor module also takes that branch. The isolated build now logs the same error and returns IRQ_HANDLED directly. Failures after acquiring the mutex retain their cleanup. Successful sample processing and the thermal thresholds are unchanged.

The [ARM64 policy comparison](IDLE.md#additional-arm64-comparisons) reproduced 24 unowned unlock attempts in synthetic stock failure cases and none in either corrected build. The emulator records attempts without performing a real kernel unlock. The pre-correction build fails both the updated instruction check and the lock-balance test. This finding does not establish how often the device encounters a read failure.

## Reproduce

Use the prepared kernel and source cache from [ZLOG.md](ZLOG.md). NX_SYSMON_REPO can point at a checkout containing the pinned revision. OBJECTS contains providers/Module.symvers. PMIC_IO is the [PMIC I/O stage](PMIC-IO.md) providing qptf. DISPLAY supplies the panel event notifier and POWER supplies qcom_aoss. Set STAGE to the printed build directory and BOOT_MODULES to the flat vendor_boot module directory.

```bash
bash nx809j/qcom/telemetry/build.sh "$OBJECTS" "$PMIC_IO" "$DISPLAY" "$POWER"
bash nx809j/qcom/telemetry/test.sh "$STAGE"
python3 nx809j/check-telemetry.py "$BOOT_MODULES" "$STAGE" "$NX_OUT/Module.symvers" "$OBJECTS" "$PMIC_IO" "$DISPLAY" "$POWER"
```

Host tests use extracted C callbacks with GCC undefined behavior sanitization and mocked services. They cover trip write errors, battery threshold validation and failure ordering, abort handling around ten samples, all 256 voltage index bytes, profile timing, both timer clock rates for all 65,536 timer values at a count of four, and synthetic node names from 0 to 255 bytes. Name tests use aligned buffers and do not establish shared-memory behavior on the device.

A failed QMP send still returns the write count. The requested profile index changes while the last successfully sent index stays unchanged. A successful sysfs write alone cannot confirm the firmware applied a profile. No firmware messages were sent and no device modules were loaded.

Continue with [memory partitioning and cache allocation](MPAM.md).
