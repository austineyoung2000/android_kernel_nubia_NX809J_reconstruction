#!/usr/bin/env bash
# Compile isolated Qualcomm candidates. No boot integration.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
test -s "$out/include/config/auto.conf" || { echo 'Run nx809j/build.sh first' >&2; exit 1; }
for opt in MODULE_SIG MODULE_SIG_PROTECT MODVERSIONS CFI_CLANG CFI_ICALL_NORMALIZE_INTEGERS TRIM_UNUSED_KSYMS; do
    grep -Fxq "CONFIG_$opt=y" "$out/include/config/auto.conf" || exit 1
done
mods=f2ecb6a09ea56bd8ec9a0bfd2e97f45e200ab322
platform=557159b6a0d06f1c6f07ec4c1f22bc9309a113e4
synx=ffb4a77170e0e688f1c898513badd0e573789233
fixes=(4ae88ddf096a9c2a96cf03a2a067dec2dacd057e 684f813c7771f4a3e4c31b4ad345ec91be9a41ea)
cache="$out/qcom-cache"
mkdir -p "$cache"
fetch() {
    local repo=$1 project=$2 rev=$3 depth=$4
    if ! git -C "$repo" cat-file -e "$rev^{commit}" 2>/dev/null; then
        git init -q --bare "$repo"
        git -C "$repo" fetch --no-tags --depth="$depth" "https://github.com/LineageOS/$project.git" "$rev"
    fi
}
m=${NX_MODULES_REPO:-$cache/modules.git}
p=${NX_PLATFORM_REPO:-$cache/platform.git}
if [[ -z ${NX_MODULES_REPO:-} ]]; then fetch "$m" android_kernel_qcom_sm8850-modules "$mods" 101; fi
if [[ -z ${NX_PLATFORM_REPO:-} ]]; then fetch "$p" android_kernel_qcom_sm8850 "$platform" 1; fi
providers=d0285f465f51504f74cdda503ceb405bbb389b95
if [[ ${NX_PROVIDERS:-0} == 1 ]]; then
    test -s "$out/Module.symvers" || { echo 'Full build required' >&2; exit 1; }
    NX_RPROC=1
    src=${NX_PROVIDER_REPO:-$cache/providers.git}
    if [[ -z ${NX_PROVIDER_REPO:-} ]]; then fetch "$src" android_kernel_qcom_sm8850 "$providers" 1; fi
fi
tmp=$(mktemp -d "$out/qcom.XXXXXXXX")
echo "Objects: $tmp"
mkdir -p "$tmp"/{synx,mmrm,fence}
git -C "$m" archive "$mods:qcom/opensource/mmrm-driver" driver/src | tar -x -C "$tmp/mmrm"
git -C "$m" archive "$synx" msm/synx include | tar -x -C "$tmp/synx"
for rev in "${fixes[@]}"; do
    git -C "$m" diff --no-ext-diff --no-textconv "$rev^" "$rev" -- msm/synx | git -C "$tmp/synx" apply --no-index
done
git -C "$p" archive "$platform" include/linux/{clk/qcom.h,soc/qcom/msm_mmrm.h,gh_cpusys_vm_mem_access.h} \
    include/linux/gunyah/{gh_common.h,gh_dbl.h,gh_rm_drv.h} include/soc/qcom/{crm.h,secure_buffer.h} \
    'include/dt-bindings/regulator/qcom,rpmh-regulator-levels.h' | tar -x -C "$tmp"
cp -R "$root/vendor/qcom/opensource/mm-drivers/hw_fence/"{include,src} "$tmp/fence/"
cp "$here/Kbuild" "$tmp/"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 M="$tmp" \
    -j"${JOBS:-8}" msm-mmrm.o ipclite.o synx-driver.o msm_hw_fence.o
if [[ ${NX_RPROC:-0} == 1 ]]; then
    mkdir "$tmp/rproc"
    git -C "$p" archive "$platform" drivers/remoteproc/{qcom_common.c,qcom_tracepoints.c,qcom_common.h} \
        include/trace/events/rproc_qcom.h include/linux/{remoteproc/qcom_rproc.h,rpmsg/qcom_glink.h} | tar -x -C "$tmp/rproc"
    cp "$here/rproc/Kbuild" "$tmp/rproc/"
    make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
        M="$tmp/rproc" -j"${JOBS:-8}" rproc_qcom_common.o
fi
if [[ ${NX_USB:-0} == 1 ]]; then
    test -s "$out/Module.symvers" || { echo 'USB requires a full kernel build' >&2; exit 1; }
    mkdir "$tmp/usb"
    git -C "$p" archive "$platform:drivers/usb/repeater" repeater.c repeater-qti-pmic-eusb2.c | tar -x -C "$tmp/usb"
    git -C "$p" archive "$platform" include/linux/usb/{dwc3-msm.h,repeater.h} | tar -x -C "$tmp/usb"
    git -C "$tmp/usb" apply --no-index "$here/usb/omit-optional.patch"
    cp "$here/usb/Kbuild" "$tmp/usb/"
    make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
        M="$tmp/usb" -j"${JOBS:-8}" modules
fi
if [[ -n ${NX_REFERENCES:-} ]]; then
    python3 "$here/../check-vendor.py" "$NX_REFERENCES" "$tmp"
fi
if [[ ${NX_PROVIDERS:-0} == 1 ]]; then
    dest="$tmp/providers"
    mkdir "$dest"
    git -C "$src" archive "$providers" drivers/{rpmsg,soc/qcom,clk/qcom,virt/gunyah,firmware/qcom,regulator,dma-buf/heaps,iommu} \
        drivers/interconnect/icc-clk.c include kernel/trace arch/arm64/{gunyah,include/asm/gunyah} | tar -x -C "$dest"
    cp "$here/providers/"{Kbuild,scm-headers.h} "$dest/"
    git -C "$dest" apply --no-index "$here/providers/clock.patch"
    build=(make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 -j"${JOBS:-8}")
    "${build[@]}" M="$dest" modules
    "${build[@]}" M="$tmp/rproc" KBUILD_EXTRA_SYMBOLS="$dest/Module.symvers" modules
    "${build[@]}" M="$tmp" KBUILD_EXTRA_SYMBOLS="$dest/Module.symvers $tmp/rproc/Module.symvers" modules
    if [[ -n ${NX_REFERENCES:-} ]]; then
        python3 "$here/../check-linked.py" "$NX_REFERENCES" "$tmp"
    fi
elif [[ -s "$out/Module.symvers" ]]; then
    make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 \
        KBUILD_GENDWARFKSYMS_STABLE=1 M="$tmp" -j"${JOBS:-8}" ipclite.ko
fi
