#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
transport=$(realpath "${1:?Pass the transport build directory}")
test -s "$transport/Module.symvers"
repo=${NX_SYSMON_REPO:-$out/qcom-cache/sysmon.git}
rev=4012e6925ca71bc6de5897c94d2dd68eb31c5553
for option in FORTIFY_SOURCE UBSAN_BOUNDS STACKPROTECTOR_STRONG; do
    grep -qx "CONFIG_${option}=y" "$out/.config" || { echo "Missing CONFIG_$option" >&2; exit 1; }
done
dest=$(mktemp -d "${NX_PMIC_TMP:-$out}/pmic.XXXXXXXX")
echo "Isolated pmic comparison: $dest"
git -C "$repo" archive "$rev" \
    drivers/mfd/qcom-{i2c,spmi}-pmic.c drivers/nvmem/qcom-spmi-sdam.c \
    drivers/soc/qcom/qcom-pmic-ecid.c drivers/power/reset/{qcom-pon,qcom-reboot-reason,reboot-mode}.c \
    include/linux/qti-regmap-debugfs.h | tar -x -C "$dest"
patch -d "$dest" -p1 --fuzz=0 <"$here/reasons.patch"
cp "$here/Kbuild" "$dest/Kbuild"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    KBUILD_EXTRA_SYMBOLS="$transport/Module.symvers" \
    M="$dest" -j"${JOBS:-4}" modules
