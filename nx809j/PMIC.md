# NX809J PMIC and restart drivers

These seven isolated ARM64 builds use [pinned Qualcomm sources](https://github.com/LineageOS/android_kernel_qcom_sm8850/tree/4012e6925ca71bc6de5897c94d2dd68eb31c5553/drivers). The only source change is [reasons.patch](qcom/pmic/reasons.patch).

The original reboot notifier matched the stock executable code but lacked two data rows. The stock reasons object has nine 16-byte records including its terminator. Its string relocations at offsets 96 and 112 resolve to `ftmmode` and `LONGPRESS`. The bytes at offsets 104 and 120 are 0x21 and 0x22. The patch restores those pairs in order. The existing dm-verity records and all security settings are unchanged. These are reason codes. Bootloader handling has not been tested.

| Module | Matching imports | Matching exports | Matching executable sections |
| --- | ---: | ---: | ---: |
| qcom-i2c-pmic | 39 | 0 | 3/3 |
| qcom-spmi-pmic | 19 | 1 | 3/3 |
| nvmem_qcom-spmi-sdam | 12 | 0 | 3/3 |
| qcom-pmic-ecid | 22 | 0 | 3/3 |
| reboot-mode | 16 | 4 | 1/1 |
| qcom-pon | 11 | 0 | 3/3 |
| qcom-reboot-reason | 9 | 0 | 3/3 |

Two clean builds produced identical [reports](pmic-results.txt). The checker rejected the unpatched reboot table. It verifies stock SHA-256 values, versioned imports and exports, selected metadata, executable section hashes, resolved text and lifecycle references, and data with 53 relocations. For ECID it compares named objects because the driver and sysfs data appear in different order. The I2C suspend rate limiter has a different compiler suffix but identical section bytes and reference offsets. Whole module files can still differ.

## Reproduce

Use the prepared kernel output and platform source cache from [ZLOG.md](ZLOG.md), or set NX_SYSMON_REPO to an existing checkout containing the linked revision. TRANSPORT is the build directory printed by qcom/transport.sh. Set STAGE to the directory printed by the PMIC build. BOOT_MODULES contains the flat stock module references.

```bash
bash nx809j/qcom/pmic/build.sh "$TRANSPORT"
bash nx809j/qcom/pmic/test.sh "$STAGE"
python3 nx809j/check-pmic.py "$BOOT_MODULES" "$STAGE" "$NX_OUT/Module.symvers" "$TRANSPORT"
```

GCC host tests with undefined behavior sanitization exercise extracted callbacks against synthetic inputs and mock registers. Coverage includes 10,240 interrupt configurations, revision handling, 16,896 storage ranges including read-only bytes, ECID formatting, default and unknown modes, power-on register masks and all eight restart commands. No real identifier was collected. No modules were installed, no device storage was written and no reboot was requested.

Continue with [PMIC I/O and power telemetry](PMIC-IO.md).
