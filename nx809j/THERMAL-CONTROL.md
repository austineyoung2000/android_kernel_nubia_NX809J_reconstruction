# NX809J thermal control and reporting

Five offline ARM64 module builds use unchanged [Qualcomm driver sources](https://github.com/LineageOS/android_kernel_qcom_sm8850/tree/4012e6925ca71bc6de5897c94d2dd68eb31c5553/drivers/thermal/qcom). The build checks the prepared kernel configuration for FORTIFY_SOURCE, UBSAN_BOUNDS and STACKPROTECTOR_STRONG. It makes no thermal policy or kernel configuration changes.

| Driver | Imported symbol versions matching stock | Executable sections matching stock |
| --- | ---: | ---: |
| cpu_hotplug | 28/28 | 3/3 |
| lmh_stats | 34/34 | 3/3 |
| qti_thermal_vendor_hooks | 5/5 | 3/3 |
| qcom-spmi-temp-alarm | 27/27 | 2/3 |
| thermal_config | 23/23 | 0/1 |

The [report](thermal-control-results.txt) verifies pinned vendor_boot hashes, selected module metadata, 29 named data objects and 51 data relocations. No symbols are exported. Clean builds produced identical reports. The checker pins the three differing trial functions to detect further changes. Strict comparison still exits 1.

## Open comparisons

The PMIC alarm differs in qpnp_tm_update_critical_trip_temp. Stock tests two unsigned revision intervals and combines the threshold with the control bits using a byte load. The trial reverses the interval tests and uses a word load before masking. Both have one direct regmap_write call. Host tests compare the extracted C function with a model derived from stock instructions. They cover both temperature tables, ADC present and absent, all 65,536 revisions at two temperatures, and a finer boundary sweep for revisions 0 and 1. Each run checks 764,320 simulated writes and error propagation. These tests do not execute stock instructions or verify physical shutdown.

The thermal configuration reader has six direct calls to __fortify_panic against eight in stock. Initialization has one direct _printk call against two. The write callback matches. Compiler sharing of error paths can affect counts. Equivalent coverage of the reader remains unverified. Keep this driver out of deployment pending a path comparison.

## Reproduce

Use the kernel output and source cache from [ZLOG.md](ZLOG.md). NX_SYSMON_REPO can point at a Git checkout containing the pinned revision. Set STAGE to the printed directory and BOOT_MODULES to the flat stock module directory.

```bash
bash nx809j/qcom/thermal-control/build.sh
bash nx809j/qcom/thermal-control/test.sh "$STAGE"
python3 nx809j/check-thermal-control.py "$BOOT_MODULES" "$STAGE" "$NX_OUT/Module.symvers"
```

GCC host checks with undefined behavior sanitization also exercise hotplug request validation and duplicate suppression, frequency limit counts and residency, suspend wake flags, and trip and hysteresis formatting with fitting buffers. Kernel services are mocked. No module was loaded, no device was flashed and no hardware settings were written.

Continue with [thermal pause, CPUCP and PMIC reporting](CPUCP.md).
