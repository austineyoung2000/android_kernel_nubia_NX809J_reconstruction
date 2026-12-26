#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Compile candidates only; no install, signing bypass, flashing or force loading.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
platform=$(realpath "${1:?Pass a clean pinned Qualcomm platform checkout}")
stock=$(realpath "${2:?Pass stock boot reference directory}")
out=$(realpath "${NX_OUT:?Set NX_OUT to the completed ARM64 common build}")
test -s "$out/Module.symvers"
test -s "$out/arch/arm64/boot/Image"
for opt in ARM64_4K_PAGES MODULES MODVERSIONS MODULE_SIG MODULE_SIG_ALL MODULE_SIG_PROTECT CFI_CLANG CFI_ICALL_NORMALIZE_INTEGERS TRIM_UNUSED_KSYMS EXTENDED_MODVERSIONS RUST; do
    grep -Fxq "CONFIG_$opt=y" "$out/.config" || { echo "Missing CONFIG_$opt" >&2; exit 1; }
done
grep -Fxq '# CONFIG_CFI_PERMISSIVE is not set' "$out/.config"
dest=$(mktemp -d "$out/remaining.XXXXXXXX")
rmdir "$dest"
python3 "$here/plan.py" "$platform" "$stock" "$out" "$dest"
echo "Remaining batch: $dest"
export ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1
failed=0
read -ra providers <<< "${NX_PROVIDER_SYMVERS:-}"
extra=("${providers[@]}")
for group in platform secure; do
    if make -k -C "$root/kernel_platform/common" O="$out" M="$dest/$group" -j"${JOBS:-8}" \
        KBUILD_EXTRA_SYMBOLS="${extra[*]}" modules >"$dest/$group.log" 2>&1; then
        echo "$group: linked"
    else
        echo "$group: build/linkage failed, see $dest/$group.log" >&2
        failed=1
        if python3 "$here/link_subset.py" "$dest/$group" "$out/Module.symvers" "${extra[@]}" &&
           make -k -C "$root/kernel_platform/common" O="$out" M="$dest/$group" -j"${JOBS:-8}" \
             KBUILD_EXTRA_SYMBOLS="${extra[*]}" modules >"$dest/$group-subset.log" 2>&1; then
            echo "$group: selected subset linked under strict modpost"
        else
            echo "$group: subset linkage failed" >&2
        fi
    fi
    if [[ -s "$dest/$group/Module.symvers" ]]; then
        extra+=("$dest/$group/Module.symvers")
    fi
done
python3 "$here/check_objects.py" "$dest" "$stock" "$out" --symvers "${providers[@]}"
exit "$failed"
