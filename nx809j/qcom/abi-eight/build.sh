#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Compile only. Do not deploy experimental candidates.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:?Strict completed ARM64 output}")
platform=$(realpath "${1:?Previous remaining-plan-v3 platform source stage}")
extra=${NX_PWRKEY_PROVIDER_SYMVERS:?Actual source-built provider symvers list, including legacy kmparam}
grep -Fxq CONFIG_WERROR=y "$out/.config"
grep -Fxq '# CONFIG_CFI_PERMISSIVE is not set' "$out/.config"
export ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1
dest=$(mktemp -d "$out/abi-eight.XXXXXXXX")
echo "Comparison output: $dest"
mkdir -p "$dest/pump" "$dest/pwrkey/drivers/input/misc"
cp "$here/../last-eight/pump/"{awp1921.c,Makefile} "$dest/pump/"
cp "$platform/drivers/input/misc/pm8941-pwrkey.c" "$dest/pwrkey/drivers/input/misc/"
echo "eece2cea2125d84ccbe02453243abfceaf8ab783d8c55998dd8f87c69ec18520  $dest/pwrkey/drivers/input/misc/pm8941-pwrkey.c" | sha256sum -c -
cp "$platform/nx-canoe-options.h" "$dest/pwrkey/"
# Copy only source headers, not binary objects or symbol tables.
(cd "$platform"; find include -type f -name '*.h' -exec cp --parents -t "$dest/pwrkey/" '{}' +)
cp "$here/pwrkey.Kbuild" "$dest/pwrkey/Kbuild"
git -C "$dest/pwrkey" apply --no-index "$here/pwrkey.patch"
git -C "$dest/pump" apply --no-index "$here/pump.patch"
make -C "$root/kernel_platform/common" O="$out" M="$dest/pwrkey" KBUILD_EXTRA_SYMBOLS="$extra" -j"${JOBS:-6}" modules >"$dest/pwrkey/build.log" 2>&1
make -C "$root/kernel_platform/common" O="$out" M="$dest/pump" -j"${JOBS:-6}" modules >"$dest/pump/build.log" 2>&1
echo "Comparison completed: $dest"
