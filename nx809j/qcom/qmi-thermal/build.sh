#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
repo=${NX_SYSMON_REPO:-$out/qcom-cache/sysmon.git}
rev=4012e6925ca71bc6de5897c94d2dd68eb31c5553
transport=$(realpath "${1:?Pass the transport build directory}")
test -s "$transport/Module.symvers"
dest=$(mktemp -d "${NX_QMI_THERMAL_TMP:-$out}/qmi-thermal.XXXXXXXX")
echo "Isolated qmi-thermal comparison: $dest"
git -C "$repo" archive "$rev" \
    drivers/thermal/qcom/{qmi_cooling.c,thermal_mitigation_device_service_v01.c,thermal_mitigation_device_service_v01.h,qmi_sensors.h,qmi_sensors_v2.c,thermal_sensor_service_v02.c,thermal_sensor_service_v02.h,thermal_zone_internal.h,qti_userspace_cdev.c} | tar -x -C "$dest"
cp "$here/Kbuild" "$dest/Kbuild"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    TRANSPORT="$transport" KBUILD_EXTRA_SYMBOLS="$transport/Module.symvers" M="$dest" -j"${JOBS:-4}" modules
