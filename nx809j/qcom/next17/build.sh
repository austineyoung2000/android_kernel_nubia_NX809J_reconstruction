#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Isolated strict ARM64 comparisons, not installation images.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:?Strict common kernel output}")
soc=$(realpath "${1:?Qualcomm mirror}")
oem=$(realpath "${2:?Coding-BR mirror including July history pins}")
nubia=$(realpath "${3:?Older Nubia mirror}")
st=$(realpath "${4:?Exact NothingOSS drivers/misc source directory}")
platform=$(realpath "${5:?Previous platform stage}")
oem_base=$(realpath "${6:?Previous July OEM stage}")
transport=$(realpath "${7:?Compiled transport provider}")
hw=$(realpath "${8:?Compiled hardware provider}")
zlog=$(realpath "${9:?Compiled older ZLOG provider}")
extra=${NX_PROVIDER_SYMVERS:?Prior genuine compiled provider symbol tables}
[[ "$extra" == *"$platform/Module.symvers"* && "$extra" == *"$oem_base/Module.symvers"* ]]
grep -Fxq CONFIG_WERROR=y "$out/.config"
grep -Fxq '# CONFIG_CFI_PERMISSIVE is not set' "$out/.config"
export ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1
dest=$(mktemp -d "$out/next17.XXXXXXXX")
echo "Isolated follow-up: $dest"
for dir in qrtr input qti ese nfc; do mkdir "$dest/$dir"; done
run() {
    local dir=$1 tables=$2; shift 2
    make -C "$root/kernel_platform/common" O="$out" M="$dir" -j"${JOBS:-6}" KBUILD_EXTRA_SYMBOLS="$tables" "$@" modules >"$dir/build.log" 2>&1
}
cp -a "$platform/"{include,nx-canoe-options.h,nx-pr-fmt.h} "$dest/qrtr/"
git -C "$soc" archive 4012e6925ca71bc6de5897c94d2dd68eb31c5553 net/qrtr | tar -x -C "$dest/qrtr"
git -C "$dest/qrtr" apply --no-index "$here/qrtr.patch"
{ head -3 "$platform/Kbuild"; grep -E '^(obj-m \+= qrtr|qrtr.*-y :=|CFLAGS_net/qrtr)' "$platform/Kbuild"; } >"$dest/qrtr/Kbuild"
awk '$3 !~ /\/qrtr(-gunyah|-mhi|-smd)?$/' "$platform/Module.symvers" >"$dest/qrtr/platform-subset.symvers"
run "$dest/qrtr" "${extra//$platform\/Module.symvers/$dest/qrtr/platform-subset.symvers}" KBUILD_SYMTYPES=1
# Historical source matches exact previous SHA-256 pins; compare.sh checks all three.
git -C "$oem" show 9bdcc95d4129417cd3a94a3395f5f9d432b886e3:kernel_development/drivers/reconstructed/zte_power_supply/zte_power_supply.c >"$dest/input/zte_power_supply.c"
git -C "$oem" show 80c24f970da55cb8eb524175f9ae3afc71ad6e28:kernel_development/drivers/reconstructed/zte_charger_policy/zte_charger_policy.c >"$dest/input/zte_charger_policy.c"
git -C "$oem" show d2e37ef321b63c71bba26a5b7d0a71fd0ffa3445:kernel_development/drivers/zte_misc/zte_misc.c >"$dest/input/zte_misc.c"
bash "$here/../charging/compare.sh" "$dest/input" >"$dest/charging.log" 2>&1
charging=$(sed -n 's/^Isolated charging comparison: //p' "$dest/charging.log")
git -C "$charging" apply --no-index "$here/registry.patch"
run "$charging" ""
bash "$here/../charging/test.sh" "$charging" >"$dest/charging-tests.log" 2>&1
git -C "$soc" show d0285f465f51504f74cdda503ceb405bbb389b95:drivers/power/supply/qti_battery_charger.c >"$dest/qti/qti_battery_charger.c"
(cd "$dest/qti"; echo '85e1e371fd360ede14fbb4d82e17943d69143778495bd5e1e0bab145be5b0125  qti_battery_charger.c' | sha256sum -c -)
git -C "$dest/qti" apply --no-index "$here/../charging/qti.patch" "$here/qti-zlog.patch"
cp "$here/../charging/"{supply,properties,callbacks,qti,charger-class,capacity-display,fast-capacity,thermal-banks}.h "$dest/qti/"
for group in qti nfc; do
    mkdir -p "$dest/$group/include/vendor/comdef"
    git -C "$nubia" show 8de9d7cd9c27d419b33569e2d0480a40911afb68:include/vendor/comdef/zlog_common_base.h >"$dest/$group/include/vendor/comdef/zlog_common_base.h"
done
echo 'obj-m += qti_battery_charger.o' >"$dest/qti/Kbuild"
grep '^ccflags-y' "$here/../transport/clients.Kbuild" >>"$dest/qti/Kbuild"
echo 'ccflags-y += -I$(src)/include -DCONFIG_VENDOR_ZTE_DEV_MONITOR_SYSTEM=1' >>"$dest/qti/Kbuild"
awk '$3 !~ /\/zte_misc\/zte_misc$|\/nubia_hw_version\/nubia_hw_version$|\/zte_power_supply\/zte_power_supply$|\/zte_charger_policy\/zte_charger_policy$|\/zlog_common\/zlog_common$|\/zlog_exception\/zlog_exception$/' "$oem_base/Module.symvers" >"$dest/qti/oem-subset.symvers"
run "$dest/qti" "${extra//$oem_base\/Module.symvers/$dest/qti/oem-subset.symvers} $hw/Module.symvers $charging/Module.symvers $zlog/Module.symvers" TRANSPORT="$transport"
bash "$here/../charging/test-qti.sh" "$dest/qti" >"$dest/qti-tests.log" 2>&1
# Public ST files from NothingOSS/android_kernel_msm-6.1_nothing_sm7635,
# d5f5f965fd0b478eaf4eb63fd984c5a4a92135a7 (GPL-2.0).
[[ $(git hash-object "$st/st54spi.c") == 9e48b8b15668718687133a4a5af0b2c377a3cfa8 ]]
[[ $(git hash-object "$st/st21nfc.c") == 43e82c00014cf5ceecf43017743b7c976dbbca25 ]]
[[ $(git hash-object "$st/st21nfc.h") == a0216f0b81cb6c05b07bc904c4fef22f9f634ca9 ]]
cp "$st/"{st54spi.c,st21nfc.h} "$dest/ese/"
cp "$st/"{st21nfc.c,st21nfc.h} "$dest/nfc/"
git -C "$dest/ese" apply --no-index "$here/ese.patch"
git -C "$dest/nfc" apply --no-index "$here/nfc.patch"
printf 'obj-m += st54jese.o\nst54jese-y := st54spi.o\n' >"$dest/ese/Kbuild"
printf 'obj-m += st54jnfc.o\nst54jnfc-y := st21nfc.o\nccflags-y += -I$(src)/include -DCONFIG_VENDOR_ZTE_DEV_MONITOR_SYSTEM=1\n' >"$dest/nfc/Kbuild"
run "$dest/ese" ""
run "$dest/nfc" "$zlog/Module.symvers"
echo "Strict comparison output only; no modules installed. $dest"
