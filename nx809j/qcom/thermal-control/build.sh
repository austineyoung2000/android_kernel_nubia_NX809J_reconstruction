#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
repo=${NX_SYSMON_REPO:-$out/qcom-cache/sysmon.git}
rev=4012e6925ca71bc6de5897c94d2dd68eb31c5553
for option in FORTIFY_SOURCE UBSAN_BOUNDS STACKPROTECTOR_STRONG; do
    grep -qx "CONFIG_${option}=y" "$out/.config" || { echo "Missing CONFIG_$option" >&2; exit 1; }
done
dest=$(mktemp -d "${NX_THERMAL_CONTROL_TMP:-$out}/thermal-control.XXXXXXXX")
echo "Isolated thermal-control comparison: $dest"
git -C "$repo" archive "$rev" \
    drivers/thermal/qcom/{cpu_hotplug.c,thermal_config.c,qti_thermal_vendor_hooks.c,qcom-spmi-temp-alarm.c,lmh_stats.c,trace_lmh_stats.h} | tar -x -C "$dest"
cp "$here/Kbuild" "$dest/Kbuild"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    M="$dest" -j"${JOBS:-4}" modules
