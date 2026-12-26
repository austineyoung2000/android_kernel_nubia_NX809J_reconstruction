#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
objects=$(realpath "${1:?Pass the platform objects directory}")
repo=${NX_SYSMON_REPO:-$out/qcom-cache/sysmon.git}
rev=4012e6925ca71bc6de5897c94d2dd68eb31c5553
dest=$(mktemp -d "${NX_THERMAL_TMP:-$out}/thermal.XXXXXXXX")
echo "Isolated thermal comparison: $dest"
git -C "$repo" archive "$rev" \
    drivers/thermal/qcom/{bcl_pmic5.c,bcl_soc.c,thermal_zone_internal.h,tsens.h,tsens.c,tsens-8960.c,tsens-v0_1.c,tsens-v1.c,tsens-v2.c} \
    include/linux/ipc_logging.h | tar -x -C "$dest"
cp "$here/Kbuild" "$dest/Kbuild"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    M="$dest" -j"${JOBS:-4}" KBUILD_EXTRA_SYMBOLS="$objects/providers/Module.symvers" modules
