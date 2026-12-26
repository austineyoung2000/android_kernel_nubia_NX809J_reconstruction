// SPDX-License-Identifier: GPL-2.0-only
/* NX809J isolated comparison. Do not load on hardware. */
#include <linux/delay.h>
#include <linux/gpio.h>
#include <linux/hrtimer.h>
#include <linux/interrupt.h>
#include <linux/module.h>
#include <linux/of_gpio.h>
#include <linux/pinctrl/consumer.h>
#include <linux/platform_device.h>
#include <linux/pwm.h>
#include <linux/regulator/consumer.h>
#include "profile.h"

struct nx_fan {
	struct pwm_device *pwm;
	struct regulator *rail;
	struct mutex lock;
	struct kobject *root;
	struct hrtimer timer;
	atomic_t edges;
	int gate, irq;
	unsigned int level, saved, retries, sample;
	bool enabled, powered, raw;
};

/* Stock exposes one /sys/kernel/fan directory. Remove the group and drain
 * sysfs callbacks before releasing the singleton or its managed resources.
 */
static DEFINE_MUTEX(binding_lock);
static struct nx_fan *active;

static irqreturn_t fan_speed_irq_proc(int irq, void *arg)
{
	struct nx_fan *f = arg;

	atomic_inc(&f->edges);
	return IRQ_HANDLED;
}

static enum hrtimer_restart fan_hrtimer_hander(struct hrtimer *timer)
{
	struct nx_fan *f = container_of(timer, struct nx_fan, timer);

	disable_irq_nosync(f->irq);
	f->sample = atomic_read(&f->edges);
	return HRTIMER_NORESTART;
}

static int fan_output_set(struct nx_fan *f, unsigned int value, bool raw)
{
	struct pwm_state state;
	struct fan_output plan;
	int rc, old = -1;

	pwm_init_state(f->pwm, &state);
	if (state.period > U32_MAX)
		return -ERANGE;
	rc = fan_profile(value, raw, state.period, &plan);
	if (rc)
		return rc;
	state.period = plan.period_ns;
	state.duty_cycle = plan.duty_ns;
	state.enabled = plan.pwm_on;
	if (!raw) {
		old = gpiod_get_raw_value_cansleep(gpio_to_desc(f->gate));
		if (old < 0)
			return old;
		if (old != plan.gpio_high) {
			rc = gpio_direction_output(f->gate, plan.gpio_high);
			if (rc)
				return rc;
		}
	}
	rc = pwm_apply_might_sleep(f->pwm, &state);
	if (rc && !raw && old != plan.gpio_high)
		gpio_direction_output(f->gate, old);
	return rc;
}

static int fan_level_set(struct nx_fan *f, unsigned int level)
{
	bool started = false;
	int rc;

	if (level > FAN_LEVEL_MAX)
		return -EINVAL;
	if (level == f->level && !f->raw && f->powered == !!level)
		return 0;
	if (level && !f->powered) {
		rc = regulator_enable(f->rail);
		if (rc)
			return rc;
		f->powered = true;
		started = true;
		msleep(FAN_SETTLE_MS);
	}
	rc = fan_output_set(f, level, false);
	if (rc) {
		if (started && !regulator_disable(f->rail))
			f->powered = false;
		return rc;
	}
	f->raw = false;
	f->level = level;
	if (!level && f->powered) {
		rc = regulator_disable(f->rail);
		if (rc)
			return rc;
		f->powered = false;
	}
	return 0;
}

static ssize_t fan_enable_show(struct kobject *k, struct kobj_attribute *a, char *buf)
{
	guard(mutex)(&active->lock);
	return sysfs_emit(buf, "%d\n", active->enabled);
}

static ssize_t fan_enable_store(struct kobject *k, struct kobj_attribute *a,
				const char *buf, size_t count)
{
	struct nx_fan *f = active;
	int value, rc;

	if (kstrtoint(buf, 10, &value))
		return -EINVAL;
	guard(mutex)(&f->lock);
	if (!!value == f->enabled)
		return count;
	if (!value)
		f->saved = f->level;
	rc = fan_level_set(f, value ? f->saved : 0);
	if (rc)
		return rc;
	f->enabled = !!value;
	if (value)
		f->saved = 0;
	return count;
}

