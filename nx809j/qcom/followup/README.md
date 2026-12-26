# NX809J follow-up: remaining 12 + 21 stock ABI differences

2026-12-26. This is a compile-only reconstruction experiment. No modules,
kernel, boot image or firmware have been installed or tested on hardware.

## Results

| Measure | Previous | Now |
|---|---:|---:|
| Linked candidates of 133 | 121 | 131 |
| Selected stock ABI matches | 100 | 114 |
| Linked with ABI differences | 21 | 17 |
| No linked candidate | 12 | 2 |

Ten additional modules reached strict link, of which five match selected stock
ABI (aw86320, aw9620x, ftmmod, kmparam, leds_qcom_flash). Nine of the original
21 differing candidates now match: cdsprm, qpace_drv, zram, zsmalloc, fp_goodix,
zte_fingerprint, zlog_test, zte_led, nubia_hw_version. PCI imports now match, but
the three MSI export CRCs do not. Misc exports now match the three stock
exports, with the previous extra callback-detach export and lifetime-safety
imports intentionally retained.

The [complete 133-module ledger](results.tsv) and [33-target ledger](target-33.tsv)
report counts, matching symbol versions, metadata and executable-section hash
comparisons, and exact candidate file hashes. The separate [reproduction
table](reproduction.tsv) verifies the same comparison counts and selected
metadata for all 21 newly rebuilt comparison modules after a clean rerun of
build.sh. Reproducibility here means ABI results (not byte-for-byte whole-file
identity: output paths/debug metadata/local signatures may differ).

## Source-backed changes

* Older Nubia source pin 8de9d7cd9c27d419b33569e2d0480a40911afb68 contains four
  previously missed drivers: kmparam, pm_debug, ST54 eSE, ST21 NFC. Corrected
  kernel 6.12 callbacks, format types and the init-vs-exit annotation. The
  stock NFC binaries explicitly use noop_llseek; the trial uses that API.
  kmparam matches the stock executable-section hash, imports, exports and
  selected metadata. It retains the original read-only boot parameters and
  defaults; no security option was changed.
* The later Coding-BR/zte-kernel-nx809j-drivers branch at
  d2e37ef321b63c71bba26a5b7d0a71fd0ffa3445 includes four additional candidates:
  AW86320, AW9620X, FTM and AW86938 haptics. These contain a mix of C, published
  reconstructed assembly and explicitly listed section data (including the
  AW9620X ftrace trampoline). Not clean-room C recovery. No prebuilt .ko or
  extracted stock symbol-version table entered the build. All source and
  assembly-data hashes are pinned. Duplicate AW9620X alias removed because the
  generated alias already matches stock. FTM uses the real compiled kmparam
  and QCOM SCM provider; the provider's published no-argument prototype and
  stock call were checked. None of these candidates are hardware-approved.
* QPACE's stock qpace_consume_er receives the fourth argument in w3 at
  .text 0x8f0. Ported only the earlier published Qualcomm four-argument
  ring-consumption body and corresponding header (d0285f465f51504f74cdda503ceb405bbb389b95)
  onto the existing 4012e6925ca71bc6de5897c94d2dd68eb31c5553 source. No fabricated
  CRCs, no changes to unrelated urgent compression/trace logic.
* Qualcomm's zram/zsmalloc sources from the same earlier revision use this
  QPACE ABI, unlike the generic common-tree modules. Used the common 6.12
  filp_open_block API (also present in stock imports), target-scoped writeback
  and QPACE flags, and the corresponding allocator header. All 127 zram
  imports and 46 zsmalloc imports/12 exports match. No common-tree source
  or configuration was changed. These are alternate external candidates,
  not a unified kernel image with QPACE-integrated memory management.
* CDSP stock proc_create call passes dcvs_clients, mode 0, parent NULL and
  proc_ops with dcvs_clients_open, seq_read, seq_lseek, single_release. Added
  the missing proc entry alongside the existing Qualcomm debugfs entry and
  cleaned it before other teardown. Strict build matches all 68 imports and
  10 exports.
