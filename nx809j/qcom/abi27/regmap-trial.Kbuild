# Compile-only stock debug variant. Never enable or load this automatically.
obj-m += qti-regmap-debugfs.o
qti-regmap-debugfs-y := drivers/base/regmap/qti-regmap-debugfs.o
ccflags-y += -I$(src)/include -I$(srctree) -DCONFIG_REGMAP_QTI_DEBUGFS_MODULE=1 -DCONFIG_REGMAP_QTI_DEBUGFS_ALLOW_WRITE=1
