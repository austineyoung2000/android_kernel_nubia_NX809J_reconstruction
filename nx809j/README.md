# NX809J kernel reconstruction

[Platform batch, source checks and 335-module inventory](qcom/bulk/README.md)
[Follow-up: 131 of 133 candidates linked, 114 ABI matches](qcom/followup/README.md)

[Remaining 133-module bulk compile and stock comparison](qcom/remaining/README.md)


[ZTE display and GPU builds, WALT and firmware results](GRAPHICS.md)

[Current Qualcomm build and checks](QUALCOMM.md)

[July device modules, Synx verification and USB build](DEVICE-MODULES.md)

[Live device comparison and remoteproc results](LIVE-CHECK.md)

[First verified build and unresolved dependencies](RESULTS.md)
This branch adds opt-in build tools under `nx809j/`. The original common kernel, vendor files, device trees and boot configuration remain untouched. No installation, automatic module loading, root integration, overclock or packaging is included.

## What is being built

* The starting point is ZTE’s Android 16 arm64 Linux 6.12.23 common tree and its own 4K GKI defconfig. The bundled 4K prebuilt identifies itself as **6.12.18** and is excluded.
* `lists.py` reads the pinned release’s module and symbol metadata, including KUnit. It generates 101 protected module names and 8,873 KMI symbols from 26 lists. Compare those outputs to an exact firmware build before claiming a release match.
* The build requests the kernel’s stable DWARF symbol version calculation, CFI with integer normalization, module signatures, version checking, protected modules and symbol trimming. The full path also requires Rust, Rust Binder, Rust ashmem and extended modversions. No stock keys are available. Local build keys do not establish OEM trust.
* Infrared is isolated as a separate external module. The four multimedia candidates have their own compile checks. The multimedia build uses ZTE’s hardware fence implementation and selected Qualcomm inputs. The comparison checks names and version records. It cannot verify power management, locking, timing, recovery, hardware behavior or bootability.

## Reproduce from the repository root

Use a clean out-of-tree directory for each change of toolchain, configuration or symbol-version mode. Use an arm64-capable LLVM toolchain and install GNU make, Git, Python 3 with pyelftools, Flex, Bison, m4, bc, cpio, xz, Perl, pahole, OpenSSL development files, libelf and libdw development files, zlib, zstd, Clang with compiler-rt, LLD and LLVM utilities. Full builds need a compatible Rust compiler, rust-src, bindgen and libclang. Run `make -C kernel_platform/common ARCH=arm64 LLVM=1 O="$NX_OUT" rustavailable` after setting NX_OUT if Rust is missing.

```bash
export NX_OUT="$HOME/nx809j-6.12.23-build"
export JOBS=8
bash nx809j/build.sh check
bash nx809j/build.sh full
bash nx809j/qcom/build.sh
```

For the additional remoteproc object, run `NX_RPROC=1 bash nx809j/qcom/build.sh` after the kernel build. When checking against references, include rproc_qcom_common.ko in NX_REFERENCES. Both comparison tools include this object automatically when the output directory contains rproc/.

The default check runs the host harness under ASan and UBSan and compiles the ARM64 IR object. Full builds request Image, in-tree modules and the IR module through normal modpost. The optional Qualcomm script creates a fresh directory under NX_OUT and prints its location. It downloads only fixed revisions to an isolated Git cache unless NX_MODULES_REPO and NX_PLATFORM_REPO point to existing clones with the required history. It also links ipclite.ko when the full kernel symbol table exists. Without NX_PROVIDERS=1 the other three candidates stop at relocatable objects. See QUALCOMM.md for the linked build. Do not load objects or use a build as a phone update.

## Read-only evidence

With a single authorized NX809J connected by ADB, run `bash nx809j/collect.sh`. If the shell cannot read vendor files and root already exists, use `bash nx809j/collect.sh --root`. This reads module names, dependencies, hashes, config, IR binding and selected build properties. It writes only on the host. Review the output before sharing. Avoid committing evidence archives.

```bash
python3 nx809j/compare.py /path/to/evidence.tar.gz --config "$NX_OUT/.config" > device-comparison.tsv
```

The comparison distinguishes loaded names, observed files and file hashes. Files compressed on disk and unreadable directories are not counted as hash matches. Different hashes may reflect signing or packaging. A custom running kernel is useful for comparison but cannot establish the original stock configuration.

## Reference checks

Use local stock files from the [pinned Coding-BR acquisition](https://github.com/Coding-BR/zte-kernel-nx809j-drivers/tree/d2e37ef321b63c71bba26a5b7d0a71fd0ffa3445/reference_modules/full_vendor_boot). The tools check hashes before comparing. This is a 335-module vendor_boot reference, separate from the live vendor_dlkm partition. The reference vermagic begins with 6.12.23-maybe-dirty-4k. The metadata file vendor.tsv comes from FULL_VENDOR_BOOT_MANIFEST.json at that revision. The reference is labeled NX809J Pro+ and its applicability to each Pro firmware requires verification.

```bash
export NX_REFERENCES=/path/to/full_vendor_boot
export IR_REFERENCE="$NX_REFERENCES/zte_ir.ko"
python3 nx809j/ir/check.py "$IR_REFERENCE" "$NX_OUT/ir/zte_ir.o"
# Set OBJECTS to the directory printed by the Qualcomm step.
python3 nx809j/check-vendor.py "$NX_REFERENCES" "$OBJECTS"
python3 nx809j/imports.py "$NX_REFERENCES" "$NX_OUT/Module.symvers" "$OBJECTS"
```

The first two checks compare the candidate objects to the stock interfaces. The third checks the opposite direction, whether the built kernel and reconstructed providers supply the CRCs required by stock consumers. Unresolved dependencies or CRC differences fail that check. Do not edit version records or relax checks to force a match.

## Provenance and review boundaries

[IR source and host harness](https://github.com/Coding-BR/zte-kernel-nx809j-drivers/tree/d2e37ef321b63c71bba26a5b7d0a71fd0ffa3445/kernel_development/drivers/zte_ir) are adapted from Coding-BR under GPL-2.0-only. The reference metadata names Xu Min at ZTE as the original driver author. This reconstruction uses one minor consistently, holds the device-list lock until the buffer mutex is released during removal, and tests final close and post-detach access. Its board match is zte,zte_ir with a 5 MHz SPI maximum. The infrared code is experimental.

[Qualcomm modules mirror](https://github.com/LineageOS/android_kernel_qcom_sm8850-modules/tree/f2ecb6a09ea56bd8ec9a0bfd2e97f45e200ab322) supplies the MMRM driver and the upstream Synx history. The earlier Synx/IPCLite revision ffb4a77170e0e688f1c898513badd0e573789233 matched the observed export surface. Two upstream changes, 4ae88ddf096a9c2a96cf03a2a067dec2dacd057e and 684f813c7771f4a3e4c31b4ad345ec91be9a41ea, address fence lifetime issues. This is not a complete review of subsequent fixes. [Qualcomm platform headers](https://github.com/LineageOS/android_kernel_qcom_sm8850/tree/557159b6a0d06f1c6f07ec4c1f22bc9309a113e4) are scoped to the candidate build. The mirror’s top-level Makefile says 6.11.0. Its kernel, defconfig and device trees are excluded. The headers remain candidates despite the interface matches. The source licenses and notices remain in the fetched files.
