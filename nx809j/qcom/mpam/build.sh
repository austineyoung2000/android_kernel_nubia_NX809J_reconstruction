#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
perf=$(realpath "${1:?Pass the performance build directory}")
test -s "$perf/Module.symvers"
repo=${NX_SYSMON_REPO:-$out/qcom-cache/sysmon.git}
rev=4012e6925ca71bc6de5897c94d2dd68eb31c5553
for option in FORTIFY_SOURCE UBSAN_BOUNDS STACKPROTECTOR_STRONG; do
    grep -qx "CONFIG_${option}=y" "$out/.config" || { echo "Missing CONFIG_$option" >&2; exit 1; }
done
dest=$(mktemp -d "${NX_MPAM_TMP:-$out}/mpam.XXXXXXXX")
echo "Isolated mpam comparison: $dest"
git -C "$repo" archive "$rev" \
    drivers/soc/qcom/{mpam,qcom_cache_allocation.c,trace-cache_allocation.h} \
    include/soc/qcom/{mpam,mpam_msc,mpam_slc}.h include/linux/qcom_scmi_vendor.h | tar -x -C "$dest"
cp "$here/Kbuild" "$dest/Kbuild"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    PERF_STAGE="$perf" KBUILD_EXTRA_SYMBOLS="$perf/Module.symvers" \
    M="$dest" -j"${JOBS:-4}" modules
