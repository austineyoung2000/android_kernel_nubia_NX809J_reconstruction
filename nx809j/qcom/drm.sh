#!/usr/bin/env bash
# Stage external display providers for link checks only.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
obj=$(realpath "${1:?Pass the NX_PROVIDERS output directory}")
test -s "$obj/providers/Module.symvers"
test -s "$obj/Module.symvers"
display=$(realpath "${2:?Pass the display.sh output}")
dp=$(realpath "${3:?Pass the transport.sh output}")
perf=$(realpath "${4:?Pass the performance directory from gpu.sh}")
power=$(realpath "${5:?Pass the power directory from gpu.sh}")
dest=$(mktemp -d "$out/drm.XXXXXXXX")
echo "DRM: $dest"
cp -R "$root/vendor/qcom/opensource/display-drivers/." "$dest/"
cp "$here/drm/Kbuild" "$dest/"
# Include vendor declarations after pr_fmt in the two affected units.
cd "$dest/msm/sde"
cp "$dp/include/linux/"{soc/qcom/llcc-qcom.h,firmware/qcom/qcom_scm.h} .
sed -i '/^#define pr_fmt/a #include "llcc-qcom.h"' sde_core_perf.c sde_kms.c
sed -i '/^#define pr_fmt/a #include "qcom_scm.h"' sde_kms.c
# DMA_BIT_MASK(64) expands to ~0ULL but its unused branch shifts by 64.
sed -i 's/(u64)DMA_BIT_MASK(64)/~0ULL/' sde_kms.c
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    M="$dest" DPDIR="$dp" QOBJ="$obj" DISP="$display" \
    KBUILD_EXTRA_SYMBOLS="$obj/providers/Module.symvers $obj/rproc/Module.symvers $obj/Module.symvers $obj/usb/Module.symvers $dp/Module.symvers $display/Module.symvers $perf/Module.symvers $power/Module.symvers" \
    -j"${JOBS:-8}" modules