* Removed PCI's unused volatile deadline read introduced after the earlier
  published revision; stock does not import jiffies/jiffies_to_usecs in this
  module. All stock imports now match; the three MSI exports still have CRC
  differences. No IRQ-domain layout guessing.
* Restored the previous pinned ZLOG source comparison using the older
  Nubia source, rather than the newer experimental ZLOG provider whose export
  types differ. Rebuilt the four consumers against real generated provider
  tables. Selected ABI records match; this does not prove their private
  structure layouts, lifetimes or hardware behavior.
* Recovered the exact prior zte_misc input from the top-level Coding-BR
  source (Git blob 0bc91dedcade74a1e112386ae7b01bb37d674598, verified SHA-256).
  The other two pinned charging inputs are still not recovered; the earlier
  patch script correctly rejects different versions. The exact prior
  hardware source and hardware patch also build and now match selected stock ABI.
* QTI charger compiles with the previous isolated patch and exact recovered
  misc/hardware providers, and the newer **incomplete, ABI-different** OEM power
  supply provider. Its imports match only 79/85 stock records, and its
  dependencies differ. The flash LED imports/exports match using this
  experimental charger provider. These are **not safe to install or use for
  charging**; do not replace the current working driver. No unverified source
  hash or missing symbol was overridden.

## Remaining work

Two not linked: awp1921 (no usable source found; do not guess liquid cooling
pump register protocol), zte_tpd (strict compile from July source produced
706 error diagnostic lines, including pointer/int conversion, implicit
declarations, and self assignments; [diagnostics](tpd-diagnostics.txt)).
The upstream source disables several diagnostics; the trial preserved kernel
WERROR and did not disable CFI, modpost, section checks or signature checks.

12 of the original 21 remain different: PCI MSI, power key, download mode,
watchdog, QRTR plus its three transports, ZTE charger policy, ZTE misc,
ZTE power supply, and ZTE ramdisk reboot. Older Nubia pwrkey code exposes
the vendor timer implementation, but exact stock long-press/reset behavior
is not established; no speculative hardware/panic/reset port was made.
QRTR disassembly confirms stock reads in_thread at endpoint offset 0x10,
so removing that field would be wrong. Older vendor debug hooks were located
but the CRC type graph and safe cleanup need careful review. Three plausible
ramdisk callback prototype trials (char*, const char*, const unsigned char*)
did not generate the stock CRC and were discarded. Correct caller types,
not a modversion override, are required. The QTI and older ST54/PM/haptic
candidates mentioned above account for five new ABI-different candidates.
Retain the working stock drivers until all runtime comparisons are complete.

The reference firmware set is the existing internally consistent 335-module
NX809J Pro+ inventory. Exact correspondence to Global 11.0.18 is unverified.
The original common build Image, .config and Module.symvers hashes remain
unchanged from the first bulk pass. No module has been loaded.

## Reproduction

Build the previous strict common kernel, provider stages, platform/secure
subset and OEM subset following nx809j/qcom/remaining/README.md.
Set NX_PROVIDER_SYMVERS to the actual generated source-built provider tables
used by those passes, including the platform and secure subset, panel, Q6,
and July OEM table. Then:

```bash
export NX_OUT=/path/to/completed-common-build
export NX_PROVIDER_SYMVERS="...prior source-built Module.symvers paths..."
bash nx809j/qcom/followup/build.sh \
  /path/to/qualcomm.git /path/to/older-nubia.git /path/to/coding-br.git \
  /path/to/platform-output /path/to/july-oem-output \
  /path/to/panel-output /path/to/transport-output /path/to/stock
```

The script was run to completion with the same strict ARM64 toolchain, and
all 21 compared output modules matched the first-pass ABI counts. The expected
TPD failure is recorded separately; successful script completion does not
claim TPD or AWP1921 is linked. Previous stock hashes, provenance, and
full comparison tables remain in the earlier directory.
