#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
objects=$(realpath "${1:?Pass the platform objects directory}")
perf=$(realpath "${2:?Pass the performance stage}")
repo=${NX_SYSMON_REPO:-$out/qcom-cache/sysmon.git}
rev=4012e6925ca71bc6de5897c94d2dd68eb31c5553
for option in FORTIFY_SOURCE UBSAN_BOUNDS STACKPROTECTOR_STRONG; do
    grep -qx "CONFIG_${option}=y" "$out/.config" || { echo "Missing CONFIG_$option" >&2; exit 1; }
done
dest=$(mktemp -d "${NX_CPUCP_TMP:-$out}/cpucp.XXXXXXXX")
echo "Isolated cpucp comparison: $dest"
git -C "$repo" archive "$rev" \
    drivers/thermal/qcom/{thermal_pause,qti_dynamic_hw_trip}.c \
    drivers/soc/qcom/{qcom_cpucp.c,cpucp_fast.c,cpucp_log.c,trace_cpucp.h,pmic-pon-log.c} \
    include/linux/{ipc_logging.h,qcom_scmi_vendor.h} | tar -x -C "$dest"
patch -d "$dest" -p1 --fuzz=0 <"$here/pause.patch"
cp "$here/Kbuild" "$dest/Kbuild"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    PERF_STAGE="$perf" KBUILD_EXTRA_SYMBOLS="$objects/providers/Module.symvers $perf/Module.symvers" \
    M="$dest" -j"${JOBS:-4}" modules
