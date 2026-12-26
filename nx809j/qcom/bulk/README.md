# NX809J platform batch

This opt-in build adds 51 external module candidates to seven isolated Kbuild groups. No driver is installed, loaded or added to the boot image. It uses the [same SM8850 source revision](https://github.com/LineageOS/android_kernel_qcom_sm8850/tree/4012e6925ca71bc6de5897c94d2dd68eb31c5553) as the thermal stages. The [manifest](sources.tsv) records group, output stem, source path and SHA-256 for each translation unit. The Git revision pins the accompanying headers.

| Group | Targets | Scope |
|---|---:|---|
| clock | 15 | Canoe and Alor clocks, RPMh, SCMI and debug multiplexers |
| fabric | 6 | NoC, BCM voting, debug and QoS |
| pins | 3 | Canoe, Alor and Chora pin controllers |
| geni | 6 | BAM, GPI, I2C, I3C, SPI and serial |
| phy | 10 | USB and UFS physical interfaces |
| regulator | 3 | AMOLED, RPMh and stub regulators |
| peripheral | 8 | LED, vibrator, NVMEM, IPCC, PDC, RNG, spinlock and RTC |

## Results and limits

[Dependency inventory](inventory.tsv) covers all 335 rows of vendor.tsv. The selected earlier Kbuild files and scripts name 151 distinct target modules. This pass maps 51 additional targets. A dash in the stage column means no match in those recipes. The remaining 133 rows can include existing common-tree drivers, work in other scripts or missing source. This is a build planning inventory, not a measure of boot readiness. The table counts direct users and lists transitive dependencies without selected targets. Hyphens and underscores are equivalent in this index. The outside names libarc4 and rfkill occur in the wireless dependency chains.

The [stock audit](results.txt) starts with [64 references](roots.txt), follows all their declared providers, verifies 108 SHA-256 digests against vendor.tsv and checks the dependency metadata. All 120 directed links had at least one shared import and export. All 395 version comparisons agreed within this stock set. The stock_checked column marks this subset. The counts exclude resolution against a newly built kernel.

The [interface report](interfaces.tsv) records stock version table sizes and source matches for each new candidate. All 148 recorded compatible strings were found. Extra source literals are shown separately. A match does not establish which device tree is active or whether the compiled aliases match.

The [table comparison](tables.txt) covers 117 selected arrays across 14 modules. For 389 frequency rows it compares the frequency, parent selector, divider encoding, M/N values and source frequency, including a separate zero terminator per table. It also compares 636 debug selectors and pre-dividers, 634 parent names and 579 pin number/name pairs. ARM64 absolute relocations supply the names. This does not check all clock operations, pin functions, voltage constraints or timing.

The staged input files were checked against their Git blobs. A local archive fixture generated all seven groups and reproduced the reports. GNU make expanded all 51 object mappings to existing C files. Altering one clock rate by 1 Hz or damaging a stock module caused a check failure. A dry comparison with no built outputs reported all 51 as missing. There was no prepared ARM64 kernel output or Module.symvers in this workspace. Compilation, linkage, source-built ABI comparison and hardware validation remain open.

## Run the batch

Use Python 3.10 or later with pyelftools. BOOT_MODULES is a flat directory containing the [reference modules](https://github.com/Coding-BR/zte-kernel-nx809j-drivers/tree/d2e37ef321b63c71bba26a5b7d0a71fd0ffa3445/reference_modules/full_vendor_boot). The local Git cache from [SYSMON](../../ZLOG.md) must contain the selected revision. NX_SYSMON_REPO can point to another local checkout containing it. Keep downloaded modules, temporary source trees and build outputs outside Git.

```bash
bash nx809j/qcom/bulk/build.sh "$BOOT_MODULES" stage
```

For the build use the complete kernel output, OBJECTS with providers and USB from [QUALCOMM.md](../../QUALCOMM.md), and the POWER, PERF and TRANSPORT directories from [GRAPHICS.md](../../GRAPHICS.md). Keep NX_OUT set to that build. The next command includes staging and the stock checks.

```bash
bash nx809j/qcom/bulk/build.sh "$BOOT_MODULES" build "$OBJECTS" "$POWER" "$PERF" "$TRANSPORT"
```

Each run prints a fresh output directory. Build mode preserves the existing security configuration, keeps normal modpost checks and runs all seven groups even after a compilation error. Review the individual group logs and comparison.log. A missing output or mismatch in version tables, selected module metadata or executable-section hashes fails the comparison. Executable differences can reflect compiler or relocation differences. Even identical sections do not establish equivalent device behavior.

## Next dependencies

The largest uncovered direct provider counts are coresight_csr (7), stm_core (5) and kmparam (4). The generic battery charger was excluded from this new batch because the stock path requires vendor services including nubia_hw_version, zte_misc and zte_power_supply. The existing charging work remains separate.
