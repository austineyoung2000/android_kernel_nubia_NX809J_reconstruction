#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Stage pinned platform sources and two stock-derived changes in a fresh external module directory.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
objects=$(realpath "${1:?Pass the platform objects directory}")
power=$(realpath "${2:?Pass the power provider directory}")
sysmon=$(realpath "${3:?Pass the SYSMON build directory}")
repo=${NX_SYSMON_REPO:-$out/qcom-cache/sysmon.git}
rev=4012e6925ca71bc6de5897c94d2dd68eb31c5553
dest=$(mktemp -d "${NX_SLEEP_TMP:-$out}/sleep.XXXXXXXX")
echo "Isolated sleep comparison: $dest"
git -C "$repo" archive "$rev" \
    drivers/soc/qcom/{adsp_sleepmon,boot_stats,cpuss_telemetry,qcom_cpuss_sleep_stats_v4,qcom_stats,smp2p,smp2p_sleepstate}.c \
    drivers/thermal/qcom/{lmh_stats.c,trace_lmh_stats.h} drivers/remoteproc/qcom_common.h \
    include/linux/{ipc_logging.h,qcom_scmi_vendor.h,remoteproc/qcom_rproc.h,rpmsg/qcom_glink.h} \
    include/linux/soc/qcom/{smem,adsp_sleepmon_stats}.h include/uapi/misc/adsp_sleepmon.h \
    include/soc/qcom/{cpuss_telemetry,qcom_stats}.h | tar -x -C "$dest"
patch -d "$dest" -p1 --fuzz=0 <"$here/sleep.patch"
cp "$here/Kbuild" "$dest/Kbuild"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    M="$dest" -j"${JOBS:-4}" \
    KBUILD_EXTRA_SYMBOLS="$objects/rproc/Module.symvers $objects/providers/Module.symvers $power/Module.symvers $sysmon/Module.symvers" modules
