# NX809J bulk ABI review: 27 remaining differences

Reference is the pinned Coding-BR Pro+ 335-module inventory, NOT independently
verified Global 11.0.18 GB. All 335 candidates remain selected and unsigned.
No load, flash, boot, or real thermal/power/USB/NFC validation was performed.

## Actual improvements

- 5 newly exact: sysmon_subsystem_stats, smp2p_sleepstate, st54jnfc,
  msm_gpi, i3c_master_msm_geni.
- msm_show_resume_irq now covers every stock import and export CRC with five
  additional safe cleanup imports. 21 missing imports restored through actual
  OEM freezer notification and stock-observed thermal IRQ wake interfaces.
- Rebuilt i2c_msm_geni, spi_msm_geni and msm_geni_serial together with GPI:
  all three retain exact reference ABI and metadata; command enum is now
  consistent across the five-module group.
- Separate unselected regmap trial covers every stock record, with extra
  add_taint. It compiles the guarded OEM write path but does not enable it at
  runtime. Keep the existing selected read-only driver unless exact Global
  and device register/permission limits justify a change.
- Final selection: 313 exact, 9 full-with-extras, 13 partial; zero unresolved
  hard symbol/CRC/provider-owner or declared module edges. 297 static-clear
  vendor candidates; 98/112 normal and 292/331 recovery closure nodes clear
  static holds. One missing softdep reference remains (phy_msm_snps_hs).
  The optional prior candidate is not a verified stock artifact.

## Source evidence

The NX729J OEM kernel commit 8de9d7cd9c27d419b33569e2d0480a40911afb68
provides the freezer-notification code and msm_gpi command enum. Stock
geni_gsi_common_request_channel stores INIT=1; stock gpi_config dispatches
1..4. Preserve actual older OEM enum with DEFAULT and DEEP_SLEEP_INIT,
without adding an unobserved deep-sleep handler. DEFAULT-only trial matched
8/13 exports; adding the complete published enum matched 13/13 through the
ordinary compiler-generated version process. No guessed CRCs. The old
platform-revision trial from the prior batch still matched only 8/13.
The three exact clients were rebuilt despite unchanged ABI to prevent
mixing numeric command protocols. No edits to common kernel or ABI rules.

Stock sysmon contains proc_create calls for master_adsp_stats and
master_cdsp_stats, mode 0, with proc_ops relocations to the same show/open,
seq_read, seq_lseek and single_release callbacks as the donor debugfs
interfaces. Restore those read-only names and guarded removal; create only
after successful initialization and return errors on initialization failure.

smp2p_sleepstate donor calls __pm_relax after wakeup_source_unregister
(which destroys the object). Stock lacks the redundant call. Remove it and
fix unreachable notifier unwind. No change to normal wake behavior.

NFC stock lacks clk_prepare, clk_enable, devm_clk_get and the software
clock-select function/log strings. The selected stock-specific candidate
omits the donor-only clock acquisition path, retains the board/pinctrl
and deselect paths, and must be held for Global clock wiring validation.

Resume-IRQ uses the older OEM cgroup-freezer notifications and exact stock
cpufreezer/unfreezer names and uevent format, state default, GIC debug mask
default, binder UID/async threshold, and thermal callback wakeable=1. Use the
common kernel's legacy_freezer structure layout, RCU, per-event allocations,
bounded sysfs input, safe unregister/quiescence, ordered workqueue teardown.
Five additional imports are deliberate. This is source alignment, not
proven exact OEM freezer semantics or a hardware-approved boot candidate.

## Remaining differences

bulk-abi-review.tsv includes every one of the original 27 with full
before/after missing, changed, extra import and export symbol names.
Do not remove necessary cleanup (workqueue, callback/SRCU, tracepoint,
regulator/GPIO, device lifetime) to obtain a cosmetically exact match.
Do not fabricate PCI/TPD/ramdisk types, fan/repeater board behavior,
or intentionally stop watchdog servicing or trigger a kernel panic.
The prior 335-module inventory is preserved; only six explicitly better
candidates and three exact consumer rebuilds replace prior pins.

## Reproduction

From the existing audited workspace with recovery94/, normal49/, next17/,
restored-transport/, mirrors/nubia8550.git, kernel/ and out/, activate the
same toolchain/environment and run build.sh. It refuses to overwrite
abi27/, verifies unchanged common outputs and hash of OEM resume input,
stages with context-checked patches, filters only existing genuine provider
records for the five-module group and compiles 9 selected candidates plus
the separate regmap trial. Run integration/audit.py with --prior-inventory
recovery94/audit/inventory.tsv, six --improve paths and three
--refresh-exact paths as in the final audit. These options reject ABI
regression and require exact stock metadata, and pin every other prior
artifact; no automatically substituted candidates. Source-only repository,
no stock or built .ko files committed.

Before loading any candidate, require exact Global reference and manifests,
signature/trust, partition/DT/firmware and physical test validation.

Clean independent rerun: all 10 output files (9 selected and 1 diagnostic)
were byte-for-byte identical to the initial builds, including code and ABI.
