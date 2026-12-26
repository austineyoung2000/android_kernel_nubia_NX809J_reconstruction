# SPDX-License-Identifier: GPL-2.0-only
ccflags-y += -I$(srctree) -I$(src)/include -I$(src)/include/uapi -I$(src)/arch/arm64/include -include $(src)/nx-canoe-options.h
obj-m += msm_gpi.o i2c-msm-geni.o i3c-master-msm-geni.o spi-msm-geni.o msm_geni_serial.o
msm_gpi-y := drivers/dma/qcom/msm_gpi.o
i2c-msm-geni-y := drivers/i2c/busses/i2c-msm-geni.o
i3c-master-msm-geni-y := drivers/i3c/master/i3c-master-msm-geni.o
spi-msm-geni-y := drivers/spi/spi-msm-geni.o
msm_geni_serial-y := drivers/tty/serial/msm_geni_serial.o
CFLAGS_drivers/i2c/busses/i2c-msm-geni.o += -I$(src)/drivers/i2c/busses
CFLAGS_drivers/i3c/master/i3c-master-msm-geni.o += -I$(src)/drivers/i3c/master
CFLAGS_drivers/spi/spi-msm-geni.o += -I$(src)/drivers/spi
CFLAGS_drivers/tty/serial/msm_geni_serial.o += -I$(src)/drivers/tty/serial
