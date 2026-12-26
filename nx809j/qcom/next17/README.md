# NX809J: third bulk pass — 17 ABI-different modules

2026-12-26. Compile-only reconstruction. The kernel and modules are **not**
a tested bootable set; no module was installed or loaded. Keep working stock
drivers, especially battery, watchdog, NFC/eSE and haptic, on real hardware.

| Classification (133 target modules) | Previous | Now |
|---|---:|---:|
| Strictly linked isolated candidates | 131 | 131 |
| Exact selected stock symbol-version records and metadata | 114 | 118 |
| Full stock records and metadata, with additional imports or exports (newly audited) | — | 6 |
| Other linked candidates with missing/differing records | 17 (not subdivided) | 7 |
| Not linked | 2 | 2 |

Of the 17 targets, four now match the exact selected ABI (qrtr_gunyah,
qrtr_mhi, qrtr_smd, st54jese). Six more cover every stock import and export CRC
and selected metadata but intentionally have additional records; they are not
counted as exact. Seven remain partial. The [17-target ledger](target-17.tsv)
records all counts, exact changed/missing/additional symbols, metadata match
and file hashes, and [results.tsv](results.tsv) accounts for all 133 targets.
The [reproduction table](reproduction.tsv) compares *all* symbol versions
and metadata for the ten rebuilt modules in two independent strict ARM64
stages (not a claim of identical whole-file binaries).

## Changes
- QRTR: older Nubia 8550 (8de9d7cd9c27d419b33569e2d0480a40911afb68,
  net/qrtr/af_qrtr.c) ZTE suspend/resume diagnostic control and three RX
  diagnostic sites ported onto the previous Qualcomm pin. Preserve
  in_thread in the endpoint. Stock trace strings and parameter corroborated
  from stock ELF. Atomic budget, no duplicate payload bytes in printk,
  optional registration failure (do not break networking for diagnostics),
  and unregister + synchronization on module exit. The normal compiler
  now emits all eight stock export CRCs including all three endpoint CRCs,
  no CRC overrides. All 145 stock imports match plus four trace teardown
  imports. Three dependent transports match exact selected ABI.
- Historical charging source: fetched earlier July commits, verified the
  SHA-256 pins in charging/compare.sh; previous patches apply without
  modification/force. zte_power_supply.c from
  9bdcc95d4129417cd3a94a3395f5f9d432b886e3, blob
  f345952a7dc763416e6d58df583e36213d310c8e;
  zte_charger_policy.c from 80c24f970da55cb8eb524175f9ae3afc71ad6e28,
  blob 1b07389d49e74b80b6a5ff5b2485ef782883753d. zte_misc input from
  d2e37ef321b63c71bba26a5b7d0a71fd0ffa3445 as in the preceding pass.
  The historical audit.tsv and july.tsv preserve examined source hashes.
  All 28 supply and one policy exports now match. All their stock imports
  match, with extra lifetime/validation imports from the existing patch
  chain. Misc uses the original exact length + bounded comparison while
  retaining SRCU and detach protection; all 27 stock imports and three
  stock exports now match plus the additional lifetime records.
- QTI: relink with these real providers and older compiled ZLOG. The stock
  callback checks opcode 0x101 and message size 0x110; the first byte of
  text is at offset 0xc; it scans 128 bytes for battery OVP, hard reset
  and soft reset. These three diagnostic events and PMU client identity
  are backed by the older Nubia published QTI code and stock ELF string/
  relocation analysis. The added handler bounds firmware text logging
  and checks a header exists before dereferencing. No new charging
  thresholds or actions. The provider owns the named persistent client
  (no driver callbacks); stock has no unregister call. All 85 stock
  imports and all three exports plus metadata match; two extra existing
  safety imports remain. The provider's shared-client lifetime still
  needs runtime review. No charger is approved for real use.
