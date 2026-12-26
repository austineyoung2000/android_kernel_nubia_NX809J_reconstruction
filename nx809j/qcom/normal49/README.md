# NX809J normal-boot batch: 49 of 49 linked

## Status

- 49 ARM64 6.12.23-4k modules passed strict modpost and produced .ko files.
- 48 exact import/export CRC-set matches to the pinned Pro+ reference. One
  partial: msm_gpi, five export CRC mismatches, all import CRCs match.
- All 49 selected; total 241/335 selected: 219 exact, 9 full-with-extras,
  13 partial. 94 remain unselected. The 112 unique normal-boot reference
  entries now all have a selected source-built artifact. 96 have cleared
  the static exact/full ABI and propagated dependency gates; 16 are held.
- 241 vendor candidates plus 2 common module providers have zero unresolved
  hard symbol CRC/owner or declared hard-module dependency edges.
  Four missing soft edges remain (three USB PHY prerequisites and msm_drm).
- All artifacts are unsigned. The 335-module reference is Coding-BR's Pro+
  vendor boot, NOT independently confirmed Global 11.0.18 GB. No load,
  flash or boot validation. The previous Image, config and symvers are
  unchanged (common-kernel.sha256). Never bypass signature protections.

## Source decisions

Source registry pinned to SM8850 commit 4012e6925ca71bc6de5897c94d2dd68eb31c5553.
48 registry targets and one previously implemented local IFAS callback
storage reconstruction (not original OEM source). Source-map.tsv hashes
all listed registry source inputs before the patch. The existing full
platform stage also contains its earlier documented fixes and options.
Use actual selected provider records validated against each provider ELF;
no synthetic CRCs. RPMh timeout uses the pinned Kconfig default of 5000ms,
not a measured Global setting. Include fixes select the actual published
Qualcomm headers and local trace headers rather than disabling warnings.

The I2C FIFO DMA helper now passes DMA handles through pointers: the stock
reference's geni_i2c_fifo_dma_rw passes the original argument registers
through to DMA prep, and imports both unprep helpers, while the donor
revision passed the addresses of local copies and optimized out cleanup.
No forced references. Canoe TLMM stock probe calls msm_gpio_mpm_wake_set(35,
true) after msm_pinctrl_probe and preserves the probe return; restore that
observed sequence. These two source-level changes restore their exact
import/export CRC records, not proven hardware equivalence. The five
msm_gpi CRC mismatches involve GSI common APIs; do not invent a structure
layout or patch CRCs. Hold msm_gpi and dependent paths for further analysis.

## Reproduction

From the prior workspace root with kernel/, out/, remaining-plan-v3/,
integration/audit-final/ and the prior selected candidate roots present,
activate the same ARM64 LLVM 19 toolchain and Python pyelftools, then run
kernel/nx809j/qcom/normal49/build.sh. It refuses to overwrite an existing
normal49 directory; verifies the unchanged common output and source map;
applies the context-checked patch; compiles all 49 in one external Kbuild.
built.sha256 records actual artifacts (full file hashes may depend on build
paths/time). No vendor/stock binaries included. The source map records
headers explicitly listed in the registry, not a full transitive header
inventory; reproduce against the same pinned prior source stage.

The new summary, integration inventory, normal reference order, closure
and queue are diagnostic output of integration/audit.py using the original
pinned manifests and selected build roots plus normal49/platform. These
are not executable load lists. The earlier integration directory remains
the immutable input checkpoint. Remaining work: 94 unselected modules,
13 partial ABI candidates, four soft edges, exact Global artifacts and
signature/partition/DT/boot validation.
