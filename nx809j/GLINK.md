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

The comparison stage restores charger_policy_get_status as a regular export. It reads the policy supply's AUTHENTIC property, returns false on lookup or property failure and releases successful lookups. The ARM64 build matches the phone's export version 0x5e505530 and KCFI word 0x2fad8a96. The five dependency mismatches remain. The [full comparison](charging-results.txt) intentionally fails while the interfaces differ.

The original trial released a class_find_device reference before returning the supply and released it again when the caller finished. The patch transfers that reference to the caller on success. It balances failed property reads and rejects null or empty interpolation tables. Host tests exercise extracted C functions with stand-ins for device lookup and power properties. The original source fails the reference ownership test. The patched build passes. Hardware behavior and teardown under concurrency are untested.

### Battery data and policy reconstruction

The second patch applies only to the isolated trial. It reads nine scalar properties from the monitored simple-battery node and supports up to 20 temperature-specific open-circuit voltage tables and an optional resistance table. The caller owns the information structure. Device-managed tables are released on partial failure. Missing scalar properties return -EINVAL in the corresponding field. The trial rejects malformed table pairs and uses bounded nearest-temperature lookup. These defensive choices can differ on malformed input. No battery profile, vendor ID, current limit or voltage limit is supplied as a fallback.

The stock module's battery vendor getter zeroes its resistance buffer before attempting decimal conversion. The trial preserves the resulting failure. The host tests supply synthetic values directly to the conversion helper. They do not identify the phone's pack. The stock design capacity path reads CHARGE_FULL_DESIGN from the battery supply.

With CONFIG_HZ=250, the seven policy queue calls use 25, 50 or 1250 ticks (100 ms, 200 ms or 5 s). A separate power-supply registration call uses three ticks. The reconstructed policy lists AUTHENTIC, ONLINE and PRESENT in stock order. It advertises AUTHENTIC as writeable but returns -EINVAL and queues a refresh for that write, as seen in vendor_boot. The USB and charging paths now use the 19-entry ZTE enum. The checker reads the attribute names and indices from both ARM64 files and compares the immediate delay arguments at the seven policy call sites using llvm-objdump.

| Staged module | Matching stock imports | Matching export CRCs | Matching exported function KCFI words |
| --- | ---: | ---: | ---: |
| zte_misc | 27/27 | 1/3 | 2/3 |
| zte_power_supply | 63/66 | 7/28 | 26/26 |
| zte_charger_policy | 35/40 | 1/1 | 1/1 |

All three export name sets match. The trial retains the GPL-only supply exports from the comparison source. Stock uses regular exports for all 28. No export restrictions were relaxed. The misc module also imports kfree for cleanup. The callback registration interface now uses a common typed structure, but its KCFI word still differs. The policy still depends on incompatible versions of that registration function and four supply functions. Matching KCFI words alone cannot establish structure layout, behavior or version compatibility. Keep all three modules out of device builds.

The build asserts observed offsets in the supply and battery structures. Host tests with UBSan cover allocation rollback, malformed tables, pack conversion, supply notifications, duplicate callback registration and 54 policy flag combinations. These tests use mocks. Runtime locking, removal races, actual device-tree contents and charging hardware remain unverified.

The optional stage expects a directory containing the three original C files named after the modules in the table. Only those files are copied. Their SHA-256 checks must pass before patching. The script does not execute external build recipes or modify the source checkout. Set CHARGING to the printed output directory.

```bash
bash nx809j/qcom/charging/compare.sh "$CODING_BR_SOURCES"
bash nx809j/qcom/charging/test.sh "$CHARGING"
python3 nx809j/check-charging.py "$BOOT_MODULES" "$CHARGING"
```
