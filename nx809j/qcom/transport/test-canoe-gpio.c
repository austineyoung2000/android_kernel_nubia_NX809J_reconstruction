// SPDX-License-Identifier: GPL-2.0-only
/* Host stand-ins. No MMIO, debugfs mounts or live kernel calls. */
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct seq_file { char *buf; size_t count, size; };
struct gpio_chip { unsigned ngpio, base; };
struct soc { unsigned ngroups; };
struct dev { const char *of_node; };
struct msm_pinctrl { struct gpio_chip chip; struct soc *soc; struct dev *dev; };
struct dentry { int files; };
static struct dentry root;
static int allocated, fail_alloc, probes, syncs;
static void *alloc_buffer(size_t n)
{
	if (fail_alloc)
		return NULL;
	allocated++;
	return malloc(n);
}
#define kmalloc(n, flags) alloc_buffer(n)
#define kfree(p) do { if (p) allocated--; free(p); } while (0)
#define module_param(name, type, mode) _Static_assert(mode == 0664, "mask permissions")
#define READ_ONCE(x) (x)
#define EXPORT_SYMBOL(name)
#define DEFINE_MUTEX(name) int name
#define DEFINE_SPINLOCK(name) int name
#define spin_lock(p) do { assert(!*(p)); *(p) = 1; } while (0)
#define spin_unlock(p) do { assert(*(p)); *(p) = 0; } while (0)
#define spin_trylock(p) (!*(p) && (*(p) = 1))
#define mutex_lock spin_lock
#define mutex_unlock spin_unlock
#define DEFINE_SHOW_ATTRIBUTE(name)
#define of_device_is_compatible(node, name) (!strcmp(node, name))
#define register_trace_suspend_resume(fn, arg) (probes++, 0)
#define unregister_trace_suspend_resume(fn, arg) (--probes)
#define tracepoint_synchronize_unregister() (++syncs)
#define debugfs_create_dir(name, parent) (&root)
#define IS_ERR_OR_NULL(p) (!(p))
#define debugfs_create_file(name, mode, dir, data, ops) do { \
	assert(mode == 0444); (dir)->files++; } while (0)
#define debugfs_remove_recursive(dir) ((dir)->files = 0)
#define seq_has_overflowed(s) ((s)->count == (s)->size)

static void seq_write(struct seq_file *s, const char *p, size_t n)
{
	if (n >= s->size - s->count) {
		s->count = s->size;
		return;
	}
	memcpy(s->buf + s->count, p, n);
	s->count += n;
}
#define seq_puts(s, msg) seq_write(s, msg, strlen(msg))

static void msm_gpio_dbg_show_one(struct seq_file *s, void *unused,
				  struct gpio_chip *chip, unsigned i, unsigned gpio)
{
	assert(i < chip->ngpio && i >= 4 && (i < 36 || i > 43) && i != 74);
	assert(gpio == chip->base + i);
	seq_puts(s, "g");
}

#include "canoe-gpio.h"

int main(void)
{
	struct soc soc = { 80 };
	struct dev dev = { "qcom,other-tlmm" };
	struct msm_pinctrl ctl = { { 100, 200 }, &soc, &dev };
	char buf[256];
	struct seq_file s = { .buf = buf, .size = sizeof(buf) };

	canoe_debug_init(&ctl);
	assert(!probes && !root.files);
	dev.of_node = "qcom,canoe-tlmm";
	canoe_debug_init(&ctl);
	canoe_debug_init(&ctl);
	assert(probes == 1 && root.files == 2);
	canoe_live_show(&s, NULL);
	assert(s.count == 67);
	canoe_suspend(NULL, "machine_suspend", 1, true);
	assert(!allocated);
	gpio_debug_mask = 1;
	canoe_suspend(NULL, "machine_suspend", 0, true);
	canoe_suspend(NULL, "machine_suspend", 1, false);
	canoe_suspend(NULL, "other", 1, true);
	assert(!allocated);
	fail_alloc = 1;
	canoe_suspend(NULL, "machine_suspend", 1, true);
	assert(!allocated && !canoe_dump_lock);
	fail_alloc = 0;
	spin_lock(&canoe_dump_lock);
	canoe_suspend(NULL, "machine_suspend", 1, true);
	spin_unlock(&canoe_dump_lock);
	assert(!allocated);
	canoe_suspend(NULL, "machine_suspend", 1, true);
	assert(allocated == 1 && canoe_length == 67);
	s.count = 0;
	canoe_sleep_show(&s, NULL);
	assert(s.count == 67 && !memcmp(buf, canoe_buffer, s.count));
	ctl.chip.ngpio = 5;
	canoe_suspend(NULL, "machine_suspend", 1, true);
	assert(allocated == 1 && canoe_length == 1);
	ctl.chip.ngpio = soc.ngroups = 40000;
	canoe_suspend(NULL, "machine_suspend", 1, true);
	assert(!canoe_length);
	vendor_free_gpio_buffer();
	vendor_free_gpio_buffer();
	assert(!allocated && !canoe_buffer);
	canoe_suspend(NULL, "machine_suspend", 1, true);
	canoe_debug_exit(&ctl);
	canoe_debug_exit(&ctl);
	assert(!allocated && !probes && syncs == 1 && !root.files && !canoe_ctl);
	assert(!canoe_lifecycle && !canoe_dump_lock);
	puts("Canoe GPIO filtering, suspend gating, buffer and removal tests passed");
}
