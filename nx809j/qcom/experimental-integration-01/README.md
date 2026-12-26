# NX809J separate experimental integration 01 (compile-only)

Base: reconstruction checkpoint bd08b97c8af09a18f010647aa8261d19aeb5de8e.
Keep reconstruction untouched. This is NOT a Global-certified or flashable kernel.

## Measured result

Separate core output: experimental-global-01/core. Incremental rebuild of a physically
copied prepared common output, not a clean-from-empty core build. ARM64 LLVM 19
Image/modules target succeeded. Baseline .config and Module.symvers byte-identical;
baseline Image unchanged; separately linked Image differs (not a stock boot image).
All 22 outstanding modules rebuilt from source in 19 new stages with genuine
selected-owner symbol tables. 21 retained exact prior ABI records and compared
metadata; soc_fan recovered two missing reference import CRCs (9 -> 7), with no
new mismatched CRCs or lost correct CRCs. All 22 preserve metadata. This does not
certify code equivalence. The other 313 already-built module artifacts are copied
by verified hash, not newly compiled. Separate two common providers from new core.

All 335 selected, 313 exact, 10 full-with-extras, 12 partial; 304 static-clean,
103/112 normal-boot closure and 299/331 recovery closure. No hard symbol/dependency
issues or cycles. One prior unresolved soft prerequisite: phy_msm_snps_hs.
All 335 selected lack module signature trailers. No DTB/DTBO, boot/vendor_boot,
AVB, hardware, or actual load tests. Do not flash or insmod this bundle.

## Source changes and decisions

Fan: reference Pro+ .ko disassembly nb_fan_probe calls regulator_is_enabled;
nb_fan_parse_dt calls of_get_property then falls back to child name. The pinned
older Nubia source (8de9d7cd9c27d419b33569e2d0480a40911afb68) corroborates these
operations. Read regulator state for diagnostics but do not adopt another
consumer's enable reference. Safely validate property length/NUL (new memchr
record); retain devres cleanup, sleepable GPIO access, PWM values and bounded
sysfs parsing. No inferred electrical register settings or hardware testing.
Other 21: retain the source decisions documented in abi22/bulk-abi-review.tsv;
rebuild and compare every selected import/export and module metadata. No CRC
fabrication, forced types, or deleted cleanup. Exact Global firmware module trees
are still unavailable. Official REDMAGIC download page currently lists 11.0.19/
11.0.19MR2, not evidence for our pinned 11.0.18 GB baseline. Do not substitute
a different firmware version or the Pro+ reference as verified Global.

## Reproduce in prepared workspace

Use the existing reconstruction workspace containing out, stock, abi22/audit,
original module source stages, and the working LLVM 19/Rust toolchain (including
Python pyelftools). The separate branch alone does not contain all generated
source stages; reproduce the prior checkpoint first if they are missing.

    cd /path/to/prepared/reconstruction-workspace
    source ./env
    JOBS=24 bash kernel/nx809j/qcom/experimental-integration-01/build-isolated.sh incremental

The command refuses to overwrite its output and performs no device operations.
Optional clean mode starts core compilation from copied .config and symbol lists
only, then enforces identical core config/export records; not yet tested.
Full vendor recompile from scratch is still pending; this pass compiles all
22 requested modules and reuses the other 313 checked artifacts.
The Image hash can vary on relinking due to build metadata.
Output: experimental-global-01/candidate-set with raw Image, .config,
Module.symvers, 335 unsigned vendor candidates and two common providers.
See comparison.tsv, rebuild-results.tsv and audit/summary.json.

Before packaging a boot image, use the real Global 11.0.18 GB vendor_dlkm,
system_dlkm and vendor_boot module trees with firmware metadata and verify
with ../global-reference/compare-global.py; obtain original DTBs/DTBO and
partition layout; retain stock fallback and validate signatures independently.
No signing keys are included in deliverables.
