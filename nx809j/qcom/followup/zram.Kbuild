ccflags-y += -I$(srctree) -I$(src)/include -I$(srctree)/mm
ccflags-y += -include linux/atomic.h -include $(src)/include/linux/zsmalloc.h
ccflags-y += -DCONFIG_ZRAM_WRITEBACK=1 -DCONFIG_QTI_PAGE_COMPRESSION_ENGINE_MODULE=1
obj-m += zram.o
zram-y := drivers/block/zram/zcomp.o drivers/block/zram/zram_drv.o
obj-m += zsmalloc.o
zsmalloc-y := mm/zsmalloc.o