static ssize_t fan_level_show(struct kobject *k, struct kobj_attribute *a, char *buf)
{
	guard(mutex)(&active->lock);
	return sysfs_emit(buf, "%u\n", active->enabled ? active->level : active->saved);
}

static ssize_t fan_level_store(struct kobject *k, struct kobj_attribute *a,
			       const char *buf, size_t count)
{
	unsigned int level;
	int rc;

	if (kstrtouint(buf, 10, &level) || level > FAN_LEVEL_MAX)
		return -EINVAL;
	guard(mutex)(&active->lock);
	if (!active->enabled) {
		active->saved = level;
		return count;
	}
	rc = fan_level_set(active, level);
	if (rc)
		return rc;
	return count;
}

static ssize_t fan_pwm_store(struct kobject *k, struct kobj_attribute *a,
			     const char *buf, size_t count)
{
	unsigned int percent;
	int rc;

	if (kstrtouint(buf, 10, &percent) || percent > 100)
		return -EINVAL;
	guard(mutex)(&active->lock);
	rc = fan_output_set(active, percent, true);
	if (rc)
		return rc;
	active->raw = true;
	return count;
}

static ssize_t fan_speed_show(struct kobject *k, struct kobj_attribute *a, char *buf)
{
	struct nx_fan *f = active;
	unsigned int rpm, level;
	int rc;

	guard(mutex)(&f->lock);
	level = f->level;
	if (!level)
		return sysfs_emit(buf, "0\n");
	/* Keep IRQ activation in process context. Its controller may sleep. */
	usleep_range(1000, 1100);
	atomic_set(&f->edges, 0);
	enable_irq(f->irq);
	hrtimer_start(&f->timer, ms_to_ktime(FAN_WINDOW_MS), HRTIMER_MODE_REL);
	msleep(1000);
	if (hrtimer_cancel(&f->timer)) {
		disable_irq(f->irq);
		return -ETIMEDOUT;
	}
	synchronize_irq(f->irq);
	rpm = fan_reported_rpm(level, f->sample);
	if (fan_needs_reset(level, rpm, &f->retries)) {
		rc = fan_level_set(f, 0);
		if (rc)
			return rc;
		msleep(FAN_RESET_MS);
		rc = fan_level_set(f, level);
		if (rc)
			return rc;
	}
	return sysfs_emit(buf, "%u\n", rpm);
}

static struct kobj_attribute fan_enable_attr = __ATTR(fan_enable, 0664, fan_enable_show, fan_enable_store);
static struct kobj_attribute fan_speed_level_attr = __ATTR(fan_speed_level, 0664, fan_level_show, fan_level_store);
static struct kobj_attribute fan_speed_pwm_attr = __ATTR(fan_speed_pwm, 0664, NULL, fan_pwm_store);
static struct kobj_attribute fan_speed_count_attr = __ATTR(fan_speed_count, 0664, fan_speed_show, NULL);
static struct attribute *chip_attrs[] = {
	&fan_enable_attr.attr, &fan_speed_level_attr.attr,
	&fan_speed_pwm_attr.attr, &fan_speed_count_attr.attr, NULL,
};
static const struct attribute_group chip_attr_group = { .attrs = chip_attrs };

