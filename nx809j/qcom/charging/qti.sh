#!/usr/bin/env bash
# Isolated ARM64 comparison only. Never install this trial charger.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
clients=$(realpath "${1:?Pass glink-clients output}")
transport=$(realpath "${2:?Pass transport output}")
display=$(realpath "${3:?Pass display output}")
charging=$(realpath "${4:?Pass charging comparison output}")
providers=$(realpath "${5:?Pass NX_PROVIDERS output}")
hardware=$(realpath "${6:?Pass hardware comparison output}")
tables=("$hardware/Module.symvers" "$transport/Module.symvers" "$display/Module.symvers" "$charging/Module.symvers" "$providers/providers/Module.symvers")
for table in "${tables[@]}"; do test -s "$table"; done
dest=$(mktemp -d "$out/qti.XXXXXXXX")
echo "Isolated charger comparison: $dest"
echo "Do not install. Thermal and state of charge policies incomplete." >&2
cp "$clients/drivers/power/supply/qti_battery_charger.c" "$dest/"
cd "$dest"
echo '85e1e371fd360ede14fbb4d82e17943d69143778495bd5e1e0bab145be5b0125  qti_battery_charger.c' | sha256sum -c -
git apply --no-index "$here/qti.patch"
cp "$here"/{supply,properties,callbacks,qti,charger-class,capacity-display,fast-capacity,thermal-banks}.h .
echo 'obj-m += qti_battery_charger.o' >Kbuild
grep '^ccflags-y' "$here/../transport/clients.Kbuild" >>Kbuild
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    M="$dest" TRANSPORT="$transport" KBUILD_EXTRA_SYMBOLS="${tables[*]}" -j"${JOBS:-4}" modules
