# NX809J PMIC GLINK comparison

The PMIC driver was seeing the common kernel's linux/remoteproc/qcom_rproc.h. The staged overlay now selects the header from the same Qualcomm revision as the driver. Its linux/remoteproc.h include supplies the device-tree declarations. This removes the need to edit the source to add linux/of.h. The clean ARM64 build generates 0xb0110b62 for pmic_glink_register_client, matching the phone. The previous build generated 0xe4412139. No version override is used.

All seven clients agree on the three GLINK API versions. The provider, alternate mode, USB Type-C UCSI, ADC, PMIC debug and battery debug also match the phone's executable section hashes, required and exported version tables, selected module metadata and normalized .text relocations. The checker resolves string references by content when the string table has been reordered. It does not verify signatures, every ELF section or hardware behavior.

The charger logger matches all 34 required versions and selected metadata. Its probe has different code around debugfs error handling. The generic battery charger matches 66 of 81 requirements and all three exports. Its dependency list differs. It lacks the device-specific power-supply registration, callback and charger capability queries. **Do not install the generic charger or use it to choose charging limits.** All six additional clients are isolated build comparisons.

## Reproduction

Use the build environment and directory variables from [GRAPHICS.md](GRAPHICS.md). BOOT_MODULES must contain the extracted vendor_boot modules. Set CLIENTS to the directory printed by the first command. The checker pins this phone's battery module separately because it differs from the Coding-BR inventory.

```bash
bash nx809j/qcom/glink-clients.sh "$OBJECTS" "$TRANSPORT" "$DISPLAY"
python3 nx809j/check-glink.py "$BOOT_MODULES" "$TRANSPORT" "$CLIENTS" --strict
```

The [strict comparison](glink-results.txt) returns 1 while the logger and charger differ. The earlier transport build fails at the provider version check. No modules are loaded.

## Coding-BR cross-check

