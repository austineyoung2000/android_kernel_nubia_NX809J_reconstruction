#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Experimental module comparison only; never flash or load.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:?Strict ARM64 output}")
grep -Fxq CONFIG_WERROR=y "$out/.config"
grep -Fxq '# CONFIG_CFI_PERMISSIVE is not set' "$out/.config"
export ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1
dest=$(mktemp -d "$out/abi-proc.XXXXXXXX")
echo "Comparison output: $dest"
cp "$here/../last-eight/pump/"{awp1921.c,Makefile} "$dest/"
git -C "$dest" apply --no-index "$here/../abi-eight/pump.patch"
git -C "$dest" apply --no-index "$here/pump-proc.patch"
make -C "$root/kernel_platform/common" O="$out" M="$dest" -j"${JOBS:-6}" modules >"$dest/build.log" 2>&1
echo "Comparison completed: $dest"
