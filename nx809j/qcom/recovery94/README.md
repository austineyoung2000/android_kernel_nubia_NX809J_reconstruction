# NX809J recovery bulk batch — 94 of 94 compiled

All 94 outstanding reference candidates linked with strict ARM64 LLVM 19
modpost, without editing the common Image, config or Module.symvers.
New batch: 89 exact import/export CRC-record matches, one full coverage
with extra records, four partial. All 335 pinned reference modules now
have a selected source-built candidate (308 exact, 10 full-with-extras,
17 partial). The 335 candidates plus two common providers have zero
unresolved hard symbol/version/owner or declared hard-dependency edges.
293 stock candidates clear static ABI and propagated dependency holds.
Normal boot: 112/112 candidates, 96 static-clear. Recovery: 330/331
closure nodes have selected artifacts, 288 static-clear. All unsigned.
No runtime or flash testing. No signing or protected-module bypass.

## Provenance

The comparison remains the 335-module Coding-BR Pro+ reference, NOT
independently confirmed Global 11.0.18 GB. See the preceding integration
checkpoint for pinned blob and manifest hashes. 84 registry targets
come from SM8850 commit 4012e6925ca71bc6de5897c94d2dd68eb31c5553; their
registry input hashes are in source-map.tsv. The staged source include
changes use pinned Qualcomm declarations for SCM, ADC, and remoteproc.
Local trace include directories do not disable warnings. Build the nine
external candidates using the earlier approved pin/recipe paths: mmrm,
synx/ipclite, hardware fence, sync fence, extension display, HFI, HDCP,
and the locally reconstructed fan. The final msm_drm candidate uses the
existing Canoe/ZTE display source and prior Kbuild recipe, and matches
all 766 stock import and 35 export CRC records. It still inherits
dependency holds. All stage inputs are kept separate from the common
kernel. The fan profile is derived from the pinned reference, but its
behavior is not stock-certified and it is held for hardware validation.

## Unresolved ABI findings

The four new partial matches are:
- i3c_master_msm_geni: five GSI common import CRCs inherited from msm_gpi.
- msm_show_resume_irq: missing 21 stock imports (OEM diagnostic paths).
- sysmon_subsystem_stats: missing proc_create and remove_proc_entry;
  donor source exposes debugfs, not proven OEM procfs behavior.
- soc_fan: reconstructed implementation differs in nine missing and
  16 extra imports; do not flash on the strength of its ABI alone.

smp2p_sleepstate has full stock CRC coverage with one extra __pm_relax.
Do not remove power-management behavior merely to match its symbol list.

Tested msm_gpi alternate pinned source 557159b6a0d06f1c6f07ec4c1f22bc9309a113e4
from the prior platform cache (drivers/dma/qcom/msm_gpi.c, msm_gpi_mmio.h,
include/linux/msm_gpi.h). It built and matched 84/84 stock imports but
added two imports, and still matched just 8/13 stock exports. Reject it;
keep the closer normal49 candidate. No hand-written CRCs.

One stock softdep still names phy-msm-snps-hs; no binary exists in the
pinned 335-module reference and CONFIG_MSM_HSUSB_PHY is absent from the
pinned Canoe perf config. A separate diagnostic optional candidate was
successfully built from the pinned registry source using the opt-in
module flag. Do not add it to the selected load set without verifying
exact Global presence, configuration and partition placement. Its
Kbuild and actual artifact hash are included, excluded from the 94/335
counts and the audit. To reproduce, stage the prior platform include
tree, nx-canoe-options.h and drivers/usb/phy/phy-msm-snps-hs.c, install
optional-phy.Kbuild as Kbuild and build using recovery94/providers.symvers
and recovery94/platform/Module.symvers.

## Reproduce

From the prior audited workspace with the original kernel repo at kernel/,
out/, remaining-plan-v3/, normal49/ and selected provider roots, cached
source pins, LLVM 19 and pyelftools, run build.sh from the workspace
root. It refuses to overwrite an existing recovery94 directory, verifies
the common outputs and the registry source map, then builds all five
stages. Kbuild files and existing source pin recipes are retained.
The source-input inventory hash covers external staged C/H files by
workspace-relative path and file hash; the full-file output hashes are
observation records, not a promise of path-independent bitwise identity.
The source map covers registry-listed files, not all transitive headers.

Audit reports are offline diagnostic projections, not boot load lists.
No stock binary or built module is committed. ABI-holds.tsv identifies
all 17 partial candidates for the next stage. Exact Global vendor_boot,
vendor_dlkm/system_dlkm and load manifests, signing/trust validation,
partition/DT verification, rollback strategy and physical boot testing
are necessary before producing a flashable replacement.