Three sources from [Coding-BR's inventory branch](https://github.com/Coding-BR/zte-kernel-nx809j-drivers/tree/codex/nx809j-live-stock-inventory/vendor/qcom/opensource/zte-drivers) were compiled together in a separate directory. The table shows stock names with matching versions against this phone's vendor_boot. These trials are excluded from the 86 candidates.

| Module | Source blob | Imports | Exports |
| --- | --- | ---: | ---: |
| zte_misc | 0bc91dedcade74a1e112386ae7b01bb37d674598 | 24/27 | 1/3 |
| zte_power_supply | f345952a7dc763416e6d58df583e36213d310c8e | 55/66 | 6/28 |
| zte_charger_policy | 1b07389d49e74b80b6a5ff5b2485ef782883753d | 35/40 | 0/1 |

The policy source defines charger_policy_get_status but does not export it. All five import mismatches are supplied by the other two trial modules. The power-supply source returns -ENODEV unconditionally from zte_power_supply_get_battery_info. The phone's function reads the device tree and allocates battery tables. These differences prevent treating the reconstructed trio as stock providers.

### Isolated policy and lifetime fixes

The comparison stage restores charger_policy_get_status as a regular export. It reads the policy supply's AUTHENTIC property, returns false on lookup or property failure and releases successful lookups. The ARM64 build matches the phone's export version 0x5e505530 and KCFI word 0x2fad8a96. The first patch alone left five dependency mismatches. The provider changes below resolve all five. The [full comparison](charging-results.txt) intentionally fails while the interfaces differ.

The original trial released a class_find_device reference before returning the supply and released it again when the caller finished. The patch transfers that reference to the caller on success. It balances failed property reads and rejects null or empty interpolation tables. Host tests exercise extracted C functions with stand-ins for device lookup and power properties. The original source fails the reference ownership test. The patched build passes. Hardware behavior and teardown under concurrency are untested.

### Battery data and policy reconstruction

The second patch applies only to the isolated trial. It reads nine scalar properties from the monitored simple-battery node and supports up to 20 temperature-specific open-circuit voltage tables and an optional resistance table. The caller owns the information structure. Device-managed tables are released on partial failure. Missing scalar properties return -EINVAL in the corresponding field. The trial rejects malformed table pairs and uses bounded nearest-temperature lookup. These defensive choices can differ on malformed input. No battery profile, vendor ID, current limit or voltage limit is supplied as a fallback.

The stock module's battery vendor getter zeroes its resistance buffer before attempting decimal conversion. The trial preserves the resulting failure. The host tests supply synthetic values directly to the conversion helper. They do not identify the phone's pack. The stock design capacity path reads CHARGE_FULL_DESIGN from the battery supply.

With CONFIG_HZ=250, the seven policy queue calls use 25, 50 or 1250 ticks (100 ms, 200 ms or 5 s). A separate power-supply registration call uses three ticks. The reconstructed policy lists AUTHENTIC, ONLINE and PRESENT in stock order. It advertises AUTHENTIC as writeable but returns -EINVAL and queues a refresh for that write, as seen in vendor_boot. The USB and charging paths now use the 19-entry ZTE enum. The checker reads the attribute names and indices from both ARM64 files and compares the immediate delay arguments at the seven policy call sites using llvm-objdump.

### Shared ZTE interfaces

| Staged module | Matching stock imports | Matching export CRCs | Matching exported function KCFI words |
| --- | ---: | ---: | ---: |
| zte_misc | 27/27 | 3/3 | 3/3 |
| zte_power_supply | 63/66 | 28/28 | 26/26 |
| zte_charger_policy | 40/40 | 1/1 | 1/1 |

The ARM64 build generates all five policy dependency versions from source. The [comparison](charging-results.txt) also checks the three ZTE interfaces imported by the phone's qti_battery_charger.ko. It pins the same vendor_boot digest as check-glink.py. The three misc export versions also agree with the separate 20260709 vendor_dlkm sample. The two misc binaries have different import lists.

The earlier Nubia [supply header](https://github.com/nubia-8550-kernel/kernel_platform_msm-kernel/blob/8de9d7cd9c27d419b33569e2d0480a40911afb68/include/vendor/common/zte_power_supply.h), [supply implementation](https://github.com/nubia-8550-kernel/kernel_platform_msm-kernel/blob/8de9d7cd9c27d419b33569e2d0480a40911afb68/drivers/vendor/common/power/zte_supply/zte_power_supply_core.c) and [misc header](https://github.com/nubia-8550-kernel/kernel_platform_msm-kernel/blob/8de9d7cd9c27d419b33569e2d0480a40911afb68/include/vendor/common/zte_misc.h) provided declaration and lookup references. No board-specific limits were taken from that kernel. The public types now live in shared headers. The version generator includes the nested thermal types and formal parameter names. The build verifies the 0x4c0 supply size and observed offsets. The callback record contains a cleanup slot and a context pointer. All 13 policy callback type words agree with stock. The misc driver matches 39 parameter modes and the order of all 36 registration slots. Only three slots retain group write access. The two reporting parameters have stock mode 0644 and no setter.

Single and array lookups now match the parent device node. The array helper enumerates supplies under one referenced parent, retains a device reference for each successful result and stops at the caller's capacity. Explicit references keep the existing put path balanced.

The trial matches all 66 stock supply imports, 28 export versions and 19 property slots. The sysfs table uses 88-byte records with inline names. Visibility uses the descriptor before the supply is fully registered. The strict check still exits 1. Seven additional imports support supply lifetime, lookup and formatting, and all 28 supply exports retain their GPL-only restriction where stock uses ordinary exports. The misc lookup uses strcmp without a separate strlen call.

The policy worker now unwinds failed registrations before retrying. Removal joins probe work, unregisters the notifier, detaches this owner's callbacks, waits for readers and drains the alarm and timeout worker before freeing resources. The additional GPL-only nx_zte_detach_callbacks export means the trial consumers require the rebuilt misc module. All 40 stock policy imports match. The delay checker recognizes a branch to a shared queue call in the ARM64 output.

Host tests under UBSan cover allocation rollback, malformed tables, pack conversion, supply notifications, parent lookup, duplicate registration, typed dispatch and 54 policy flag combinations. They also exercise 11 probe failures, retry, repeated cleanup and detach during a blocked callback. The mocks cannot verify kernel locking, real device-tree values or hardware charging. Do not install these modules.

The optional stage expects a directory containing the three original C files named after the modules in the table. Only those files are copied. Their SHA-256 checks must pass before patching. The script does not execute external build recipes or modify the source checkout. Set CHARGING to the printed output directory.

```bash
bash nx809j/qcom/charging/compare.sh "$CODING_BR_SOURCES"
bash nx809j/qcom/charging/test.sh "$CHARGING"
python3 nx809j/check-charging.py "$BOOT_MODULES" "$CHARGING"
```

### Board identification and charger capability queries

Use [Coding-BR's hardware driver](https://github.com/Coding-BR/zte-kernel-nx809j-drivers/blob/fddb80c06ad6b9d1b972026d1d0711d82030f191/kernel_development/drivers/reconstructed/nubia_hw_version/nubia_hw_version.c) and its adjacent header at that revision. The script verifies both inputs and applies hardware.patch in a separate scratch directory. Set HARDWARE to the directory it prints.

```bash
bash nx809j/qcom/charging/hardware.sh "$CODING_BR_HW_DIRECTORY"
python3 nx809j/check-hardware.py "$BOOT_MODULES" "$HARDWARE"
```

The [older Nubia lookup declaration](https://github.com/anrui2032/android_kernel_nubia_sm8150/blob/eeecda0c5784acc8985dcb050c030c4e3495e57f/drivers/nubia_hw_version/nubia_hw_version.c) and [GPIO record names](https://github.com/ztemt/NX531J_M_kernel/blob/e64b5e1d14e4cbfbb9cc74abc98a5fb6eedaec22/drivers/power/ztemt_hw_version.h) helped identify the RF interface. Board and RF values come from the phone's nubia_hw_version.ko, whose digest matches the 20260709 dump. Five PCB records and five regional records differed in the original trial. The sysfs RF lookup now selects by both GPIO fields. The patch leaves the 80 W and 100 W predicates unchanged. These report hardware capability and do not set a charging limit.

The [hardware comparison](hardware-results.txt) passes all 25 imports, five exports, three executable section hashes, both board tables, the device match table and 379 normalized code relocations. It compares string contents, named object targets and the lookup arrays referenced by this build. The unpatched source fails the RF export, both board tables and code comparisons. Object placement, writable data, module signatures, GPIO sampling on hardware and actual power negotiation are outside this check. All four trial drivers remain excluded from the regular build.

## NX809J Qualcomm charger comparison

This separate trial builds on the unmodified GLINK client stage. It requires the matching rebuilt ZTE modules and hardware provider. No boot image, default build or module installation list changes. **Do not flash or load the trial.**

The [ARM64 comparison](qti-results.txt) pins the same vendor_boot charger as check-charging.py. It matches all 81 stock import versions, all three export versions and selected metadata. Both 96-byte descriptors, the property arrays and both 40-byte callback records match after checking relocation targets by name. The nine function comparisons use the four bytes preceding each entry point (KCFI type), which cannot establish equivalent behavior.

| Stock path | Evidence and trial behavior |
| --- | --- |
| zte_battery | Offsets 0x33e0–0x3550. Property 3 uses the existing USB ICL helper with -1 or 49000. Property 4 writes battery ID 31 with UINT_MAX or zero. The trial rejects nonbinary values and updates cached flags only when the helper returns success. The generic GLINK helper can return success while offline. |
| zte_usb | Offsets 0x3554–0x368c. Properties 17 and 18 read USB IDs 14 and 15 as booleans. Suspend advertises write access but its setter rejects the operation. Unknown IDs return EINVAL. |
| charge_type_oem | Offset 0x33c. Read USB ID 13 and report decimal with newline. |
| screen_on | Offsets 0x1dc and 0x30c. Starts on. Battery ID 38. Reapply current thermal level after 70 seconds on or 1 second off. Request a capacity refresh after 50 ms on wake. The trial checks the write before scheduling work. |
| Capacity | Offset 0x1f64. Poll battery ID 4 after 10 seconds, then every 10 seconds on or 600 seconds off. Notify on change from a nonzero previous sample. Preserve the previous sample on read errors. The two optional polling masks start at zero. Poll selected battery and USB IDs within their allocated property counts. |
| Thermal | Probe near 0xa58 and selection at 0x2c64. Both complete tables compare byte for byte. The trial requires the matching hardware predicate and an exact 20 or 40 element device-tree array. It uses the smaller of the original validated limit and the matching bank entry. Level zero retains the firmware limit. Higher levels stop at the last entry of a ten-element bank. An unsuccessful wireless read returns an error. These bounds differ from stock. |

Supply property dispatch and change notifications now use SRCU. Unregister marks a supply as removing and drains existing readers before releasing its driver's managed data. The charger shuts down both delayed workers and detaches its callbacks before transport teardown. Real device removal, concurrent thermal updates and GLINK reconnection still require validation.

### Fast capacity and the charger class

The vendor_boot image contains 13 base trees with a qcom,battery-charger node. The qcom,fast-capacity-enable property was absent from the supplied image. Board overlays and the live merged tree were unavailable. Probe checks the actual flag. The trial uses the one-entry stock match table and screen_is_on or the screen_on callback in place of the generic panel subscription and PMW6100 class.

The notification path at 0x255c gates property work on that flag. The trial reads OEM type, capacity, status and current. For online type 7 transitions, it seeds hundredths from the low four bits of one random byte when the displayed integer changes. It queues reporting after one second. The worker uses boot time, handles a 16-second reporting window, clamps current-based delays to 120–500 ms and sends capacity=%d change events. The fractional value is display-only. The 16-second cutoff applies when no whole-number override is active. The temporary display state is described below. A notification gate and synchronous cancellation drain both workers before teardown.

The checker walks the actual class array and compares all 58 names, modes, callback types and their order. It also checks 40 stock ARM64 immediate and opcode-load patterns for the 31 numeric battery and wireless fields. This is a static consistency test. Resistance ID and ADSP debug use separate 16-byte messages (opcodes 0 and 256). The trial validates response sizes and propagates transport errors. Stock extended debug logging is omitted. Writing firmware controls, including wireless voltage, OTG and gauge reset, has not been tested on hardware. Do not run these experiments on a device.

The strict comparison exits 1 for two extra imports. The trial retains kernel_power_off for the existing emergency low-voltage check where the stock driver logs and skips that call. It also requires nx_zte_detach_callbacks for safe teardown. The work does not change signature verification, module version checks or the production boot configuration.

Use the output directories printed by glink-clients.sh, transport.sh, display.sh, charging/compare.sh, the provider build and charging/hardware.sh. Set QTI to the new comparison directory before running the two checks.

```bash
bash nx809j/qcom/charging/qti.sh "$CLIENTS" "$TRANSPORT" "$DISPLAY" "$CHARGING" "$NX_PROVIDERS" "$HARDWARE"
bash nx809j/qcom/charging/test-qti.sh "$QTI"
python3 nx809j/check-qti.py "$BOOT_MODULES" "$QTI"
```

The UBSan host test extracts the staged callbacks and works with mocked GLINK, timers and locks. It checks property IDs, cache behavior on failures, scheduling, stop handling, polling mask bounds, fractional reporting, bank indexing and lower limits. It cannot measure charge current or validate the board configuration.

### Whole-percentage transitions

The stock report worker at 0x1518 compares the rounded gauge percentage with two separate values. One holds hundredths for events and the other is the temporary whole percentage exposed as fake_soc. The read at 0x3174 selects that second value only with the device-tree gate enabled and a value from 0 through 100. The trial keeps the original attribute mode. The gauge, thermal decisions and shutdown check still use the raw firmware measurement.

| State | Reconstructed behavior |
| --- | --- |
| Type 7 starts, 0x1e1c | Seed from a positive valid displayed value or rounded gauge. Reset the discharge hold on entry. |
| Charging, 0x1690 | Clear the override when the integer part catches up. Hold at the fractional boundary or advance to the gauge on a larger jump. |
| Full, 0x1880 | Advance one hundredth while behind. Publish whole changes, retry after 200 ms when behind or 1500 ms when ahead, and release at equality. |
| Paused, 0x1670 | Hold a differing override for 60 seconds between checks. Release at equality. |
| Discharging, 0x1910 | Hold for the first minute. Then decrease by one point per minute while above the gauge. |
| Other charger, 0x19a4 | Raise a lower displayed value by one point. Wait 30 seconds if more than two points remain, otherwise 60 seconds. |

The trial tracks retry counts per device and treats a disabled charging flag as a pause. Disconnect allows a fresh type 7 session. A failed status read, invalid sample or lost transport in the report worker releases the temporary display value. The test suite exercises all 10,201 gauge/display pairs with host mocks, including the device-tree gate, and specific full, retry, timeout, unplug and reconnect sequences. These are tests of reconstructed rules, not recordings of a running phone.

### Charger logger probe

Run `python3 nx809j/check-logger.py "$BOOT_MODULES" "$CLIENTS"` after building the generic clients. The [focused report](logger-results.txt) checks the stock hash, version tables, selected metadata, the text after probe and its relocations relative to the end of probe. All 1,968 bytes and 127 relative relocations in that region agree. The stock Android Clang 19.0.1 probe is 836 bytes. Debian Clang 19.1.7 produced 820.

The four file checks in stock branch on unsigned carry after adding 4095. The trial branches on carry with a nonzero result after adding 4096. Both reject the same error pointers from -4095 through -1. The checker follows these five failure branches including directory creation. It verifies the four 0600 file modes, log call, directory cleanup after file failure, GLINK unregister and EINVAL error reporting. It assumes a nonzero error survives into the cleanup branch. This is a static path check, not a runtime fault injection or complete proof of probe equivalence. No source or permissions were changed to force identical code generation. The full executable comparison remains strict.
