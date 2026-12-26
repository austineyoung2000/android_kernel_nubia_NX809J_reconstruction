#!/usr/bin/env bash
# Experimental link only. WALT differs from the pinned reference.
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
obj=$(realpath "${1:?Provide the NX_PROVIDERS build directory}")
test -s "$obj/providers/Module.symvers"
test -s "$obj/Module.symvers"
display=$(realpath "${2:?Pass the display.sh output directory}")
test -s "$display/Module.symvers"
src=${NX_PROVIDER_REPO:-$out/qcom-cache/providers.git}
rev=d0285f465f51504f74cdda503ceb405bbb389b95
perf=$(mktemp -d "$out/perf.XXXXXXXX")
echo "Performance: $perf"
echo "Experimental WALT differs from the reference. Do not load." >&2
git -C "$src" archive "$rev" kernel/sched/walt drivers/soc/qcom/{dcvs,socinfo.c,msm_performance.c} \
    drivers/perf/qcom_llcc_pmu.c include | tar -x -C "$perf"
cp "$root/nx809j/qcom/perf/Kbuild" "$perf/"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    M="$perf" KBUILD_EXTRA_SYMBOLS="$obj/providers/Module.symvers" -j"${JOBS:-8}" modules
dir=$(mktemp -d "$out/kgsl.XXXXXXXX")
echo "GPU: $dir"
cp -R "$root/vendor/qcom/opensource/graphics-kernel/." "$dir/"
cd "$dir"
# Select vendor declarations for the vendor SMMU and CoreSight interfaces.
for h in coresight.h adreno-smmu-priv.h; do
    cp "$obj/providers/include/linux/$h" "platform-$h"
done
sed -i 's@<linux/adreno-smmu-priv.h>@"platform-adreno-smmu-priv.h"@' kgsl_iommu.h
sed -i 's@<linux/coresight.h>@"platform-coresight.h"@' adreno_coresight.h
cat >gki.h <<'END'
#define CONFIG_QCOM_KGSL_MODULE 1
#define CONFIG_QCOM_KGSL_CORESIGHT 1
#define CONFIG_ARM_SMMU_MODULE 1
#define CONFIG_QCOM_RPROC_COMMON_MODULE 1
#define CONFIG_QCOM_SCM_MODULE 1
#define CONFIG_QCOM_MINIDUMP_MODULE 1
#define CONFIG_QCOM_VA_MINIDUMP_MODULE 1
#define CONFIG_QCOM_SECURE_BUFFER_MODULE 1
#define CONFIG_QCOM_MEM_BUF_DEV_MODULE 1
#define CONFIG_ARM_SMMU_QCOM_MODULE 1
#define CONFIG_ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT 1
#define CONFIG_QCOM_IOMMU_UTIL_MODULE 1
#define CONFIG_IOMMU_IO_PGTABLE_FAST 1
#define CONFIG_QCOM_LLCC_MODULE 1
#define CONFIG_CORESIGHT_MODULE 1
#define CONFIG_MSM_SYSSTATS_MODULE 1
#define CONFIG_MSM_PERFORMANCE_MODULE 1
#define CONFIG_DEVFREQ_GOV_QCOM_ADRENO_TZ_MODULE 1
#define CONFIG_DEVFREQ_GOV_QCOM_ADRENO_RO_MODULE 1
#define CONFIG_DEVFREQ_GOV_QCOM_GPUBW_MON_MODULE 1
END
awk -F= '/^CONFIG_/ && $2!="m" && $2!="n" {print "#define",$1,$2=="y"?1:$2}' config/canoe_perf_gpuconf >>gki.h
cat >>Kbuild <<'END'
# Canoe builds both governors separately in kgsl_defs.bzl.
msm_kgsl-y := $(filter-out governor_msm_adreno_tz.o governor_gpubw_mon.o,$(msm_kgsl-y))
ccflags-y += -include $(src)/gki.h -I$(QOBJ)/providers/include -I$(QOBJ)/providers/include/uapi
ccflags-y += -I$(QOBJ)/synx/include -I$(QOBJ)/synx/include/uapi -I$(QOBJ)/synx/msm/synx
ccflags-y += -I$(QOBJ)/synx/include/uapi/synx/media -I$(QOBJ)/fence/include -I$(QOBJ)/fence/include/uapi
CFLAGS_kgsl_util.o += -include $(QOBJ)/providers/include/linux/firmware/qcom/qcom_scm.h
CFLAGS_kgsl_iommu.o += -include $(QOBJ)/providers/include/linux/firmware/qcom/qcom_scm.h
CFLAGS_adreno_sysfs.o += -include $(QOBJ)/providers/include/linux/firmware/qcom/qcom_scm.h
END
kernel="$root/kernel_platform/common"
make -C "$kernel" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    M="$dir" QOBJ="$obj" KERNEL_SRC="$kernel" CONFIG_QCOM_KGSL=m CONFIG_ARM_SMMU=m \
    CONFIG_QCOM_KGSL_CORESIGHT=y CONFIG_QCOM_KGSL_PROCESS_RECLAIM=y CONFIG_QCOM_KGSL_USE_SHMEM=y \
    KBUILD_EXTRA_SYMBOLS="$obj/providers/Module.symvers $obj/Module.symvers $obj/rproc/Module.symvers $display/Module.symvers $perf/Module.symvers" \
    -j"${JOBS:-8}" modules
