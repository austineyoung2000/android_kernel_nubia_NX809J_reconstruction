// SPDX-License-Identifier: GPL-2.0-only
/* KGSL owns these callbacks. The board interface holds only the pointers. */
#include <linux/module.h>

void (*kgsl_pwrctrl_set_max_level_fp)(u32 level);
void (*kgsl_pwrctrl_set_min_level_fp)(u32 level);
u32 (*kgsl_pwrctrl_get_max_level_fp)(void);
u32 (*kgsl_pwrctrl_get_min_level_fp)(void);
int (*kgsl_pwrctrl_get_loading_fp)(void);
int (*kgsl_gpu_num_freqs_fp)(void);

EXPORT_SYMBOL_GPL(kgsl_pwrctrl_set_max_level_fp);
EXPORT_SYMBOL_GPL(kgsl_pwrctrl_set_min_level_fp);
EXPORT_SYMBOL_GPL(kgsl_pwrctrl_get_max_level_fp);
EXPORT_SYMBOL_GPL(kgsl_pwrctrl_get_min_level_fp);
EXPORT_SYMBOL_GPL(kgsl_pwrctrl_get_loading_fp);
EXPORT_SYMBOL_GPL(kgsl_gpu_num_freqs_fp);

MODULE_DESCRIPTION("NX809J KGSL callback storage");
MODULE_LICENSE("GPL");
