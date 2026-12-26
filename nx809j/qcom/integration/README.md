# Full integration planning and module-order audit (not flashable)

## Provenance and constraints

The baseline is the 335-module Coding-BR Pro+ vendor-boot reference,
pinned to d2e37ef321b63c71bba26a5b7d0a71fd0ffa3445. It is NOT independently
verified Global 11.0.18 GB. Five original reference manifests were
retrieved by their exact Git blob hashes, then independently verified.
audit.py accepts only these pinned manifests and verifies the stock
module hashes against nx809j/vendor.tsv. No stock blobs are committed.

| File | Git blob |
|---|---|
| modules.load | 6d4da64e220693463a034e1d6984052303e7ce80 |
| modules.dep | edf1bde47c38d8762e1ed7c444dde92095333267 |
| modules.load.recovery | 8a5ba1285472190478558a0f11b54bcf8f2c80b7 |
| modules.softdep | 188bc8dacea2ec0ba9971a4402428c4f063dfc36 |
| modules.blocklist | 311310ab73926a1a20f2c0b685186d830b633db9 |

Fetch from the reference_modules/full_vendor_boot directory at the
pinned revision of https://github.com/Coding-BR/zte-kernel-nx809j-drivers .
Keep exact bytes. No load lists are changed on a phone or in the kernel.
The resulting tables are diagnostics, NOT executable modules.load files.
The common kernel itself already built successfully and remains unchanged;
a complete replacement vendor module set has NOT been produced.

## Actual integration findings

- All 133 targeted prior candidates selected: 119 exact selected ABI,
  six full coverage with extras, eight partial. In the entire 335-module
  reference, 192 source-built candidates selected (171 exact, nine full
  stock record coverage with extras, 12 partial); 143 lack a selected
  artifact in available scanned build roots. This is artifact availability,
  not a claim that 143 source files are unavailable.
- Explicitly select the reproducible later stock-ABI ZLOG provider pair
  (out/zlog.DIP6SLQ5) rather than silently choosing duplicate builds.
- The stock vendor manifest omits rfkill and libarc4, needed by cfg80211
  and mac80211. Verified both actual common-kernel .ko artifacts against
  their own common Module.symvers and modules.order. Never treat modular
  common exports as built-in providers. Their partition/order on exact
  Global remains unknown.
- Q6V5's older provider table required three obsolete ZLOG symbol CRCs.
  Rebuilt using the same source and byte-identical original ZLOG header,
  with the genuine corrected ZLOG provider table. 44/47 -> 47/47 import
  CRCs, 13/13 exports, selected metadata exact. Fresh rebuild reproduced
  executable section hashes and ABI. No source behavior change.
- Current 192 selected vendor candidates plus two common providers have
  zero unresolved import CRC/provider-owner or declared hard-module
  dependency edges against the local vmlinux export table. 167 of the
  vendor candidates remain after excluding partial ABI and propagating
  hard-dependency holds. Nine missing stock soft-dependency targets/
  relations reduce that to 116 after also propagating soft holds.
  These are static linkage gates only, not safe-to-load status.
- The complete 335-module stock reference plus two common providers
  also resolves statically against this kernel. A hypothetical mix of
  exact selected candidates and reference binaries resolves at symbol
  level, but is NOT approved, built, signed, or packaged. Do not mix
  arbitrary stock modules into the reconstructed kernel.
- All 192 selected vendor artifacts lack the appended Linux module
  signature trailer; CONFIG_MODULE_SIG_PROTECT=y. Do not bypass signature
  or protected module rules. OEM signing/trust, actual vermagic policy,
  partition placement, DT bindings, firmware and runtime validation
  remain release gates.

## Stock ordering audit

Normal: 113 explicit entries, 112 unique, one duplicate; 112 reference
closure nodes. Recovery: 338 explicit entries, 329 unique, nine duplicates;
331 reference closure nodes including soft dependencies and common
providers as needed. No missing closure modules or cycles in either
reference plan. No explicitly listed blocklisted modules. 715 normal
and 891 recovery inversions relative to flattened prerequisites are
NOT counted as boot failures: explicit root lists need not be a
sequential insmod order, because modprobe resolves dependencies.
The topological tables are offline diagnostic projections, not revised
device load lists. No removal of duplicate entries from the stock files.
Normal closure currently has 63 selected candidates, 54 hard-clear,
40 hard+soft-clear; 49 require additional selected source-built artifacts.

integration-inventory.tsv pins actual selected module SHA-256 and stage
path; source-build-queue.tsv prioritizes missing normal boot closure
in dependency order, then recovery, then unlisted modules. It names the
earlier known recipe stage, not an assertion that each recipe compiles.
candidate-static-order.tsv is a diagnostic topological ordering of
the chosen candidates and common providers, including held candidates.
candidate-closure.tsv shows hard-edge holds; it does not clear softdep,
signature or runtime gates. candidate-softdep-issues.tsv lists absent
stock soft edges for prioritization.

## Reproduce

Run build-q6.sh on the previous SHA-pinned Q6 stage, bridge stage and
verified stock-ABI ZLOG stage. NX_Q6_PROVIDER_SYMVERS must contain genuine
source-built provider tables excluding older Q6/ZLOG outputs. No
manual CRC replacement. The build script stages in a new directory.

Run audit.py with the original flat stock tree, pinned manifests and
strict output. Example from the previous workspace root (substitute
actual stage paths; keep prior candidate hash pins):

    python3 kernel/nx809j/qcom/integration/audit.py \
      --base "$PWD" --stock stock --manifest integration/reference-manifests \
      --kernel-output out --report integration/new-report \
      --pin out/zlog.DIP6SLQ5/zlog_common.ko \
      --pin out/zlog.DIP6SLQ5/zlog_exception.ko \
      --pin integration/q6/qcom_q6v5.ko \
      --common-provider out/net/rfkill/rfkill.ko \
      --common-provider out/lib/crypto/libarc4.ko \
      out remaining-plan-v3 restored-* followup-* next17 oem-reference \
      abi-proc/pump abi-eight/pwrkey abi-three/ramdisk final-nine/pm \
      final-nine/dload integration/q6

The generated full report includes candidates, duplicates/ambiguities,
full prerequisite and inversion tables, and CRC issues. Never treat
exit 0 as boot certification. The original Image, .config and common
Module.symvers remain byte-identical. No binaries or boot images are
committed and no physical device was connected.
