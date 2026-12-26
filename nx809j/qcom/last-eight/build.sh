#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Experimental compilation only. Never insert or flash these modules.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:?Completed strict ARM64 kernel output}")
tp=$(realpath "${1:?TPD source stage produced by the final-nine build.sh}")
zlog=$(realpath "${2:?Stock-compatible ZLOG source stage}")
extra=${NX_TPD_PROVIDER_SYMVERS:?Same actual source-built provider tables used in final-nine TPD compilation}
grep -Fxq CONFIG_WERROR=y "$out/.config"
grep -Fxq '# CONFIG_CFI_PERMISSIVE is not set' "$out/.config"
export ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1
dest=$(mktemp -d "$out/last-eight.XXXXXXXX")
echo "Comparison output: $dest"
mkdir "$dest/pump" "$dest/tpd"
cp "$here/pump/"{awp1921.c,Makefile} "$dest/pump/"
# Only named source files from the earlier staged TPD source tree (no binaries).
while IFS= read -r path; do
    mkdir -p "$dest/tpd/$(dirname "$path")"
    cp "$tp/$path" "$dest/tpd/$path"
done <"$here/../final-nine/tpd-source-paths.txt"
git -C "$dest/tpd" apply --no-index "$here/tpd.patch"
make -C "$root/kernel_platform/common" O="$out" M="$dest/pump" -j"${JOBS:-6}" modules >"$dest/pump/build.log" 2>&1
make -C "$root/kernel_platform/common" O="$out" M="$dest/tpd" -j"${JOBS:-6}" KBUILD_EXTRA_SYMBOLS="$extra" ZLOG_INCLUDE="$zlog" modules >"$dest/tpd/build.log" 2>&1
echo "Comparison completed: $dest"
