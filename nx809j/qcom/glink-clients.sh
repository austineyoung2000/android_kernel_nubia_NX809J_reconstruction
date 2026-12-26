#!/usr/bin/env bash
# Compile-only comparison. The generic battery charger lacks device policy.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
obj=$(realpath "${1:?Pass the NX_PROVIDERS output directory}")
transport=$(realpath "${2:?Pass the transport.sh output directory}")
display=$(realpath "${3:?Pass the display.sh output directory}")
tables=("$obj/providers/Module.symvers" "$transport/Module.symvers" "$display/Module.symvers")
for table in "${tables[@]}"; do test -s "$table"; done
src=${NX_PROVIDER_REPO:-$out/qcom-cache/providers.git}
rev=d0285f465f51504f74cdda503ceb405bbb389b95
dest=$(mktemp -d "$out/clients.XXXXXXXX")
echo "PMIC GLINK clients: $dest"
echo "Comparison only. Do not install the generic charger or debug modules." >&2
git -C "$src" archive "$rev" drivers/soc/qcom/{charger-ulog-glink,pmic-glink-debug,qti_battery_debug}.c \
    drivers/usb/typec/ucsi/ucsi_qti_glink.c drivers/iio/adc/qti-glink-adc.c \
    drivers/power/supply/qti_battery_charger.c | tar -x -C "$dest"
cp "$here/transport/clients.Kbuild" "$dest/Kbuild"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    M="$dest" TRANSPORT="$transport" KBUILD_EXTRA_SYMBOLS="${tables[*]}" -j"${JOBS:-8}" modules
