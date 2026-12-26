#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Restore the earlier provider modules using their original pinned recipes.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
repo=$(realpath "${1:?Pass a Qualcomm platform Git repository containing the provider revision}")
rev=d0285f465f51504f74cdda503ceb405bbb389b95
out=$(realpath "${NX_OUT:?Set NX_OUT to a full ARM64 common build}")
test -s "$out/Module.symvers"
git -C "$repo" cat-file -e "$rev^{commit}"
dest=$(mktemp -d "$out/remaining-providers.XXXXXXXX")
echo "Provider output: $dest"
mkdir "$dest"/{providers,bridge,tail,usb,transport,walt}
git -C "$repo" archive "$rev" drivers/{rpmsg,soc/qcom,clk/qcom,virt/gunyah,firmware/qcom,regulator,dma-buf/heaps,iommu} \
    drivers/interconnect/icc-clk.c include kernel/trace arch/arm64/{gunyah,include/asm/gunyah} | tar -x -C "$dest/providers"
cp "$here/../providers/"{Kbuild,scm-headers.h} "$dest/providers/"
git -C "$dest/providers" apply --no-index "$here/../providers/clock.patch"
export ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1
build=(make -C "$root/kernel_platform/common" O="$out" -j"${JOBS:-8}")
"${build[@]}" M="$dest/providers" modules > "$dest/providers.log" 2>&1
git -C "$repo" archive "$rev" drivers/hwtracing/coresight drivers/soc/qcom drivers/iommu drivers/remoteproc include | tar -x -C "$dest/bridge"
cp "$here/provider-bridge.Kbuild" "$dest/bridge/Kbuild"
mkdir -p "$dest/bridge/overlay/linux/"{soc/qcom,remoteproc}
cp "$dest/bridge/include/linux/remoteproc/qcom_rproc.h" "$dest/bridge/overlay/linux/remoteproc/"
cp "$dest/bridge/include/linux/soc/qcom/"{qmi,pdr}.h "$dest/bridge/overlay/linux/soc/qcom/"
"${build[@]}" M="$dest/bridge" KBUILD_EXTRA_SYMBOLS="$dest/providers/Module.symvers" modules > "$dest/bridge.log" 2>&1
# Some prior candidates are based on the later platform revision and existing stock-derived patches.
later=4012e6925ca71bc6de5897c94d2dd68eb31c5553
git -C "$repo" archive "$rev" include drivers/pinctrl/qcom drivers/usb/redriver drivers/soc/qcom/dcvs drivers/soc/qcom/mdt_loader.c | tar -x -C "$dest/tail"
git -C "$repo" archive "$later" drivers/phy/qualcomm drivers/soc/qcom/{qcom_stats,smp2p_sleepstate}.c drivers/remoteproc/{qcom_sysmon.c,qcom_common.h} include/soc/qcom/qcom_stats.h | tar -x -C "$dest/tail"
cp "$here/../transport/canoe-gpio.h" "$dest/tail/drivers/pinctrl/qcom/"
git -C "$dest/tail" apply --no-index "$here/../transport/canoe-gpio.patch"
patch -d "$dest/tail" -p1 --fuzz=0 < "$here/../sleep/sleep.patch"
patch -d "$dest/tail" -p1 --fuzz=0 < "$here/../power/mdt-adsp.patch"
cp "$here/provider-tail.Kbuild" "$dest/tail/Kbuild"
"${build[@]}" M="$dest/tail" KBUILD_EXTRA_SYMBOLS="$dest/providers/Module.symvers $dest/bridge/Module.symvers" modules > "$dest/tail.log" 2>&1
usb_rev=557159b6a0d06f1c6f07ec4c1f22bc9309a113e4
git -C "$repo" archive "$usb_rev:drivers/usb/repeater" repeater.c repeater-qti-pmic-eusb2.c | tar -x -C "$dest/usb"
git -C "$repo" archive "$usb_rev" include/linux/usb/{dwc3-msm.h,repeater.h} | tar -x -C "$dest/usb"
git -C "$dest/usb" apply --no-index "$here/../usb/omit-optional.patch"
cp "$here/../usb/Kbuild" "$dest/usb/"
"${build[@]}" M="$dest/usb" modules >"$dest/usb.log" 2>&1
git -C "$repo" archive "$rev" drivers/{soc/qcom,firmware/qcom/si_core,usb/dwc3,usb/redriver,spmi,pinctrl/qcom,base/regmap,misc/qseecom_proxy.c,remoteproc/qcom_common.h} include | tar -x -C "$dest/transport"
cp -R "$root/vendor/qcom/opensource/securemsm-kernel" "$dest/transport/secure"
cp "$here/../transport/canoe-usb.h" "$dest/transport/drivers/usb/dwc3/"
git -C "$dest/transport" apply --no-index "$here/../transport/canoe-usb.patch"
git -C "$dest/transport" apply --no-index "$here/../transport/regmap-guard.patch"
mkdir -p "$dest/transport/overlay/linux/"{soc/qcom,remoteproc}
cp "$dest/transport/include/linux/remoteproc/qcom_rproc.h" "$dest/transport/overlay/linux/remoteproc/"
cp "$dest/transport/include/linux/soc/qcom/"{qmi,pdr}.h "$dest/transport/overlay/linux/soc/qcom/"
{
    for target in dwc3-msm mem_object qseecom_proxy si_core_module smcinvoke_dlkm wcd_usbss_i2c qti-regmap-debugfs; do
        echo "obj-m += $target.o"
    done
    grep -v '^obj-m +=' "$here/../transport/Kbuild"
} >"$dest/transport/Kbuild"
extra="$dest/providers/Module.symvers $dest/bridge/Module.symvers $dest/tail/Module.symvers"
"${build[@]}" M="$dest/transport" KBUILD_EXTRA_SYMBOLS="$extra $dest/usb/Module.symvers" modules >"$dest/transport.log" 2>&1
wrev=425660c4af5603a8f96844836b6355dc1aef1bc1
git -C "$repo" archive "$wrev" kernel/sched/walt drivers/soc/qcom/{dcvs,socinfo.c,msm_performance.c} drivers/perf/qcom_llcc_pmu.c include | tar -x -C "$dest/walt"
cp "$here/../perf/"{nbia_demand,nbia_controls,nbia_sysfs,nbia_tasks,nbia_rules,safg,safg_math}.h "$dest/walt/kernel/sched/walt/"
git -C "$dest/walt" apply --no-index "$here/../perf/nbia.patch"
git -C "$dest/walt" apply --no-index "$here/../perf/safg.patch"
git -C "$repo" archive "$rev" kernel/sched/walt/pipeline.c | tar -x -C "$dest/walt"
git -C "$dest/walt" apply --no-index "$here/../perf/placement.patch"
git -C "$dest/walt" apply --no-index "$here/../perf/walt-hooks.patch"
sed '/^obj-m += /c\obj-m += socinfo.o sched-walt.o' "$here/../perf/Kbuild" >"$dest/walt/Kbuild"
"${build[@]}" M="$dest/walt" KBUILD_EXTRA_SYMBOLS="$extra" modules >"$dest/walt.log" 2>&1
printf 'NX_PROVIDER_SYMVERS="%s %s %s %s"\n' "$extra" "$dest/usb/Module.symvers" "$dest/transport/Module.symvers" "$dest/walt/Module.symvers"
