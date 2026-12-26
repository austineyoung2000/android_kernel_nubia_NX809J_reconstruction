# SPDX-License-Identifier: GPL-2.0-only
ccflags-y += -I$(src)/include -I$(src)/mmrm/driver/src -DCONFIG_MSM_MMRM=1
msm-mmrm-y := mmrm/driver/src/msm_mmrm.o mmrm/driver/src/mmrm_internal.o \
    mmrm/driver/src/mmrm_res_parse.o mmrm/driver/src/mmrm_debug.o \
    mmrm/driver/src/mmrm_clk_rsrc_mgr_sw.o mmrm/driver/src/mmrm_clk_rsrc_mgr.o

obj-m += msm-mmrm.o synx-driver.o ipclite.o
synx-driver-y := synx/msm/synx/synx.o synx/msm/synx/synx_global.o \
    synx/msm/synx/synx_util.o synx/msm/synx/synx_debugfs.o \
    synx/msm/synx/synx_debugfs_util.o synx/msm/synx/synx_compat.o \
    synx/msm/synx/synx_test_ioctl.o
ipclite-y := synx/msm/synx/ipclite.o
ccflags-y += -I$(src)/synx/include/uapi/synx/media -I$(src)/synx/msm/synx \
    -I$(src)/fence/include -I$(src)/fence/include/uapi -DCONFIG_QTI_HW_FENCE=1 \
    -DCONFIG_EXTENSIBLE_GLCOREDATA=1 -DTARGET_SYNX_ENABLE=1
CFLAGS_synx/msm/synx/synx.o += -include linux/of.h
CFLAGS_synx/msm/synx/synx.o += -DCONFIG_QCOM_RPROC_COMMON_MODULE=1
obj-m += msm_hw_fence.o
msm_hw_fence-y := fence/src/hw_fence_drv_debug.o fence/src/hw_fence_drv_ipc.o \
  fence/src/hw_fence_drv_priv.o fence/src/hw_fence_drv_utils.o fence/src/msm_hw_fence.o \
  fence/src/msm_hw_fence_synx_translation.o fence/src/hw_fence_drv_interop.o
msm_hw_fence-$(CONFIG_DEBUG_FS) += fence/src/hw_fence_ioctl.o
ccflags-y += -I$(src)/fence/include -I$(src)/synx/msm/synx -I$(src)/synx/include/uapi/synx/media \
  -DCONFIG_QTI_HW_FENCE=1 -DCONFIG_QTI_HW_FENCE_USE_SYNX=1 \
  -DCONFIG_QTI_ENABLE_HW_FENCE_DEFAULT=1 -DCONFIG_QCOM_RPROC_COMMON_MODULE=1
ccflags-y += -DCONFIG_GH_DBL_MODULE=1 -DCONFIG_GH_RM_DRV_MODULE=1 -DCONFIG_QCOM_SCM_MODULE=1
sync_fence-y := sync_fence/src/qcom_sync_file.o
msm_ext_display-y := msm_ext_display/src/msm_ext_display.o
msm_hfi_core-y := $(addprefix hfi_core/src/,hfi_transport/hfi_queue.o hfi_transport/hfi_ipc.o hfi_transport/hfi_smmu.o hfi_transport/hfi_swi.o hfi_transport/hfi_queue_controller.o hfi_transport/hfi_if_abstraction.o hfi_base/hfi_core.o hfi_dbg_packet.o hfi_core_debug.o hfi_core_probe.o)
CFLAGS_hfi_core/src/hfi_transport/hfi_smmu.o += -include $(src)/include/linux/remoteproc/qcom_rproc.h
obj-m += sync_fence.o msm_ext_display.o msm_hfi_core.o
ccflags-y += -I$(src)/include/uapi -I$(src)/sync_fence/include -I$(src)/msm_ext_display/include -I$(src)/hfi_core/inc -DCONFIG_QCOM_SPEC_SYNC=1 -DCONFIG_MSM_EXT_DISPLAY=1 -DCONFIG_QTI_HFI_CORE=1
