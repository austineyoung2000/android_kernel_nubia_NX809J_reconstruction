# SPDX-License-Identifier: GPL-2.0-only
ccflags-y += -I$(srctree) -I$(src)/include -I$(src)/include/uapi -I$(src)/arch/arm64/include
ccflags-y += -include $(src)/nx-canoe-options.h
obj-m += smp2p_sleepstate.o
smp2p_sleepstate-y := drivers/soc/qcom/smp2p_sleepstate.o
obj-m += sysmon_subsystem_stats.o
sysmon_subsystem_stats-y := drivers/soc/qcom/sysmon_subsystem_stats.o
obj-m += msm_show_resume_irq.o
msm_show_resume_irq-y := drivers/soc/qcom/msm_show_resume_irq.o
