#!/usr/bin/env bash
# Additional display and GPU dependencies. Build only, never load.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
obj=$(realpath "${1:?Pass the NX_PROVIDERS output directory}")
test -s "$obj/providers/Module.symvers"
test -s "$obj/Module.symvers"
src=${NX_PROVIDER_REPO:-$out/qcom-cache/providers.git}
rev=d0285f465f51504f74cdda503ceb405bbb389b95
dest=$(mktemp -d "$out/display.XXXXXXXX")
echo "Display dependencies: $dest"
git -C "$src" archive "$rev" drivers/gpu/drm/display drivers/hwtracing/coresight include \
    drivers/soc/qcom/{panel_event_notifier.c,qcom_va_minidump.c,elf.h,llcc-qcom.c} \
    kernel/msm_sysstats.c drivers/devfreq drivers/iommu | tar -x -C "$dest"
cp -R "$root/vendor/qcom/opensource/mm-drivers/"{sync_fence,msm_ext_display,hfi_core} "$dest/"
cp "$here/display/"{Kbuild,ifas_inner.c} "$dest/"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    M="$dest" KBUILD_EXTRA_SYMBOLS="$obj/providers/Module.symvers" -j"${JOBS:-8}" modules
