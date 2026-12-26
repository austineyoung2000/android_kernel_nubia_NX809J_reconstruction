#!/usr/bin/env bash
# Stage external display providers for link checks only.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
obj=$(realpath "${1:?Pass the NX_PROVIDERS output directory}")
test -s "$obj/providers/Module.symvers"
test -s "$obj/Module.symvers"
src=${NX_PROVIDER_REPO:-$out/qcom-cache/providers.git}
rev=d0285f465f51504f74cdda503ceb405bbb389b95
dest=$(mktemp -d "$out/transport.XXXXXXXX")
echo "Transport: $dest"
git -C "$src" archive "$rev" drivers/{soc/qcom,firmware/qcom/si_core,usb/dwc3,usb/redriver,spmi,pinctrl/qcom,base/regmap,misc/qseecom_proxy.c,remoteproc/qcom_common.h} include | tar -x -C "$dest"
cp -R "$root/vendor/qcom/opensource/securemsm-kernel" "$dest/secure"
cp "$here/transport/canoe-gpio.h" "$dest/drivers/pinctrl/qcom/"
git -C "$dest" apply --no-index "$here/transport/canoe-gpio.patch"
cp "$here/transport/canoe-usb.h" "$dest/drivers/usb/dwc3/"
git -C "$dest" apply --no-index "$here/transport/canoe-usb.patch"
# Keep register writes out of the normal build. Restore the stock check in debug sources.
git -C "$dest" apply --no-index "$here/transport/regmap-guard.patch"
mkdir -p "$dest/overlay/linux/soc/qcom"
mkdir -p "$dest/overlay/linux/remoteproc"
cp "$dest/include/linux/remoteproc/qcom_rproc.h" "$dest/overlay/linux/remoteproc/"
cp "$dest/include/linux/soc/qcom/"{qmi,pdr}.h "$dest/overlay/linux/soc/qcom/"
cp "$here/transport/Kbuild" "$dest/"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    M="$dest" KBUILD_EXTRA_SYMBOLS="$obj/providers/Module.symvers $obj/rproc/Module.symvers $obj/usb/Module.symvers" \
    -j"${JOBS:-8}" modules
