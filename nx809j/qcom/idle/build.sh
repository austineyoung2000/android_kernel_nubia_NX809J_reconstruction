#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
perf=$(realpath "${1:?Pass the performance build directory}")
power=$(realpath "${2:?Pass the power stage}")
transport=$(realpath "${3:?Pass the transport stage}")
for dir in "$perf" "$power" "$transport"; do
    test -s "$dir/Module.symvers"
done
repo=${NX_SYSMON_REPO:-$out/qcom-cache/sysmon.git}
rev=4012e6925ca71bc6de5897c94d2dd68eb31c5553
for option in FORTIFY_SOURCE UBSAN_BOUNDS STACKPROTECTOR_STRONG; do
    grep -qx "CONFIG_${option}=y" "$out/.config" || { echo "Missing CONFIG_$option" >&2; exit 1; }
done
dest=$(mktemp -d "${NX_IDLE_TMP:-$out}/idle.XXXXXXXX")
echo "Isolated idle comparison: $dest"
git -C "$repo" archive "$rev" \
    drivers/cpuidle/governors/{qcom-cluster-lpm.c,qcom-lpm-sysfs.c,qcom-lpm.c,qcom-lpm.h,trace-cluster-lpm.h,trace-qcom-lpm.h} \
    drivers/irqchip/msm_show_resume_irq.c \
    drivers/soc/qcom/{msm_show_epoch.c,slc_perfmon.c,qcom_lpm_monitor.c,qcom_lpm_monitor_service_v01.c,qcom_lpm_monitor_service_v01.h} \
    drivers/soc/qcom/dcvs/{bwmon.c,bwmon.h,trace-dcvs.h} \
    include/soc/qcom/{qcom_lpm_monitor,slc_perfmon_scmi,pmu_lib,dcvs}.h \
    include/linux/{qcom_scmi_vendor,soc/qcom/qmi}.h | tar -x -C "$dest"
memlat=b5430aa6f7c75c4ac44d09e9f14e3e4ec960ed21
git -C "$repo" archive "$memlat" drivers/soc/qcom/dcvs/memlat.c | tar -x -C "$dest"
patch -d "$dest" -p1 --fuzz=0 <"$here/thermal.patch"
cp "$here/freezer.h" "$dest/drivers/irqchip/"
cp "$here/Kbuild" "$dest/Kbuild"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    PERF_STAGE="$perf" KBUILD_EXTRA_SYMBOLS="$perf/Module.symvers $power/Module.symvers $transport/Module.symvers" \
    M="$dest" -j"${JOBS:-4}" modules
