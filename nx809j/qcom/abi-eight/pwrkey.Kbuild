# SPDX-License-Identifier: GPL-2.0-only
ccflags-y += -I$(srctree) -I$(src)/include -I$(src)/include/uapi -I$(src)/arch/arm64/include
ccflags-y += -include $(src)/nx-canoe-options.h
obj-m += pm8941-pwrkey.o
pm8941-pwrkey-y := drivers/input/misc/pm8941-pwrkey.o
