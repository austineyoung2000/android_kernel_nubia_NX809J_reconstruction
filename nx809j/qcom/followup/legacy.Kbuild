obj-m += kmparam.o
kmparam-y := drivers/vendor/soc/qcom/kmparam/kmparam.o
obj-m += pm_debug.o
pm_debug-y := drivers/vendor/soc/qcom/pmlog/pm_debugging.o drivers/vendor/soc/qcom/pmlog/pm_subsystems_sleep.o
obj-m += st54jnfc.o
st54jnfc-y := drivers/nfc/st54j/st21nfc.o
obj-m += st54jese.o
st54jese-y := drivers/nfc/st54j/st54spi.o
ccflags-y += -I$(src)/../restored-panel/include -I$(srctree)
ccflags-y += -DCONFIG_QCOM_SOCINFO_MODULE=1 -DCONFIG_QCOM_SMEM_MODULE=1
ccflags-y += -DCONFIG_VENDOR_PMLOG_PLATFORM=8850
