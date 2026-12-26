#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Isolated comparisons only. No flash, install, signing bypass or stock symvers.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:?Completed strict common ARM64 build}")
soc=$(realpath "${1:?Qualcomm mirror}")
nubia=$(realpath "${2:?Older Nubia mirror}")
oem=$(realpath "${3:?Coding-BR mirror}")
platform=$(realpath "${4:?Previous staged platform output}")
oem_base=$(realpath "${5:?Previous staged OEM output}")
panel=$(realpath "${6:?Source-built panel provider}")
transport=$(realpath "${7:?Source-built transport provider}")
stock=$(realpath "${8:?Verified stock reference directory}")
extra=${NX_PROVIDER_SYMVERS:?All previous genuine source-built provider tables, including platform and OEM}
[[ "$extra" == *"$platform/Module.symvers"* && "$extra" == *"$oem_base/Module.symvers"* ]] || { echo "Missing platform or OEM provider table"; exit 1; }
rev=4012e6925ca71bc6de5897c94d2dd68eb31c5553
qrev=d0285f465f51504f74cdda503ceb405bbb389b95
nrev=8de9d7cd9c27d419b33569e2d0480a40911afb68
orev=d2e37ef321b63c71bba26a5b7d0a71fd0ffa3445
july=fddb80c06ad6b9d1b972026d1d0711d82030f191
export ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1
grep -Fxq 'CONFIG_WERROR=y' "$out/.config"
grep -Fxq '# CONFIG_CFI_PERMISSIVE is not set' "$out/.config"
dest=$(mktemp -d "$out/followup.XXXXXXXX")
echo "Experimental output: $dest"
build=(make -C "$root/kernel_platform/common" O="$out" -j"${JOBS:-6}")
run() { local dir=$1 tables=$2; shift 2; "${build[@]}" M="$dest/$dir" KBUILD_EXTRA_SYMBOLS="$tables" "$@" modules >"$dest/$dir/build.log" 2>&1; }
for group in legacy oem qpace cdsp pci zram misc qti flash zlog-consumers zlog-ref tpd; do mkdir "$dest/$group"; done
# The old vendor implementation is source-backed, not promoted to runtime use.
git -C "$nubia" archive "$nrev" drivers/vendor/soc/qcom/{kmparam,pmlog} drivers/nfc/st54j | tar -x -C "$dest/legacy"
git -C "$dest/legacy" apply --no-index "$here/legacy.patch"
sed "s|\$(src)/../restored-panel/include|$panel/include|" "$here/legacy.Kbuild" >"$dest/legacy/Kbuild"
run legacy "$extra"
# Import exact source paths and required upstream assembly section-data inputs only.
mapfile -t source_paths <"$here/oem-source-paths.txt"
mapfile -t data_paths <"$here/oem-data-paths.txt"
git -C "$oem" archive "$orev:kernel_development/drivers/reconstructed" "${source_paths[@]}" "${data_paths[@]}" | tar -x -C "$dest/oem"
(cd "$dest/oem"; tail -n +2 "$here/oem-inputs.tsv" | tr '\t' ' ' | awk '{print $1 "  " $2}' | sha256sum -c -)
git -C "$dest/oem" apply --no-index "$here/oem.patch"
printf 'ccflags-y += -I%s/include -DCONFIG_QCOM_SCM_MODULE=1\n' "$panel" >>"$dest/oem/ftmmod/Makefile"
echo 'obj-m += aw86320/ aw9620x/ ftmmod/ haptic_86938/' >"$dest/oem/Kbuild"
run oem "$extra $dest/legacy/Module.symvers"
# Replace only the named provider in the prior *source-built* table.
# All other CRC records remain byte-for-byte as built.
for group in qpace cdsp pci; do
    case "$group" in
    qpace) name=qpace_drv; paths=(drivers/soc/qcom/qpace); patch=qpace;;
    cdsp) name=cdsprm; paths=(drivers/soc/qcom/cdsprm.c); patch=cdsprm;;
    pci) name=pci-msm-drv; paths=(drivers/pci/controller); patch=pci;;
    esac
    cp -a "$platform/include" "$platform/nx-canoe-options.h" "$dest/$group/"
    git -C "$soc" archive "$rev" "${paths[@]}" | tar -x -C "$dest/$group"
    git -C "$dest/$group" apply --no-index "$here/$patch.patch"
    head -3 "$platform/Kbuild" >"$dest/$group/Kbuild"
    grep -E "^obj-m \+= $name\.o$|^$name-y :=" "$platform/Kbuild" >>"$dest/$group/Kbuild"
    if [[ $group == pci ]]; then grep '^CFLAGS_drivers/pci/controller/pci-msm' "$platform/Kbuild" >>"$dest/$group/Kbuild"; fi
    awk -v name="$name" '$3 !~ ("/" name "$")' "$platform/Module.symvers" >"$dest/$group/platform-subset.symvers"
    run "$group" "${extra//$platform\/Module.symvers/$dest/$group/platform-subset.symvers}"
