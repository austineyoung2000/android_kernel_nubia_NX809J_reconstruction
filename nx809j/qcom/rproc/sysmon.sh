#!/usr/bin/env bash
# Isolated source comparison. Requires the previously built QMI and remoteproc providers.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
objects=$(realpath "${1:?Pass the platform objects directory}")
transport=$(realpath "${2:?Pass the transport output directory}")
power=$(realpath "${3:?Pass the power provider stage}")
repo=${NX_SYSMON_REPO:-$out/qcom-cache/sysmon.git}
rev=4012e6925ca71bc6de5897c94d2dd68eb31c5553
if [[ -z ${NX_SYSMON_REPO:-} ]] && ! git -C "$repo" cat-file -e "$rev^{commit}" 2>/dev/null; then
    mkdir -p "$out/qcom-cache"
    git init -q --bare "$repo"
    git -C "$repo" fetch --no-tags --depth=1 https://github.com/LineageOS/android_kernel_qcom_sm8850.git "$rev"
fi
zlog=$(realpath "${4:?Pass the built ZLOG directory}")
dest=$(mktemp -d "${NX_SYSMON_TMP:-$out}/sysmon.XXXXXXXX")
echo "Isolated SYSMON comparison: $dest"
git -C "$repo" archive "$rev" drivers/remoteproc/{qcom_sysmon.c,qcom_common.h,qcom_q6v5.c,qcom_q6v5.h,qcom_q6v5_pas.c} \
    drivers/soc/qcom/{microdump_collector,sysmon_subsystem_stats}.c \
    include/linux/soc/qcom/sysmon_subsystem_stats.h include/uapi/misc/sysmon_subsystem_stats_ioctl.h \
    drivers/remoteproc/qcom_pil_info.{c,h} drivers/soc/qcom/qcom_ramdump.c include/soc/qcom/qcom_ramdump.h \
    include/trace/events/rproc_qcom.h include/linux/{remoteproc/qcom_rproc.h,rpmsg/qcom_glink.h} | tar -x -C "$dest"
patch -d "$dest" -p1 --fuzz=0 <"$here/q6.patch"
patch -d "$dest" -p1 --fuzz=0 <"$here/stats.patch"
cp "$here/diagnostics.h" "$dest/drivers/remoteproc/"
cat >"$dest/Kbuild" <<'KBUILD'
obj-m += qcom_sysmon.o qcom_q6v5.o
obj-m += qcom_pil_info.o qcom_ramdump.o
qcom_pil_info-y := drivers/remoteproc/qcom_pil_info.o
qcom_ramdump-y := drivers/soc/qcom/qcom_ramdump.o
CFLAGS_drivers/soc/qcom/qcom_ramdump.o += -DCONFIG_QCOM_RAMDUMP_MODULE=1
qcom_q6v5-y := drivers/remoteproc/qcom_q6v5.o
CFLAGS_drivers/remoteproc/qcom_q6v5.o += -I$(ZLOG) -DCONFIG_VENDOR_ZTE_LOG_EXCEPTION=1 -DCONFIG_QCOM_AOSS_QMP_MODULE=1 -DCONFIG_QCOM_SMEM_MODULE=1
qcom_sysmon-y := drivers/remoteproc/qcom_sysmon.o
ccflags-y += -DCONFIG_QCOM_SYSMON_MODULE=1 -DCONFIG_QCOM_QMI_HELPERS_MODULE=1
ccflags-y += -DCONFIG_RPROC_SYSMON_NOTIF_TIMEOUT=10000 -DCONFIG_RPROC_SYSMON_SHUTDOWN_NOTIF_TIMEOUT=10000
ccflags-y += -I$(TRANSPORT)/include
# Keep remoteproc declarations out of the ramdump DWARF type graph.
rproc_headers := -include $(TRANSPORT)/include/linux/soc/qcom/qmi.h
rproc_headers += -include $(src)/include/linux/remoteproc/qcom_rproc.h -include $(src)/include/linux/rpmsg/qcom_glink.h
CFLAGS_drivers/remoteproc/qcom_sysmon.o += $(rproc_headers)
CFLAGS_drivers/remoteproc/qcom_q6v5.o += $(rproc_headers) -include $(TRANSPORT)/include/linux/soc/qcom/smem.h
obj-m += microdump_collector.o sysmon_subsystem_stats.o
microdump_collector-y := drivers/soc/qcom/microdump_collector.o
sysmon_subsystem_stats-y := drivers/soc/qcom/sysmon_subsystem_stats.o
smem_flags := -DCONFIG_QCOM_SMEM_MODULE=1 -include linux/types.h -include $(TRANSPORT)/include/linux/soc/qcom/smem.h
CFLAGS_drivers/soc/qcom/microdump_collector.o += $(smem_flags) -DCONFIG_QCOM_RAMDUMP_MODULE=1 -include $(src)/include/linux/remoteproc/qcom_rproc.h
CFLAGS_drivers/soc/qcom/sysmon_subsystem_stats.o += $(smem_flags)
obj-m += qcom_q6v5_pas.o
qcom_q6v5_pas-y := drivers/remoteproc/qcom_q6v5_pas.o
CFLAGS_drivers/remoteproc/qcom_q6v5_pas.o += $(rproc_headers) -DCONFIG_QCOM_RAMDUMP_MODULE=1 -DCONFIG_QCOM_MDT_LOADER_MODULE=1 -DCONFIG_QCOM_SECURE_BUFFER_MODULE=1 -DCONFIG_QCOM_SCM_MODULE=1 -DCONFIG_QCOM_AOSS_QMP_MODULE=1 -DCONFIG_QCOM_SMEM_MODULE=1 -include $(TRANSPORT)/include/linux/soc/qcom/smem.h -include $(TRANSPORT)/include/linux/firmware/qcom/qcom_scm.h -include $(TRANSPORT)/include/linux/soc/qcom/mdt_loader.h
KBUILD
grep '^ccflags-y' "$here/Kbuild" | grep -v -- "-include" >>"$dest/Kbuild"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    M="$dest" ZLOG="$zlog" TRANSPORT="$transport" -j"${JOBS:-4}" \
    KBUILD_EXTRA_SYMBOLS="$zlog/Module.symvers $objects/rproc/Module.symvers $transport/Module.symvers $power/Module.symvers $objects/providers/Module.symvers" modules
