#!/usr/bin/env bash
# Compile-only by default. No packing, installation, or flashing.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
src=$(cd "$here/../kernel_platform/common" && pwd)
out=$(realpath -m "${NX_OUT:-$here/../out-nx809j}")
case "$out" in "$src"|"$src"/*|"$here"|"$here"/*|/) echo 'Use a separate output directory' >&2; exit 2;; esac
case "${1:-check}" in check|full) ;; *) echo 'Use check or full' >&2; exit 2;; esac
mkdir -p "$out/ir/tests"
export ARCH=arm64 LLVM=1
export KBUILD_GENDWARFKSYMS_STABLE=1
kmake() { make -C "$src" O="$out" -j"${JOBS:-8}" "$@"; }
python3 "$here/lists.py" "$src" "$out"
kmake gki_defconfig
"$src/scripts/config" --file "$out/.config" \
    -e CFI_ICALL_NORMALIZE_INTEGERS \
    --set-str MODULE_SIG_PROTECT_LIST protected_module_names_list \
    -e TRIM_UNUSED_KSYMS --set-str UNUSED_KSYMS_WHITELIST abi_symbollist.raw
kmake olddefconfig
require() {
    grep -Fxq "$1" "$out/.config" || { echo "Configuration mismatch: $1" >&2; exit 1; }
}
for opt in ARM64_4K_PAGES MODULES MODVERSIONS MODULE_SIG MODULE_SIG_ALL MODULE_SIG_PROTECT CFI_CLANG CFI_ICALL_NORMALIZE_INTEGERS TRIM_UNUSED_KSYMS SPI; do
    require "CONFIG_$opt=y"
done
require '# CONFIG_CFI_PERMISSIVE is not set'
require 'CONFIG_MODULE_SIG_PROTECT_LIST="protected_module_names_list"'
require 'CONFIG_UNUSED_KSYMS_WHITELIST="abi_symbollist.raw"'
cp "$here/ir/"{Makefile,zte_ir.c} "$out/ir/"
cp "$here/ir/tests/"{host_stubs.h,host_test.c} "$out/ir/tests/"
clang -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all \
    "$out/ir/tests/host_test.c" -o "$out/host-test"
"$out/host-test"
kmake modules_prepare
kmake M="$out/ir" zte_ir.o
if [[ -n ${IR_REFERENCE:-} ]]; then
    python3 "$here/ir/check.py" "$IR_REFERENCE" "$out/ir/zte_ir.o"
fi
if [[ ${1:-check} == full ]]; then
    for opt in RUST ASHMEM_RUST EXTENDED_MODVERSIONS; do require "CONFIG_$opt=y"; done
    require 'CONFIG_ANDROID_BINDER_IPC_RUST=m'
    kmake Image modules
    test -s "$out/Module.symvers"
    kmake M="$out/ir" modules
else
    echo 'Compile check only. Rust and final module linkage are checked by full.'
fi