done
# Qualcomm zram/zsmalloc use the older four-argument QPACE consumer ABI.
cp -a "$platform/include" "$platform/nx-canoe-options.h" "$dest/zram/"
git -C "$soc" archive "$qrev" drivers/block/zram mm/zsmalloc.c include/linux/zsmalloc.h drivers/soc/qcom/qpace/qpace.h | tar -x -C "$dest/zram"
git -C "$dest/zram" apply --no-index "$here/zram.patch"
cp "$here/zram.Kbuild" "$dest/zram/Kbuild"
run zram "${extra//$platform\/Module.symvers/$dest/qpace/platform-subset.symvers} $dest/qpace/Module.symvers"
# Restore only the one exact recovered prior charging input. Do not force old
# patches onto the two unrecovered supplier/policy files.
git -C "$oem" show "$orev:kernel_development/drivers/zte_misc/zte_misc.c" >"$dest/misc/zte_misc.c"
(cd "$dest/misc"; echo '35d4c93079b0e3bf77181f769115b1a96146d28159e2955694e9df7f9c1e9071  zte_misc.c' | sha256sum -c -)
for p in policy battery providers lifetime drain; do git -C "$dest/misc" apply --no-index --include=zte_misc.c "$here/../charging/$p.patch"; done
cp "$here/../charging/"{callbacks,registry,pack,battery,properties,supply,cleanup}.h "$dest/misc/"
echo 'obj-m += zte_misc.o' >"$dest/misc/Kbuild"
run misc ""
# Reuse exact prior hardware source and patch in comparison-only group.
bash "$here/../charging/hardware.sh" "$oem_base/nubia_hw_version" >"$dest/hardware.log" 2>&1
hw=$(sed -n 's/^Isolated hardware comparison: //p' "$dest/hardware.log")
git -C "$soc" archive "$qrev:drivers/power/supply" qti_battery_charger.c | tar -x -C "$dest/qti"
(cd "$dest/qti"; echo '85e1e371fd360ede14fbb4d82e17943d69143778495bd5e1e0bab145be5b0125  qti_battery_charger.c' | sha256sum -c -)
git -C "$dest/qti" apply --no-index "$here/../charging/qti.patch"
cp "$here/../charging/"{supply,properties,callbacks,qti,charger-class,capacity-display,fast-capacity,thermal-banks}.h "$dest/qti/"
echo 'obj-m += qti_battery_charger.o' >"$dest/qti/Kbuild"
grep '^ccflags-y' "$here/../transport/clients.Kbuild" >>"$dest/qti/Kbuild"
awk '$3 !~ /\/zte_misc\/zte_misc$/ && $3 !~ /\/nubia_hw_version\/nubia_hw_version$/' "$oem_base/Module.symvers" >"$dest/qti/oem-subset.symvers"
run qti "${extra//$oem_base\/Module.symvers/$dest/qti/oem-subset.symvers} $hw/Module.symvers $dest/misc/Module.symvers" TRANSPORT="$transport"
cp -a "$platform/include" "$platform/nx-canoe-options.h" "$dest/flash/"
mkdir -p "$dest/flash/drivers/leds/flash"
cp "$platform/drivers/leds/flash/leds-qcom-flash.c" "$dest/flash/drivers/leds/flash/"
head -3 "$platform/Kbuild.full" >"$dest/flash/Kbuild"
grep 'leds.qcom.flash' "$platform/Kbuild.full" >>"$dest/flash/Kbuild"
run flash "$extra $dest/qti/Module.symvers"
git -C "$nubia" archive "$nrev" drivers/vendor/common/zlog include/vendor/comdef/zlog_common_base.h | tar -x -C "$dest/zlog-ref"
bash "$here/../zlog/build.sh" "$dest/zlog-ref" >"$dest/zlog.log" 2>&1
zlog=$(sed -n 's/^Isolated ZLOG comparison: //p' "$dest/zlog.log")
# Re-stage July source to preserve the same fingerprint argument fix already audited.
python3 "$here/../remaining/oem.py" stage "$dest/july" --repo "$oem" --panel "$panel" --stock "$stock"
for n in fp_goodix zte_fingerprint zlog_test zte_led; do cp -a "$dest/july/$n" "$dest/zlog-consumers/"; done
echo 'obj-m += fp_goodix/ zte_fingerprint/ zlog_test/ zte_led/' >"$dest/zlog-consumers/Kbuild"
awk '$3 !~ /\/zlog_common\/zlog_common$/ && $3 !~ /\/zlog_exception\/zlog_exception$/ && $3 !~ /\/zte_misc\/zte_misc$/' "$oem_base/Module.symvers" >"$dest/zlog-consumers/oem-subset.symvers"
run zlog-consumers "${extra//$oem_base\/Module.symvers/$dest/zlog-consumers/oem-subset.symvers} $zlog/Module.symvers $dest/misc/Module.symvers"
cp -a "$dest/july/zte_tpd/." "$dest/tpd/"
sed -i '/ccflags-y :=/,$d' "$dest/tpd/Makefile"
printf 'ccflags-y := -I$(src) -include $(src)/defs.h -I%s/include -DCONFIG_QCOM_PANEL_EVENT_NOTIFIER_MODULE=1\n' "$panel" >>"$dest/tpd/Makefile"
if run tpd "$extra $dest/legacy/Module.symvers"; then echo "Unexpected strict TPD success; audit before promotion"; else echo "TPD held: $dest/tpd/build.log"; fi
echo "Still comparison-only. No installed modules. See $dest"
