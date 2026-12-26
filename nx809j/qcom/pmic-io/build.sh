#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
objects=$(realpath "${1:?Pass the platform objects directory}")
test -s "$objects/providers/Module.symvers"
repo=${NX_SYSMON_REPO:-$out/qcom-cache/sysmon.git}
rev=4012e6925ca71bc6de5897c94d2dd68eb31c5553
for option in FORTIFY_SOURCE UBSAN_BOUNDS STACKPROTECTOR_STRONG; do
    grep -qx "CONFIG_${option}=y" "$out/.config" || { echo "Missing CONFIG_$option" >&2; exit 1; }
done
dest=$(mktemp -d "${NX_PMIC_IO_TMP:-$out}/pmic-io.XXXXXXXX")
echo "Isolated pmic-io comparison: $dest"
git -C "$repo" archive "$rev" \
    drivers/iio/adc/qcom-{spmi-adc5-gen3,vadc-common}.c \
    drivers/pinctrl/qcom/pinctrl-spmi-{gpio,mpp}.c \
    drivers/regulator/qti-ocp-notifier.c drivers/spmi/spmi-pmic-arb-debug.c \
    drivers/powercap/qcom/{qptf.c,qptf_internal.h} \
    include/linux/{ipc_logging.h,adc-tm-clients.h,iio/adc/qcom-vadc-common.h,soc/qcom/qptf.h} \
    include/dt-bindings/iio/qcom,spmi-vadc.h | tar -x -C "$dest"
cp "$here/Kbuild" "$dest/Kbuild"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    KBUILD_EXTRA_SYMBOLS="$objects/providers/Module.symvers" \
    M="$dest" -j"${JOBS:-4}" modules
