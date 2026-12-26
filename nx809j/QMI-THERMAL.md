# NX809J QMI thermal and userspace cooling

These external ARM64 builds use unchanged [Qualcomm thermal sources](https://github.com/LineageOS/android_kernel_qcom_sm8850/tree/4012e6925ca71bc6de5897c94d2dd68eb31c5553/drivers/thermal/qcom) and the staged QMI transport. Two clean builds produced the same [comparison report](qmi-thermal-results.txt).

| Driver | Stock import versions | Raw executable sections matching stock | Resolved differences in .text |
| --- | ---: | ---: | --- |
| qti_qmi_cdev | 37/37 | 2/3 | Probe, mitigation request and server connection |
| qti_qmi_sensor_v2 | 41/41 | 2/3 | Server connection |
| qti_userspace_cdev | 12/12 | 3/3 | None |

Selected module metadata, 34 named data objects and 49 data relocations match. No driver exports symbols. The checker verifies the stock hashes in vendor.tsv and looks up imported symbol versions in the kernel and transport builds.

In both server callbacks stock writes 42 and padding as a single 32-bit word. The trial clears the word and stores the family as a 16-bit value. The checker compares these instruction sequences, the node and port setup and the surrounding code. Both form the same 12-byte QRTR address.

The mitigation probe has register allocation differences and the request function arranges its failure branches differently. Their trial fingerprints detect further changes. Equivalence remains unverified. The strict comparison exits 1 while executable differences remain.

## Reproduce

Use the prepared kernel output and platform cache from [ZLOG.md](ZLOG.md), or point NX_SYSMON_REPO at a Git checkout containing the linked commit. Set TRANSPORT to the output directory printed by qcom/transport.sh and STAGE to the directory printed by the thermal build. BOOT_MODULES contains the flat stock module references.

```bash
bash nx809j/qcom/qmi-thermal/build.sh "$TRANSPORT"
bash nx809j/qcom/qmi-thermal/test.sh "$STAGE"
python3 nx809j/check-qmi-thermal.py "$BOOT_MODULES" "$STAGE" "$NX_OUT/Module.symvers" "$TRANSPORT/Module.symvers"
```

The host tests compile extracted callbacks with GCC and undefined behavior sanitization. They cover userspace state bounds and duplicates, disconnected mitigation, transaction initialization, send cancellation, timeout, remote rejection, sensor ID matching, invalid reports, threshold equality and notification gating. Transport and thermal services are mocked.

A failed mitigation request still updates the cached state. An identical next request can return success without a new transmission. On hardware, compare the remote applied level with the cached value after an error or reconnect. The host tests cannot verify modem behavior, real temperature readings or cooling effectiveness. No policy, security or installation settings changed. These builds are for offline comparison only.

Continue with [thermal control and reporting](THERMAL-CONTROL.md).
