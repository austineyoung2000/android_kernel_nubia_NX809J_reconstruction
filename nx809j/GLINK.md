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

The trial matches all 66 stock supply imports, 28 export versions and 19 property slots. The sysfs table uses 88-byte records with inline names. Visibility uses the descriptor before the supply is fully registered. The strict check still exits 1. Four supply imports differ by addition, and all 28 supply exports retain their GPL-only restriction where stock uses ordinary exports. The misc lookup uses strcmp without a separate strlen call.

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
