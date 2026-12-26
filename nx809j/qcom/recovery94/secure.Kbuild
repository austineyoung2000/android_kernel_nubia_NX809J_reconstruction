hdcp_qseecom_dlkm-y := $(addprefix secure/hdcp/,hdcp_qseecom.o hdcp_main.o hdcp_smcinvoke.o)
ccflags-y += -I$(src)/include -I$(srctree) -I$(src)/drivers/soc/qcom -I$(src)/drivers/usb/dwc3 -I$(src)/drivers/firmware/qcom/si_core
ccflags-y += -I$(src)/secure -I$(src)/secure/include -I$(src)/secure/linux -I$(src)/secure/include/linux -I$(src)/secure/include/uapi -I$(src)/secure/smcinvoke/si_core_xts -I$(src)/include/uapi
ccflags-y += -DCONFIG_QTI_ALTMODE_GLINK_MODULE=1 -DCONFIG_QTI_PMIC_GLINK_MODULE=1 -DCONFIG_IPC_LOGGING_MODULE=1 -DCONFIG_QCOM_RPROC_COMMON_MODULE=1
ccflags-y += -DCONFIG_QCOM_PDR_HELPERS_MODULE=1 -DCONFIG_QCOM_PDR_MSG_MODULE=1 -DCONFIG_QCOM_QMI_HELPERS_MODULE=1 -DCONFIG_PDR_INDICATION_NOTIF_TIMEOUT=9000 -DCONFIG_QCOM_PANIC_ON_PDR_NOTIF_TIMEOUT=1
ccflags-y += -DCONFIG_PINCTRL_MSM_MODULE=1 -DCONFIG_SPMI_MSM_PMIC_ARB_MODULE=1 -DCONFIG_USB_DWC3_MSM_MODULE=1 -DCONFIG_USB_REDRIVER_MODULE=1 -DCONFIG_USB_REPEATER_MODULE=1 -DCONFIG_REGMAP_QTI_DEBUGFS_MODULE=1 -DCONFIG_QCOM_WCD_USBSS_I2C_MODULE=1
ccflags-y += -DCONFIG_QSEECOM_PROXY_MODULE=1 -DCONFIG_QCOM_SI_CORE_MODULE=1 -DCONFIG_QCOM_SI_CORE_ADCI=1 -DCONFIG_QCOM_SI_CORE_WQ=1 -DCONFIG_QCOM_SI_CORE_MEM_OBJECT_MODULE=1 -DCONFIG_QCOM_SCM_MODULE=1 -DCONFIG_QTEE_SHM_BRIDGE=1 -DCONFIG_QCOM_MEM_BUF_DEV_MODULE=1 -DCONFIG_HDCP_QSEECOM=1
obj-m += hdcp_qseecom_dlkm.o
$(foreach file,$(hdcp_qseecom_dlkm-y),$(eval CFLAGS_$(file) += -DCONFIG_QSEECOM_COMPAT=1))
