#!/usr/bin/env bash
# Rebuild the 94 candidates from the prior audited workspace and source caches.
set -euo pipefail
recipe="$(cd "$(dirname "$0")" && pwd)"
base="$PWD"
test ! -e recovery94
sha256sum -c "$recipe/common-kernel.sha256"
mkdir recovery94
cp -a remaining-plan-v3/platform recovery94/platform
find recovery94/platform -type f \( -name '*.o' -o -name '*.ko' -o -name '*.mod' -o -name '*.mod.c' -o -name '*.cmd' -o -name 'Module.symvers' -o -name 'modules.order' \) -delete
python "$recipe/stage.py"
cmp recovery94/source-map.tsv "$recipe/source-map.tsv"
patch --batch --fuzz=0 -d recovery94/platform -p1 < "$recipe/platform-headers.patch"
cp "$recipe/platform.Kbuild" recovery94/platform/Kbuild
build=(make -C kernel/kernel_platform/common O="$base/out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 -j"${JOBS:-9}")
providers="$base/recovery94/providers.symvers"
"${build[@]}" M="$base/recovery94/platform" KBUILD_EXTRA_SYMBOLS="$providers" modules
providers="$providers $base/recovery94/platform/Module.symvers"
mkdir -p recovery94/{external,secure,fan,drm}
p="$base/recovery94/external"
m="$base/out/qcom-cache/modules.git"
mkdir -p "$p"/{synx,mmrm,fence}
git -C "$m" archive 'f2ecb6a09ea56bd8ec9a0bfd2e97f45e200ab322:qcom/opensource/mmrm-driver' driver/src | tar -x -C "$p/mmrm"
git -C "$m" archive ffb4a77170e0e688f1c898513badd0e573789233 msm/synx include | tar -x -C "$p/synx"
for rev in 4ae88ddf096a9c2a96cf03a2a067dec2dacd057e 684f813c7771f4a3e4c31b4ad345ec91be9a41ea; do
 git -C "$m" diff --no-ext-diff --no-textconv "$rev^" "$rev" -- msm/synx | git -C "$p/synx" apply --no-index
done
cp -R kernel/vendor/qcom/opensource/mm-drivers/hw_fence/{include,src} "$p/fence/"
cp -R recovery94/platform/include "$p/"
cp -R kernel/vendor/qcom/opensource/mm-drivers/{sync_fence,msm_ext_display,hfi_core} "$p/"
cp "$recipe/external.Kbuild" "$p/Kbuild"
cp -R recovery94/platform/include recovery94/secure/
cp -R kernel/vendor/qcom/opensource/securemsm-kernel recovery94/secure/secure
cp "$recipe/secure.Kbuild" recovery94/secure/Kbuild
cp kernel/nx809j/qcom/fan/{soc_fan.c,profile.h} recovery94/fan/
python kernel/nx809j/qcom/fan/fan_profile.py stock/soc_fan.ko > recovery94/fan/selected.h
echo 'obj-m += soc_fan.o' > recovery94/fan/Kbuild
cp -R kernel/vendor/qcom/opensource/display-drivers/. recovery94/drm/
cp kernel/nx809j/qcom/drm/Kbuild recovery94/drm/
cp recovery94/platform/include/linux/{soc/qcom/llcc-qcom.h,firmware/qcom/qcom_scm.h} recovery94/drm/msm/sde/
sed -i '/^#define pr_fmt/a #include "llcc-qcom.h"' recovery94/drm/msm/sde/{sde_core_perf.c,sde_kms.c}
sed -i '/^#define pr_fmt/a #include "qcom_scm.h"' recovery94/drm/msm/sde/sde_kms.c
sed -i 's/(u64)DMA_BIT_MASK(64)/~0ULL/' recovery94/drm/msm/sde/sde_kms.c
# Verifies all external staged C and H inputs before compiling; path names are workspace-relative.
inventory="$(find recovery94/{external,secure,fan,drm} -type f \( -name '*.c' -o -name '*.h' \) ! -name '*.mod.c' -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1)"
test "$inventory" = "$(cat "$recipe/external-input-inventory.sha256")"
for stage in external secure fan; do
 "${build[@]}" M="$base/recovery94/$stage" KBUILD_EXTRA_SYMBOLS="$providers" modules
done
"${build[@]}" M="$base/recovery94/drm" DPDIR="$base/recovery94/platform" QOBJ="$base/recovery94/external" DISP="$base/recovery94/external" KBUILD_EXTRA_SYMBOLS="$providers $base/recovery94/external/Module.symvers $base/recovery94/secure/Module.symvers" modules
python "$recipe/compare.py"
