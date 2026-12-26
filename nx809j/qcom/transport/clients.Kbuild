# SPDX-License-Identifier: GPL-2.0-only
obj-m += charger-ulog-glink.o pmic-glink-debug.o qti_battery_debug.o
obj-m += ucsi_qti_glink.o qti-glink-adc.o qti_battery_charger.o
charger-ulog-glink-y := drivers/soc/qcom/charger-ulog-glink.o
pmic-glink-debug-y := drivers/soc/qcom/pmic-glink-debug.o
qti_battery_debug-y := drivers/soc/qcom/qti_battery_debug.o
ucsi_qti_glink-y := drivers/usb/typec/ucsi/ucsi_qti_glink.o
qti-glink-adc-y := drivers/iio/adc/qti-glink-adc.o
qti_battery_charger-y := drivers/power/supply/qti_battery_charger.o
ccflags-y += -I$(TRANSPORT)/include -I$(srctree)
ccflags-y += -DCONFIG_QTI_PMIC_GLINK_MODULE=1 -DCONFIG_IPC_LOGGING_MODULE=1
ccflags-y += -DCONFIG_QTI_CHARGER_ULOG_GLINK_MODULE=1 -DCONFIG_QTI_PMIC_GLINK_DEBUG_MODULE=1
ccflags-y += -DCONFIG_QTI_BATTERY_GLINK_DEBUG_MODULE=1 -DCONFIG_UCSI_QTI_GLINK_MODULE=1
ccflags-y += -DCONFIG_QTI_GLINK_ADC_MODULE=1 -DCONFIG_QTI_BATTERY_CHARGER_MODULE=1
ccflags-y += -DCONFIG_QCOM_PANEL_EVENT_NOTIFIER_MODULE=1
