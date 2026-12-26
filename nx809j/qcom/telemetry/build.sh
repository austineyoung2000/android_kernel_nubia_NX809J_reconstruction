#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
objects=$(realpath "${1:?Pass the platform objects directory}")
io=$(realpath "${2:?Pass the PMIC I/O stage}")
display=$(realpath "${3:?Pass the display provider stage}")
power=$(realpath "${4:?Pass the power provider stage}")
for dir in "$objects/providers" "$io" "$display" "$power"; do
    test -s "$dir/Module.symvers"
done
repo=${NX_SYSMON_REPO:-$out/qcom-cache/sysmon.git}
rev=4012e6925ca71bc6de5897c94d2dd68eb31c5553
for option in FORTIFY_SOURCE UBSAN_BOUNDS STACKPROTECTOR_STRONG; do
    grep -qx "CONFIG_${option}=y" "$out/.config" || { echo "Missing CONFIG_$option" >&2; exit 1; }
done
dest=$(mktemp -d "${NX_TELEMETRY_TMP:-$out}/telemetry.XXXXXXXX")
echo "Isolated telemetry comparison: $dest"
git -C "$repo" archive "$rev" \
    drivers/hwmon/{hwmon,qti_btl,qti_amoled_ecm}.c \
    drivers/soc/qcom/{qcom_voltage_adj,qcom_fdcvs}.c \
    drivers/powercap/qcom/{trace.h,qti_power_telemetry.c,qti_power_telemetry.h,qti_ptd_share.c,qti_ptd_share.h} \
    include/linux/ipc_logging.h include/linux/soc/qcom/{qptf,smem,panel_event_notifier}.h \
    include/soc/qcom/qcom_voltage_adj.h | tar -x -C "$dest"
patch -d "$dest" -p1 --fuzz=0 <"$here/index-error.patch"
cp "$here/Kbuild" "$dest/Kbuild"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    KBUILD_EXTRA_SYMBOLS="$objects/providers/Module.symvers $io/Module.symvers $display/Module.symvers $power/Module.symvers" \
    M="$dest" -j"${JOBS:-4}" modules
