/* SPDX-License-Identifier: GPL-2.0-only */
/* Included by the staged pinctrl-msm.c after the Qualcomm GPIO helpers. */
#define CANOE_DUMP_BYTES 30000
static int gpio_debug_mask;
module_param(gpio_debug_mask, int, 0664);

static DEFINE_MUTEX(canoe_lifecycle);
static DEFINE_SPINLOCK(canoe_dump_lock);
static struct msm_pinctrl *canoe_ctl;
static struct dentry *canoe_debugfs;
static char *canoe_buffer;
static size_t canoe_length;
static bool canoe_registered;

int vendor_print_gpio_buffer(struct seq_file *s);
int vendor_free_gpio_buffer(void);
void zte_pm_vendor_before_powercollapse(void);

static void canoe_dump(struct seq_file *s)
{
	struct gpio_chip *chip = &canoe_ctl->chip;
	unsigned int i;

	for (i = 0; i < chip->ngpio && i < canoe_ctl->soc->ngroups; i++) {
		/* Stock warns about 74 even though its second filter falls through. */
		if (i < 4 || (i >= 36 && i <= 43) || i == 74)
			continue;
		msm_gpio_dbg_show_one(s, NULL, chip, i, chip->base + i);
		if (seq_has_overflowed(s))
			break;
	}
}

int vendor_print_gpio_buffer(struct seq_file *s)
{
	spin_lock(&canoe_dump_lock);
	if (canoe_length)
		seq_write(s, canoe_buffer, canoe_length);
	else if (READ_ONCE(gpio_debug_mask))
		seq_puts(s, "Not suspended yet!\n");
	else
		seq_puts(s, " please echo 1 > /sys/module/pinctrl_msm/parameters/gpio_debug_mask \n");
	spin_unlock(&canoe_dump_lock);
	return 0;
}
EXPORT_SYMBOL(vendor_print_gpio_buffer);

int vendor_free_gpio_buffer(void)
{
	char *buf;

	spin_lock(&canoe_dump_lock);
	buf = canoe_buffer;
	canoe_buffer = NULL;
	canoe_length = 0;
	spin_unlock(&canoe_dump_lock);
	kfree(buf);
	return 0;
}
EXPORT_SYMBOL(vendor_free_gpio_buffer);

void zte_pm_vendor_before_powercollapse(void)
{
	struct seq_file snapshot = { .size = CANOE_DUMP_BYTES };

	if (!READ_ONCE(gpio_debug_mask) || !spin_trylock(&canoe_dump_lock))
		return;
	if (!canoe_ctl)
		goto out;
	if (!canoe_buffer)
		canoe_buffer = kmalloc(CANOE_DUMP_BYTES, GFP_ATOMIC | __GFP_NOWARN);
	if (!canoe_buffer)
		goto out;
	snapshot.buf = canoe_buffer;
	canoe_dump(&snapshot);
	canoe_length = seq_has_overflowed(&snapshot) ? 0 : snapshot.count;
out:
	spin_unlock(&canoe_dump_lock);
}
EXPORT_SYMBOL(zte_pm_vendor_before_powercollapse);

static void canoe_suspend(void *unused, const char *action, int val, bool start)
{
	if (start && val > 0 && !strcmp(action, "machine_suspend"))
		zte_pm_vendor_before_powercollapse();
}

static int canoe_live_show(struct seq_file *s, void *unused)
{
	spin_lock(&canoe_dump_lock);
	if (canoe_ctl)
		canoe_dump(s);
	spin_unlock(&canoe_dump_lock);
	return 0;
}
DEFINE_SHOW_ATTRIBUTE(canoe_live);

static int canoe_sleep_show(struct seq_file *s, void *unused)
{
	return vendor_print_gpio_buffer(s);
}
DEFINE_SHOW_ATTRIBUTE(canoe_sleep);

static void canoe_debug_init(struct msm_pinctrl *pctrl)
{
	if (!of_device_is_compatible(pctrl->dev->of_node, "qcom,canoe-tlmm"))
		return;
	mutex_lock(&canoe_lifecycle);
	if (canoe_ctl)
		goto out;
	spin_lock(&canoe_dump_lock);
	canoe_ctl = pctrl;
	spin_unlock(&canoe_dump_lock);
	canoe_registered = !register_trace_suspend_resume(canoe_suspend, NULL);
	canoe_debugfs = debugfs_create_dir("zte_gpio", NULL);
	if (!IS_ERR_OR_NULL(canoe_debugfs)) {
		debugfs_create_file("dump_gpios", 0444, canoe_debugfs, NULL, &canoe_live_fops);
		debugfs_create_file("dump_sleep_gpios", 0444, canoe_debugfs, NULL, &canoe_sleep_fops);
	}
out:
	mutex_unlock(&canoe_lifecycle);
}

static void canoe_debug_exit(struct msm_pinctrl *pctrl)
{
	mutex_lock(&canoe_lifecycle);
	if (pctrl != canoe_ctl)
		goto out;
	if (canoe_registered) {
		unregister_trace_suspend_resume(canoe_suspend, NULL);
		tracepoint_synchronize_unregister();
		canoe_registered = false;
	}
	debugfs_remove_recursive(canoe_debugfs);
	canoe_debugfs = NULL;
	spin_lock(&canoe_dump_lock);
	canoe_ctl = NULL;
	spin_unlock(&canoe_dump_lock);
	vendor_free_gpio_buffer();
out:
	mutex_unlock(&canoe_lifecycle);
}
