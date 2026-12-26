# PCI MSM, ZTE Touch Panel and ZTE Ramdisk Reboot — bulk audit

Baseline remains the 335-module Pro+ reference. Exact NX809J Global
11.0.18 GB binaries/source metadata are not yet supplied. The three
stock ELFs have version records and symbol tables, but no DWARF or BTF
type graph. No CRC override, forced module version or non-permissive
CFI relaxation is used. No runtime tests performed.

## PCI MSM
- 201/201 stock import CRCs, 13/16 export CRCs, selected metadata match.
- Three differing exports' KCFI entry words match exactly.
- Fourteen selected accessed field offsets/array stride match candidate
  DWARF layouts; see pci-layout.tsv. This does not establish every
  member or nested type. The device of_node load is 0x2e8 at 0x1b4.
- Genuine compiler type-only probes with opaque declarations, minimal
  irqdomain/device headers, and irqdomain/device/MSI/PCI/IRQ headers
  did not match. A diagnostic copy of the common irqdomain.c with these
  same typed exports generated yet another set, while the real common
  irq_domain_remove and irq_domain_set_info control CRCs stayed
  372b9af9 and 204312b5, exactly matching stock PCI imports.
- Leave the real source unchanged. Do not install diagnostic stubs.

## ZTE Touch Panel
- 152/153 stock imports, 3/5 stock exports, selected metadata match.
- Both discrepant touch export KCFI words match. Earlier historical
  ZTE header prototypes correct. The actual exports.o stable CRCs
  reproduced via gendwarfksyms. A diagnostic copy of common input.c
  with the same typed export declarations gives different CRCs but
  retains input_event CRC 9c6be304, matching stock and candidate.
  The common input_mt_report_slot_state import also matches 61e6a0fd.
- Earlier opaque and full-header diagnostics and the new common-context
  diagnostic all fail to match the stock export CRCs. Keep existing
  per-device proc lifetime behavior. No affected source change.

## ZTE Ramdisk Reboot
New isolated source patch retains all 30 stock imports, selected module
metadata and stock KCFI entry signature; 39 candidate imports. Export
CRC is still 478f535b vs stock 202c6005. The nine added imports are
genuine allocation, mutex, IO-copy and cleanup functionality.
- Guard NVMEM write against interrupt/atomic/IRQ-disabled contexts.
  Serialize export access with probe/remove, validate exactly one
  written byte, propagate API failures rather than silently succeeding.
  Do not connect watchdog bark or reboot trigger to this implementation.
- Null guard before string searches, use bounded copied IO snapshot
  instead of scanning mapped IO through ordinary string operations,
  balance DT phandle reference.
- Preserve /sys/kernel/ramdiskboot/ramdisk_nvmem name, permission and
  parsing format. Allocate independent kobject with release callback,
  clean up sysfs, NVMEM cell and references on failure/removal; guard
  singleton lifetime and separate sysfs output locking.
- Parser host ASan/UBSan fixture checks null input, bounded destination,
  CRLF, missing newline and long line. It does not simulate kernel
  NVMEM, concurrency or hardware. Strict fresh modules build repeated
  CRCs, selected metadata and executable-section hashes.

## Reproduction
Build patched ramdisk via build.sh using the SHA-verified source stage
from remaining/oem.py. Tests use actual extracted parsing functions,
not a separately rewritten parser. See type-evidence.tsv for compiler
diagnostic results. KCFI bytes are literal four bytes before the
function entry (little-endian). Nonstable diagnostics were offline
gendwarfksyms on the existing object, not alternate production builds.
No type-only objects are committed or part of the build.

Global reference capture: ../global-reference/README.md.
133 of 133 linked; 119 exact selected ABI, six full stock record
coverage with extras, eight partial. All six target export CRCs remain
unresolved; only ramdisk source changed in this pass. Original .config,
common Module.symvers and Image unchanged.
