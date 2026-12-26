# SPDX-License-Identifier: GPL-2.0-only
obj-m += pinctrl-msm.o
obj-m += redriver.o
obj-m += qcom_scmi_client.o
obj-m += qcom_stats.o
obj-m += mdt_loader.o
obj-m += qcom_sysmon.o
obj-m += phy-qcom-ufs.o
pinctrl-msm-y := drivers/pinctrl/qcom/pinctrl-msm.o
redriver-y := drivers/usb/redriver/redriver.o
qcom_scmi_client-y := drivers/soc/qcom/dcvs/qcom_scmi_client.o
qcom_stats-y := drivers/soc/qcom/qcom_stats.o
mdt_loader-y := drivers/soc/qcom/mdt_loader.o
qcom_sysmon-y := drivers/remoteproc/qcom_sysmon.o
phy-qcom-ufs-y := drivers/phy/qualcomm/phy-qcom-ufs.o
ccflags-y += -I$(src)/include -I$(src) -I$(srctree) -I$(src)/drivers/soc/qcom -I$(src)/drivers/soc/qcom/dcvs -I$(src)/drivers/remoteproc
ccflags-y += -DCONFIG_PINCTRL_MSM_MODULE=1 -DCONFIG_USB_REDRIVER_MODULE=1 -DCONFIG_QTI_QCOM_SCMI_CLIENT_MODULE=1 -DCONFIG_QTI_SCMI_VENDOR_PROTOCOL_MODULE=1
ccflags-y += -DCONFIG_QCOM_STATS_MODULE=1 -DCONFIG_QCOM_SMEM_MODULE=1 -DCONFIG_QCOM_AOSS_QMP_MODULE=1 -DCONFIG_IPC_LOGGING_MODULE=1
ccflags-y += -DCONFIG_QCOM_MDT_LOADER_MODULE=1 -DCONFIG_QCOM_SCM_MODULE=1 -DCONFIG_QCOM_SYSMON_MODULE=1 -DCONFIG_QCOM_QMI_HELPERS_MODULE=1 -DCONFIG_QCOM_RPROC_COMMON_MODULE=1
ccflags-y += -DCONFIG_RPROC_SYSMON_NOTIF_TIMEOUT=10000 -DCONFIG_RPROC_SYSMON_SHUTDOWN_NOTIF_TIMEOUT=10000 -DCONFIG_PHY_QCOM_UFS_MODULE=1
CFLAGS_drivers/soc/qcom/mdt_loader.o += -include $(src)/include/linux/firmware/qcom/qcom_scm.h -include $(src)/include/linux/soc/qcom/mdt_loader.h
CFLAGS_drivers/remoteproc/qcom_sysmon.o += -include $(src)/include/linux/soc/qcom/qmi.h -include $(src)/include/linux/remoteproc/qcom_rproc.h -include $(src)/include/linux/rpmsg/qcom_glink.h
CFLAGS_drivers/soc/qcom/qcom_stats.o += -include linux/types.h -include $(src)/include/linux/soc/qcom/smem.h -include $(src)/include/soc/qcom/qcom_stats.h
