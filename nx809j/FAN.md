# NX809J cooling fan comparison

The isolated ARM64 build produces soc_fan.ko from source. It is excluded from the normal kernel build and all installation lists. **Do not load it.** The physical GPIO state, rail voltage, PWM polarity, tachometer timing and recovery behavior have not been verified on hardware.

The supplied vendor_boot and Coding-BR copies match each other. The July 20260709 device module has a different SHA-256 and a different duty step. The build requires an explicit reference directory, checks its digest and selects the corresponding constant. The checker independently reads the reference ARM64 instruction at 0xe38 and rejects a trial with the wrong profile tag. No runtime switch is added.

| Reference | Level 1 | Level 2 | Level 3 | Level 4 |
| --- | ---: | ---: | ---: | ---: |
| July device module | 5,500 ns | 11,000 ns | 16,500 ns | 22,000 ns |
| vendor_boot | 8,000 ns | 16,000 ns | 24,000 ns | 32,000 ns |

Both use the same level 5 path and raw percentage conversion. Coding-BR also lists decompiled fragments. This implementation uses the ARM64 reference rather than compiling those fragments.

## Evidence from the reference

| Location in .text | Behavior used in the trial |
| --- | --- |
| 0x44, 0x5a8, 0x8c4 | soc,fan binding, default pinctrl, fan,avdd regulator, fan,voltage, fan,speed-gpio and fan,pwm-gpio. The PWM child label or name begins with fan. |
| 0xc2c and 0x1024 | Disabling saves the level. A level written while disabled updates the saved setting. Enabling restores it. |
| 0xd94 | Levels 0 through 4 use a 40,000 ns period with the profile step above. Level 0 disables PWM. Level 5 selects a low GPIO and disables PWM using the device-tree period. |
| 0x116c | Raw requests 0 through 100 set 400 ns per point with PWM enabled. Raw 100 is a separate operation from level 5. |
| 0x4, 0xa98 and 0x130c | Falling edge count over 500 ms. Multiply by 40. Above 4,000 RPM at levels 3, 4 and 5 take the larger of this value and the edge count plus 13,000, 16,000 or 19,000 respectively. This models the reported value, not an independently measured speed. |
| 0x1424 through 0x156c | Recovery at or below 1,000 times the level. The pre-increment check permits attempts 0 through 10. A higher reading clears the counter. The off interval is 50 ms and power-up settles for 10 ms. |

## Differences and tests

The [comparison](fan-results.txt) checks all four attribute names, order, modes and callback type words. Their 0664 modes are preserved, including a missing read callback for raw PWM and a missing write callback for the speed count. All shared import versions agree. The strict comparison returns 1 due to the different helper sets. The kernel supplies all 41 requirements of the stock module. The trial shares 32 of them.

The trial requires an explicit voltage in the device tree and one matching PWM child. It requests both GPIOs, uses managed resources and the public PWM API, tracks its own regulator enable, rejects malformed inputs, and attempts to restore the gate on PWM failure. The reference directly calls the PWM controller. IRQ activation occurs in process context after a short sleep instead of inside the first timer callback. An expired read with an unfinished sample returns a timeout. Removal drains sysfs and timer activity. These choices affect timing and error handling.

Use the environment in QUALCOMM.md. Set FAN_REFERENCE to the July device directory or the extracted vendor_boot directory for the matching target. FAN is the isolated directory printed by the build. The host test uses mocks for the output and regulator functions and checks all six levels, all 101 raw requests, boundary RPMs, the recovery cap and rollback. It does not exercise a physical fan or a running IRQ controller.

```bash
bash nx809j/qcom/fan/build.sh "$FAN_REFERENCE"
bash nx809j/qcom/fan/test.sh "$FAN"
python3 nx809j/check-fan.py "$FAN_REFERENCE" "$FAN"
```
