# NX809J bulk ABI checkpoint (22 non-exact modules)

Reference: the 335 locally extracted Pro+ stock modules, **not independently
verified to be REDMAGICOS11.0.18MR1_GB**. Previous checkpoint: abi27.
This is a static reconstruction audit; no installation, signing or boot tests.

## Result
All 22 non-exact modules individually re-reviewed in bulk-abi-review.tsv.
One strict ABI improvement: pinctrl_msm (partial -> full-with-extras).
All 334 other selected module hashes unchanged. 313 exact, 10 full-with-extras,
12 partial. All 335 have compiled candidates. The 313 exact grade refers to
versioned symbol records and compared metadata, not identical machine code.
304 stock candidates static-clean (previously 297); normal closure 103/112
(previously 98); recovery closure 299/331 (previously 292). Zero candidate hard
dependency/CRC issues, no cycles. Existing dwc3_msm soft pre-dependency
phy_msm_snps_hs absent from stock remains unresolved. Reference ordering audit
retained; no change to stock boot manifests or core configuration.

Pinctrl: prior-model Nubia 8550 source at pinned commit
8de9d7cd9c27d419b33569e2d0480a40911afb68 plus reference binary show eight
diagnostic names and masks. Reintroduce read-only direction/level/drive/mux/
pull/interrupt enable/owner/detection fields. Valid GPIO mask and explicit
excluded GPIOs retained; unsupported fields return errors. Debugfs setters
are NULL deliberately; no raw register writes. Use proper seq_open/seq_release
for live dump; keep single_open/single_release on sleep dump. All seven missing
stock imports recovered with genuine file operations; no mismatched exports or
imports. Existing synchronization and new seq_open retained as extra records.
Hardware access, debugfs, suspend/resume and removal need device validation.

Fan: recovered older OEM source and tried the minimum PWM API rename for
6.12. Compilation failed (fan-oem-build-errors.txt). Legacy APIs, bool scanf
overwrite, unsafe removal, and old LED path make it unsuitable as-is. Do not
infer NX809J GPIO, PWM/voltage settings, or regulator ownership from old model.
PCI: older OEM source confirms signatures but not nested device/irq_domain CRC
type graph. Both older OEM USB repeater files lack three stock tuning exports.
Keep selected candidates and do not synthesize types or tuning values.

All nine previously full-coverage-extra modules retained with lifecycle,
tracepoint, workqueue, regulator, or power-off cleanup. Remaining 12 partials
are documented individually; no dummy imports, CRC overrides, or weakening
of watchdog/scheduler protections. The prior register-write trial remains
separate, default selected regmap debugfs read-only pending board evidence.

## Reproduce
Run build.sh from the original prepared workspace after sourcing env (the
prior audit and stages must already exist). It verifies the unchanged common
configuration, Module.symvers and Image, then the output module hash and
audits the complete selection. The failed fan portability trial was isolated:
copy fan-oem/source-original.c to fan-oem/soc_fan.c, replace pwm_apply_state
with pwm_apply_might_sleep, copy recovery94/fan/Kbuild, and invoke the same
ARM64 make command with recovery94/providers.symvers and M=abi22/fan-oem.
This is evidence only, not a selected candidate.

Do not flash these unsigned modules or treat this audit as Global certification.