- ST: GPL-2.0 ST54 driver source from NothingOSS/
  android_kernel_msm-6.1_nothing_sm7635 at
  d5f5f965fd0b478eaf4eb63fd984c5a4a92135a7, drivers/misc/
  (three exact Git blobs verified by build.sh). Much closer than the
  8550 source: stock eSE chip_en, Tready 10ms and Tspi_reset 3ms,
  ST54L support. Stock explicitly lacks ST54H pinctrl support and ACPI
  dummy IDs, so this target rejects ST54H rather than silently binding
  it and keeps only the stock OF/SPI aliases; noop_llseek matches stock.
  All 49 imports and selected metadata match. NFC already has the
  stock wake-source and GPIO API path; added three stock ZLOG calls
  using observed NFC client identity, read/write failure strings and
  event IDs. All 58 stock imports and selected metadata match with
  three extra optional clock enable/acquire imports. Retained the
  source's clock path rather than assume the NX809J DT clock wiring.
  Neither candidate is hardware-approved: reset timing, GPIO ownership,
  open-file/IRQ/workqueue lifetime, NFC clock wiring and secure-element
  behavior need real review/testing. These are comparison-only candidates.

## Holds
- PCI MSI: all 201 stock imports match; three export CRCs still differ,
  no stock DWARF graph or source revision proving changed types.
- Power key, dload and watchdog: stock has vendor reset/panic modes
  and a watchdog-trigger flag which prevents petting. Do not add crash
  triggers merely to match symbol counts; need verified vendor behavior,
  safe recovery and the reboot-provider ABI. The existing candidates
  are unchanged.
- Ramdisk reboot: stock KCFI prefix matches the existing unsigned char *
  and int source API, but its exported CRC differs. Additional source
  type trials (u8, uint8_t, and unsigned length with char/unsigned char/u8)
  all strict link but fail CRC match; not adopted. No NVMEM writes tested.
- Haptic: stock directly calls gpio_free despite devm_gpio_request_one
  ownership. Source candidate intentionally relies on devres and includes
  safe teardown imports; do not duplicate release to reproduce the stock
  import list.
- PM debug: current source lacks the real SM8850 subsystem map and newer
  packet and time diagnostic behavior. No fake table or diagnostic calls.

The two not linked (awp1921 and zte_tpd) are unchanged. Stock reference
is still the previous 335-module Pro+ inventory, not independently
verified as the Global 11.0.18 build.

## Reproduce
Use the existing strict ARM64 toolchain and common out (previous pass).
Obtain the pinned ST source files from the licensed repository above
and fetch the exact two July historical commits into the Coding-BR
mirror (no stock version tables). Set NX_PROVIDER_SYMVERS to the prior
compiled provider tables, including platform and July OEM tables.

```bash
export NX_OUT=/path/to/completed/common/out
export NX_PROVIDER_SYMVERS="...previous generated Module.symvers paths..."
bash nx809j/qcom/next17/build.sh \
  /path/to/qualcomm.git /path/to/coding-br.git /path/to/older-nubia.git \
  /path/to/nothing-checked-out/drivers/misc /path/to/platform-stage \
  /path/to/july-oem-stage /path/to/transport-stage \
  /path/to/hardware-stage /path/to/older-zlog-stage
```

Clean rerun: all ten new candidates linked, all symbol records and selected
metadata reproduced, all seven charging and QTI host test groups passed
(see charging-tests.txt and qti-tests.txt). No kernel configuration changed:
- Image SHA-256 ca0f52aeac53da6b7200aa5632982d99dc6972f97ada6bcdcc9a056db82e9ef4
- .config SHA-256 997ad2d9c57c530214025db04034f4e8670202e92fdd73dfcab6551df8f2b052
- Module.symvers SHA-256 3ed7005ce9624c0ac8e56a341e4529c3729158cd1b1f6492ad085e69c169cffe

WERROR/CFI/modpost and signing configuration remain intact. No prebuilt
binaries, stock CRC table injection, or common kernel source changes.