static int nb_fan_parse_dt(struct platform_device *pdev, struct nx_fan *f)
{
	struct device *dev = &pdev->dev;
	struct device_node *np = dev->of_node;
	struct pinctrl *pins;
	const char *name;
	int speed, rc;
	u32 uv;

	if (!np || of_property_read_u32(np, "fan,voltage", &uv) || !uv || uv > INT_MAX)
		return -EINVAL;
	f->rail = devm_regulator_get(dev, "fan,avdd");
	if (IS_ERR(f->rail))
		return PTR_ERR(f->rail);
	rc = regulator_set_voltage(f->rail, uv, uv);
	if (rc)
		return rc;
	pins = devm_pinctrl_get_select_default(dev);
	if (IS_ERR(pins))
		return PTR_ERR(pins);
	for_each_available_child_of_node_scoped(np, child) {
		if (of_property_read_string(child, "label", &name))
			name = child->name;
		if (!name || strncmp(name, "fan", 3))
			continue;
		if (f->pwm)
			return -EINVAL;
		f->pwm = devm_fwnode_pwm_get(dev, of_fwnode_handle(child), NULL);
		if (IS_ERR(f->pwm))
			return PTR_ERR(f->pwm);
	}
	if (!f->pwm)
		return -ENODEV;
	f->gate = of_get_named_gpio(np, "fan,pwm-gpio", 0);
	if (f->gate < 0)
		return f->gate;
	rc = devm_gpio_request(dev, f->gate, "fan_pwm_gpio");
	if (rc)
		return rc;
	speed = of_get_named_gpio(np, "fan,speed-gpio", 0);
	if (speed < 0)
		return speed;
	rc = devm_gpio_request_one(dev, speed, GPIOF_IN, "fan_speed_gpio");
	if (rc)
		return rc;
	f->irq = gpio_to_irq(speed);
	if (f->irq < 0)
		return f->irq;
	return devm_request_irq(dev, f->irq, fan_speed_irq_proc,
				IRQF_TRIGGER_FALLING | IRQF_COND_ONESHOT | IRQF_NO_AUTOEN,
				"fan_speed_int", f);
}

static int nb_fan_probe(struct platform_device *pdev)
{
	struct nx_fan *f;
	struct pwm_state initial;
	int rc;

	guard(mutex)(&binding_lock);
	if (active)
		return -EBUSY;
	f = devm_kzalloc(&pdev->dev, sizeof(*f), GFP_KERNEL);
	if (!f)
		return -ENOMEM;
	mutex_init(&f->lock);
	hrtimer_init(&f->timer, CLOCK_MONOTONIC, HRTIMER_MODE_REL);
	f->timer.function = fan_hrtimer_hander;
	rc = nb_fan_parse_dt(pdev, f);
	if (rc)
		return rc;
	/* Probe disables the PWM without selecting the level-five GPIO state. */
	pwm_init_state(f->pwm, &initial);
	initial.enabled = false;
	initial.duty_cycle = 0;
	rc = pwm_apply_might_sleep(f->pwm, &initial);
	if (rc)
		return rc;
	f->root = kobject_create_and_add("fan", kernel_kobj);
	if (!f->root)
		return -ENOMEM;
	active = f;
	rc = sysfs_create_group(f->root, &chip_attr_group);
	if (rc) {
		active = NULL;
		kobject_put(f->root);
		return rc;
	}
	platform_set_drvdata(pdev, f);
	return 0;
}

static void nb_fan_remove(struct platform_device *pdev)
{
	struct nx_fan *f = platform_get_drvdata(pdev);

	guard(mutex)(&binding_lock);
	sysfs_remove_group(f->root, &chip_attr_group);
	hrtimer_cancel(&f->timer);
	if (fan_level_set(f, 0))
		dev_warn(&pdev->dev, "fan shutdown failed\n");
	kobject_put(f->root);
	active = NULL;
}

static const struct of_device_id nubia_fan_of_match[] = {
	{ .compatible = "soc,fan" },
	{}
};
MODULE_DEVICE_TABLE(of, nubia_fan_of_match);

static struct platform_driver nb_fan_driver = {
	.driver = { .name = "soc,fan", .of_match_table = nubia_fan_of_match },
	.probe = nb_fan_probe,
	.remove = nb_fan_remove,
};
module_platform_driver(nb_fan_driver);
MODULE_LICENSE("GPL v2");
MODULE_DESCRIPTION("NX809J fan comparison");
MODULE_SOFTDEP("pre: leds-qcom-lpg");
MODULE_IMPORT_NS(PWM);
MODULE_INFO(nx_fan_step_ns, __stringify(FAN_STEP_NS));
