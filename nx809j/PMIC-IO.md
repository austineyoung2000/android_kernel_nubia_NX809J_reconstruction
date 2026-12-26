# NX809J PMIC I/O and power telemetry

These seven offline ARM64 builds use unchanged [Qualcomm sources](https://github.com/LineageOS/android_kernel_qcom_sm8850/tree/4012e6925ca71bc6de5897c94d2dd68eb31c5553/drivers) with the existing IPC logging provider. No driver code, overcurrent policy, security setting or installation list changed.

| Module | Stock imports matched | Stock exports matched | Executable sections matched |
| --- | ---: | ---: | ---: |
| pinctrl-spmi-gpio | 41 | 0 | 2/3 |
| pinctrl-spmi-mpp | 39 | 0 | 2/3 |
| qcom-spmi-adc5-gen3 | 56 | 3 | 2/3 |
| qcom-vadc-common | 2 | 11 | 0/1 |
| qptf | 29 | 12 | 1/1 |
| qti-ocp-notifier | 23 | 0 | 2/3 |
| spmi-pmic-arb-debug | 33 | 0 | 3/3 |

Two clean builds produced identical [reports](pmic-io-results.txt). The checker verifies stock hashes, symbol versions, selected metadata, lifecycle references, data objects and 291 data relocations. It identifies two anonymous Gen4 arrays by their descriptor fields and the MPP pull-up table by its contents. Direct call targets and counts match in all six differing functions. Trial fingerprints detect drift and do not establish equivalence. The strict check returns 1 for these differences. A scratch copy with one altered VADC data byte was rejected with status 2.

## Remaining differences

- GPIO and overcurrent notifier probes differ in register allocation and instruction ordering. The overcurrent probe also places error paths differently.
- The MPP probe uses a seven-entry mode table in stock and branches in the trial. The shifted pull-up table still contains 600, 10000 and 30000.
- The ADC interrupt handler combines the two threshold status bytes in a different order. The exit loop differs in index extension and register use.
- The VADC prescaling search increments an index in stock. The trial decrements a counter and negates it on a match.

## Reproduce

Use the prepared kernel output and platform source cache from [ZLOG.md](ZLOG.md). NX_SYSMON_REPO may point at a Git checkout containing the pinned commit. OBJECTS is the platform build containing providers/Module.symvers. Set STAGE to the printed directory and BOOT_MODULES to the flat vendor_boot module directory.

```bash
bash nx809j/qcom/pmic-io/build.sh "$OBJECTS"
bash nx809j/qcom/pmic-io/test.sh "$STAGE"
python3 nx809j/check-pmic-io.py "$BOOT_MODULES" "$STAGE" "$NX_OUT/Module.symvers" "$OBJECTS"
```

GCC tests with undefined behavior sanitization exercise extracted callbacks using mock registers and services. They cover GPIO numbering, 256 MPP mode bytes, 19 ADC ratios, 65,536 threshold pairs, conversion faults, all 65,536 overcurrent records, truncated reads, all 16 arbiter status combinations and nested telemetry totals. Hardware probing, physical measurements and device behavior remain untested. No modules were loaded.

Continue with [power telemetry and hardware monitoring](TELEMETRY.md).
