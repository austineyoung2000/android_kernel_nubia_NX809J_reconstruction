obj-m += qcom_q6v5.o
qcom_q6v5-y := drivers/remoteproc/qcom_q6v5.o
ccflags-y += -I$(src)/include -I$(BRIDGE)/include -I$(srctree)
ccflags-y += -DCONFIG_QCOM_SYSMON_MODULE=1 -DCONFIG_QCOM_QMI_HELPERS_MODULE=1 -DCONFIG_QCOM_RPROC_COMMON_MODULE=1
ccflags-y += -DCONFIG_RPROC_SYSMON_NOTIF_TIMEOUT=10000 -DCONFIG_RPROC_SYSMON_SHUTDOWN_NOTIF_TIMEOUT=10000
CFLAGS_drivers/remoteproc/qcom_q6v5.o += -DCONFIG_VENDOR_ZTE_LOG_EXCEPTION=1 -DCONFIG_QCOM_AOSS_QMP_MODULE=1 -DCONFIG_QCOM_SMEM_MODULE=1 -include $(BRIDGE)/include/linux/soc/qcom/qmi.h -include $(src)/include/linux/remoteproc/qcom_rproc.h -include $(src)/include/linux/rpmsg/qcom_glink.h -include $(BRIDGE)/include/linux/soc/qcom/smem.h
