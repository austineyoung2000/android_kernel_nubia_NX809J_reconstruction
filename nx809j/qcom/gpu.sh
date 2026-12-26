#!/usr/bin/env bash
# Experimental link only. WALT differs from the pinned reference.
set -euo pipefail
start=$PWD
root=$(cd "$(dirname "$0")/../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
obj=$(realpath "${1:?Provide the NX_PROVIDERS build directory}")
test -s "$obj/providers/Module.symvers"
test -s "$obj/Module.symvers"
display=$(realpath "${2:?Pass the display.sh output directory}")
test -s "$display/Module.symvers"
src=${NX_PROVIDER_REPO:-$out/qcom-cache/providers.git}
rev=d0285f465f51504f74cdda503ceb405bbb389b95
power=$(mktemp -d "$out/power.XXXXXXXX")
echo "Power: $power"
git -C "$src" archive "$rev" drivers/soc/qcom include | tar -x -C "$power"
echo "Stock ADSP PAS initialization failure after retry triggers panic. Link test only." >&2
git -C "$power" apply --no-index "$root/nx809j/qcom/power/mdt-adsp.patch"
mkdir "$power/overlay"
(cd "$power/include" && cp --parents dt-bindings/soc/qcom,rpmh-rsc.h soc/qcom/{cmd-db,rpmh}.h linux/soc/qcom/mdt_loader.h ../overlay/)
cp "$root/nx809j/qcom/power/Kbuild" "$power/"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    M="$power" KBUILD_EXTRA_SYMBOLS="$obj/providers/Module.symvers" -j"${JOBS:-8}" modules
perf=$(mktemp -d "$out/perf.XXXXXXXX")
echo "Performance: $perf"
echo "Experimental WALT differs from the reference. Do not load." >&2
walt=${NX_WALT_REPO:-$out/qcom-cache/walt.git}
wrev=425660c4af5603a8f96844836b6355dc1aef1bc1
if [[ -z ${NX_WALT_REPO:-} ]] && ! git -C "$walt" cat-file -e "$wrev^{commit}" 2>/dev/null; then
    git init --bare -q "$walt"
    git -C "$walt" fetch --no-tags --depth=1 https://github.com/LineageOS/android_kernel_qcom_sm8850.git "$wrev"
fi
git -C "$walt" archive "$wrev" kernel/sched/walt drivers/soc/qcom/{dcvs,socinfo.c,msm_performance.c} \
    drivers/perf/qcom_llcc_pmu.c include | tar -x -C "$perf"
cp "$root/nx809j/qcom/perf/"{nbia_demand,nbia_controls,nbia_sysfs,nbia_tasks,nbia_rules,safg,safg_math}.h "$perf/kernel/sched/walt/"
git -C "$perf" apply --no-index "$root/nx809j/qcom/perf/nbia.patch"
git -C "$perf" apply --no-index "$root/nx809j/qcom/perf/safg.patch"
# Restore Canoe placement and accounting without changing kernel SCX support.
git -C "$src" archive "$rev" kernel/sched/walt/pipeline.c | tar -x -C "$perf"
git -C "$perf" apply --no-index "$root/nx809j/qcom/perf/placement.patch"
git -C "$perf" apply --no-index "$root/nx809j/qcom/perf/walt-hooks.patch"
cp "$root/nx809j/qcom/perf/Kbuild" "$perf/"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    M="$perf" KBUILD_EXTRA_SYMBOLS="$obj/providers/Module.symvers" -j"${JOBS:-8}" modules
dir=$(mktemp -d "$out/kgsl.XXXXXXXX")
echo "GPU: $dir"
cp -R "$root/vendor/qcom/opensource/graphics-kernel/." "$dir/"
# Select vendor declarations for the vendor SMMU and CoreSight interfaces.
cd "$dir"
for h in coresight.h adreno-smmu-priv.h; do
    cp "$obj/providers/include/linux/$h" "platform-$h"
done
sed -i 's@<linux/adreno-smmu-priv.h>@"platform-adreno-smmu-priv.h"@' kgsl_iommu.h
sed -i 's@<linux/coresight.h>@"platform-coresight.h"@' adreno_coresight.h
cat >gki.h <<'END'
#define CONFIG_QCOM_KGSL_MODULE 1
#define CONFIG_QCOM_COMMAND_DB_MODULE 1
#define CONFIG_QCOM_SOCINFO_MODULE 1
#define CONFIG_QCOM_AOSS_QMP_MODULE 1
#define CONFIG_QCOM_MDT_LOADER_MODULE 1
#define CONFIG_QCOM_DCVS_MODULE 1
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
    KBUILD_EXTRA_SYMBOLS="$obj/providers/Module.symvers $obj/Module.symvers $obj/rproc/Module.symvers $display/Module.symvers $perf/Module.symvers $power/Module.symvers" \
    -j"${JOBS:-8}" modules

# modpost alone cannot detect code paths lost to configuration fallbacks.
imports=$(llvm-nm -u "$dir/msm_kgsl.ko" | awk '{print $NF}')
for symbol in qcom_mdt_load qcom_scm_pas_auth_and_reset cmd_db_read_addr \
              qcom_dcvs_update_votes qmp_send socinfo_get_feature_code; do
    grep -Fxq "$symbol" <<<"$imports" || { echo "Missing KGSL import $symbol" >&2; exit 1; }
done
cd "$start"
if [[ -n ${NX_DEVICE_KGSL:-} ]]; then
    python3 "$root/nx809j/check-graphics.py" "${NX_REFERENCES:?Set NX_REFERENCES}" "$display" \
        --gpu "$dir" --device-kgsl "$NX_DEVICE_KGSL"
fi
