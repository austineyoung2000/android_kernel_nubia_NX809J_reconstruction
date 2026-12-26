# SPDX-License-Identifier: GPL-2.0-only
obj-m += coresight.o qmi_helpers.o qcom_pdr_msg.o pdr_interface.o qti_pmic_glink.o qcom_aoss.o qcom_iommu_util.o rproc_qcom_common.o
ccflags-y += -I$(src) -I$(src)/include -I$(src)/include/uapi -I$(srctree) -I$(src)/drivers/soc/qcom
ccflags-y += -DCONFIG_CORESIGHT_MODULE=1 -DCONFIG_IPC_LOGGING_MODULE=1 -DCONFIG_QCOM_QMI_HELPERS_MODULE=1 -DCONFIG_QCOM_PDR_HELPERS_MODULE=1 -DCONFIG_QCOM_PDR_MSG_MODULE=1 -DCONFIG_PDR_INDICATION_NOTIF_TIMEOUT=9000 -DCONFIG_QCOM_PANIC_ON_PDR_NOTIF_TIMEOUT=1
ccflags-y += -DCONFIG_QCOM_RPROC_COMMON_MODULE=1 -DCONFIG_RPROC_SSR_NOTIF_TIMEOUT=10000 -DCONFIG_RPMSG_QCOM_GLINK_MODULE=1 -DCONFIG_RPMSG_QCOM_GLINK_SMEM_MODULE=1 -DCONFIG_RPMSG_QCOM_SMD_MODULE=1 -DCONFIG_QTI_PMIC_GLINK_MODULE=1
ccflags-y += -DCONFIG_QCOM_AOSS_QMP_MODULE=1 -DCONFIG_QCOM_SCM_MODULE=1
coresight-y := $(addprefix drivers/hwtracing/coresight/coresight-,cfg-afdo.o cfg-preload.o config.o core.o etm-perf.o platform.o syscfg-configfs.o syscfg.o sysfs.o trace-id.o)
$(foreach file,$(coresight-y),$(eval CFLAGS_$(file) += -include $(src)/include/linux/coresight.h))
qmi_helpers-y := drivers/soc/qcom/qmi_encdec.o drivers/soc/qcom/qmi_interface.o
qcom_pdr_msg-y := drivers/soc/qcom/qcom_pdr_msg.o
pdr_interface-y := drivers/soc/qcom/pdr_interface.o
qti_pmic_glink-y := drivers/soc/qcom/qti_pmic_glink.o
qcom_aoss-y := drivers/soc/qcom/qcom_aoss.o
qcom_iommu_util-y := $(addprefix drivers/iommu/,qcom-iommu-util.o qcom-dma-iommu-generic.o io-pgtable-fast.o dma-mapping-fast.o qcom-io-pgtable-arm.o qcom-io-pgtable-alloc.o)
iommu_flags := -DCONFIG_QCOM_IOMMU_UTIL_MODULE=1 -DCONFIG_IOMMU_IO_PGTABLE_FAST=1 -DCONFIG_ARM_SMMU_MODULE=1 -DCONFIG_ARM_SMMU_QCOM_MODULE=1 -DCONFIG_ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT=1
$(foreach file,$(qcom_iommu_util-y),$(eval CFLAGS_$(file) += $(iommu_flags)))
rproc_qcom_common-y := drivers/remoteproc/qcom_common.o drivers/remoteproc/qcom_tracepoints.o
$(foreach file,$(rproc_qcom_common-y),$(eval CFLAGS_$(file) += -include $(src)/include/linux/remoteproc/qcom_rproc.h -include $(src)/include/linux/rpmsg/qcom_glink.h))
NOSTDINC_FLAGS += -I$(src)/overlay
