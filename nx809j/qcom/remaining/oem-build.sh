#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Experimental third-party source candidates only, no installation or stock symvers.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:?Provide the full ARM64 common build}")
repo=$(realpath "${1:?Provide Coding-BR Git mirror containing the pinned revision}")
panel=$(realpath "${2:?Provide source build of panel_event_notifier}")
stock=$(realpath "${3:?Provide stock reference modules}")
read -ra extra <<< "${NX_PROVIDER_SYMVERS:?Provide actual built provider symbol tables, including the platform and secure subsets}"
extra+=("$panel/Module.symvers")
test -s "$out/Module.symvers"
dest=$(mktemp -d "$out/oem.XXXXXXXX"); rmdir "$dest"
python3 "$here/oem.py" stage "$dest" --repo "$repo" --panel "$panel" --stock "$stock"
export ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1
build=(make -k -C "$root/kernel_platform/common" O="$out" M="$dest" KBUILD_EXTRA_SYMBOLS="${extra[*]}" -j"${JOBS:-8}" modules)
failed=0
if ! "${build[@]}" >"$dest/full.log" 2>&1; then
    failed=1
    python3 "$here/oem.py" select "$dest" --symvers "$out/Module.symvers" "${extra[@]}"
    if ! "${build[@]}" >"$dest/subset.log" 2>&1; then
        echo "OEM subset linkage failed: $dest/subset.log" >&2
    fi
fi
python3 "$here/oem.py" report "$dest" --stock "$stock"
echo "Experimental OEM output: $dest"
exit "$failed"
