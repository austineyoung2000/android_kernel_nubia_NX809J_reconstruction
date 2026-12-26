// SPDX-License-Identifier: GPL-2.0-only
/*
 * NX809J AWP1921 experimental source reconstruction.
 * Stock ELF evidence: 7574edbb00eb8bf3fa812a950796e5acd3b266661ebb5c0dab320e370de4d101.
 * Not a vendor source release. No hardware validation; opt-in bind only.
 */
#include <linux/capability.h>
#include <linux/delay.h>
#include <linux/gpio.h>
#include <linux/gpio/consumer.h>
#include <linux/i2c.h>
#include <linux/interrupt.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of_gpio.h>
#include <linux/proc_fs.h>
#include <linux/uaccess.h>
#include <linux/workqueue.h>

#define AWP_CHECK_DELAY 15000UL /* stock literal jiffies, not milliseconds */
#define AWP_CHIP_ID 0x5081

struct awp1921 {
	struct i2c_client *client;
	struct mutex lock;
	struct delayed_work check;
	struct proc_dir_entry *proc;
	int power_gpio, irq_gpio, irq;
	unsigned int speed;
	u16 freq, chip_id;
	bool running, stopping;
};

static bool experimental_bind;
module_param(experimental_bind, bool, 0400);
MODULE_PARM_DESC(experimental_bind, "Unvalidated hardware binding (default off)");

static int awp_read(struct awp1921 *p, u8 reg, u16 *val)
{
	u8 b[2];
	struct i2c_msg msg[] = {
		{ .addr = p->client->addr, .len = 1, .buf = &reg },
		{ .addr = p->client->addr, .flags = I2C_M_RD, .len = 2, .buf = b },
	};
	int i, ret;
	for (i = 0; i < 6; i++) {
		ret = i2c_transfer(p->client->adapter, msg, ARRAY_SIZE(msg));
		if (ret == ARRAY_SIZE(msg)) {
			*val = ((u16)b[0] << 8) | b[1];
			return 0;
		}
		usleep_range(2000, 3000);
	}
	pr_err("AWP1921: I2C register 0x%02x transfer failed: %d\n", reg, ret);
	return ret < 0 ? ret : -EIO;
}

static int awp_write(struct awp1921 *p, u8 reg, u16 val)
{
	u8 b[] = { reg, val >> 8, val & 0xff };
	struct i2c_msg msg = { .addr = p->client->addr, .len = sizeof(b), .buf = b };
	int ret = i2c_transfer(p->client->adapter, &msg, 1);
	if (ret == 1)
		return 0;
	/* Stock write has one transfer and a delay on error. */
	usleep_range(2000, 3000);
	pr_err("AWP1921: I2C register 0x%02x transfer failed: %d\n", reg, ret);
	return ret < 0 ? ret : -EIO;
}

/* All state transitions are serialized; never synchronously cancel from work. */
static int awp_stop_locked(struct awp1921 *p)
{
	int ret = 0, gpio_ret;
	if (p->running)
		ret = awp_write(p, 0x06, 0x0008);
	p->running = false;
	gpio_ret = gpiod_direction_output_raw(gpio_to_desc(p->power_gpio), 0);
	return ret ?: gpio_ret;
}

static int awp_start_locked(struct awp1921 *p)
{
	int ret;
	if (p->stopping)
		return -ENODEV;
	ret = gpiod_direction_output_raw(gpio_to_desc(p->power_gpio), 1);
	if (ret)
		return ret;
	if (!p->running) {
		ret = awp_write(p, 0x01, 0x5283);
		if (ret)
			goto off;
		msleep(10);
		usleep_range(450000, 500000);
	}
	ret = awp_write(p, 0x13, 0x401f);
	if (!ret)
		ret = awp_write(p, 0x14, 2 | ((p->speed & 31) << 2));
	if (!ret)
		ret = awp_write(p, 0x15, p->freq);
	if (!ret)
		ret = awp_write(p, 0x06, 0x0004);
	if (ret)
		goto off;
	p->running = true;
	return 0;
off:
	awp_stop_locked(p);
	return ret;
}

static void awp_check(struct work_struct *work)
{
	struct awp1921 *p = container_of(to_delayed_work(work), struct awp1921, check);
	u16 status, speed, freq;
	mutex_lock(&p->lock);
	if (!p->running || p->stopping)
		goto out;
	if (awp_read(p, 0x14, &speed) || awp_read(p, 0x15, &freq) ||
	    awp_read(p, 0x02, &status)) {
		awp_stop_locked(p);
		goto out;
	}
	dev_dbg(&p->client->dev, "speed=%04x freq=%04x status=%04x\n", speed, freq, status);
	if (status & BIT(5)) {
		if (awp_stop_locked(p) || awp_start_locked(p))
			goto out;
	}
	if (p->running)
		schedule_delayed_work(&p->check, AWP_CHECK_DELAY);
out:
	mutex_unlock(&p->lock);
}

static irqreturn_t awp_irq(int irq, void *data)
{
	struct awp1921 *p = data;
	u16 status;
	int reg;
	mutex_lock(&p->lock);
	if (!p->stopping && p->running) {
		if (!awp_read(p, 0x02, &status))
			dev_dbg(&p->client->dev, "status=%04x\n", status);
		for (reg = 0; reg < 31; reg++)
			if (!awp_read(p, reg, &status))
				dev_dbg(&p->client->dev, "%02x=%04x\n", reg, status);
	}
	mutex_unlock(&p->lock);
	return IRQ_HANDLED;
}

enum awp_field { AWP_ID, AWP_ENABLE, AWP_SPEED, AWP_FREQ, AWP_REG };

static ssize_t awp_show(struct file *f, char __user *user, size_t count,
			loff_t *pos, enum awp_field field)
{
	struct awp1921 *p = pde_data(file_inode(f));
	char buf[512];
	int n = 0, reg, ret = 0;
	u16 v;
	mutex_lock(&p->lock);
	if (p->stopping) {
		ret = -ENODEV;
		goto done;
	}
	switch (field) {
	case AWP_ID:
		n = scnprintf(buf, sizeof(buf), "%s\n", p->chip_id == AWP_CHIP_ID ? "awp1921" : "-1");
		break;
	case AWP_ENABLE:
		n = snprintf(buf, sizeof(buf), "%u\n", p->running);
		break;
	case AWP_SPEED:
		n = snprintf(buf, sizeof(buf), "%u\n", p->speed * 10 / 3);
		break;
	case AWP_FREQ:
		n = snprintf(buf, sizeof(buf), "%u\n", p->freq);
		break;
	case AWP_REG:
		if (!capable(CAP_SYS_RAWIO) || !p->running) {
			ret = -EPERM;
			break;
		}
		for (reg = 0; reg < 31; reg++) {
			ret = awp_read(p, reg, &v);
			if (ret)
				break;
			n += scnprintf(buf + n, sizeof(buf) - n, "0x%02x:0x%04x\n", reg, v);
		}
		break;
	}
done:
	mutex_unlock(&p->lock);
	return ret ? ret : simple_read_from_buffer(user, count, pos, buf, n);
}

static ssize_t awp_store(struct file *f, const char __user *user, size_t count,
			 loff_t *pos, enum awp_field field)
{
	struct awp1921 *p = pde_data(file_inode(f));
	char buf[32];
	unsigned int v, reg;
	int ret = 0;
	if (!count || count >= sizeof(buf))
		return -EINVAL;
	if (copy_from_user(buf, user, count))
		return -EFAULT;
	buf[count] = 0;
	if (field == AWP_REG) {
		if (!capable(CAP_SYS_RAWIO))
			return -EPERM;
		if (sscanf(buf, "%x %x", &reg, &v) != 2 || reg > 0x1e || v > 0xffff)
			return -EINVAL;
	} else if (field == AWP_SPEED && sysfs_streq(buf, "high")) {
		v = 80;
	} else if (field == AWP_SPEED && sysfs_streq(buf, "mid")) {
		v = 67;
	} else if (field == AWP_SPEED && sysfs_streq(buf, "low")) {
		v = 60;
	} else if (kstrtouint(buf, 0, &v)) {
		return -EINVAL;
	}
	mutex_lock(&p->lock);
	if (p->stopping) {
		ret = -ENODEV;
		goto done;
	}
	switch (field) {
	case AWP_ENABLE:
		if (v > 1) {
			ret = -EINVAL;
			break;
		}
		ret = v ? awp_start_locked(p) : awp_stop_locked(p);
		if (!ret && v)
			mod_delayed_work(system_wq, &p->check, AWP_CHECK_DELAY);
		break;
	case AWP_SPEED:
		p->speed = v > 90 ? 27 : v * 3 / 10;
		if (p->running)
			ret = awp_write(p, 0x14, 2 | (p->speed << 2));
		break;
	case AWP_FREQ:
		p->freq = min(v, 65535U);
		if (p->running)
			ret = awp_write(p, 0x15, p->freq);
		break;
	case AWP_REG:
		/* Raw writes deliberately blocked pending verified board limits. */
		ret = -EOPNOTSUPP;
		break;
	default:
		ret = -EINVAL;
	}
done:
	mutex_unlock(&p->lock);
	return ret ? ret : count;
}

#define AWP_READ(name, field) \
static ssize_t name##_show(struct file *f, char __user *u, size_t c, loff_t *o) \
{ return awp_show(f, u, c, o, field); }
#define AWP_RW(name, field) \
AWP_READ(name, field) \
static ssize_t name##_store(struct file *f, const char __user *u, size_t c, loff_t *o) \
{ return awp_store(f, u, c, o, field); } \
static const struct proc_ops name##_ops = { .proc_read = name##_show, .proc_write = name##_store }
AWP_READ(icid, AWP_ID)
static const struct proc_ops icid_ops = { .proc_read = icid_show };
AWP_RW(enable, AWP_ENABLE);
AWP_RW(speed, AWP_SPEED);
AWP_RW(freq, AWP_FREQ);
AWP_RW(reg, AWP_REG);

static int awp_probe(struct i2c_client *client)
{
	struct awp1921 *p;
	int ret;
	if (!experimental_bind)
		return -ENODEV;
	if (!i2c_check_functionality(client->adapter, I2C_FUNC_I2C))
		return -EOPNOTSUPP;
	p = devm_kzalloc(&client->dev, sizeof(*p), GFP_KERNEL);
	if (!p)
		return -ENOMEM;
	p->client = client;
	mutex_init(&p->lock);
	INIT_DELAYED_WORK(&p->check, awp_check);
	p->speed = 24;
	p->freq = 4;
	p->irq_gpio = of_get_named_gpio(client->dev.of_node, "irq-gpio", 0);
	if (p->irq_gpio < 0)
		return p->irq_gpio;
	p->power_gpio = of_get_named_gpio(client->dev.of_node, "power-en", 0);
	if (p->power_gpio < 0)
		return p->power_gpio;
	ret = gpio_request(p->irq_gpio, "awp1921_irq_gpio");
	if (ret)
		return ret;
	ret = gpiod_direction_input(gpio_to_desc(p->irq_gpio));
	if (ret)
		goto free_irq_gpio;
	ret = gpio_request(p->power_gpio, "awp1921_power_en");
	if (ret)
		goto free_irq_gpio;
	ret = gpiod_direction_output_raw(gpio_to_desc(p->power_gpio), 1);
	if (ret)
		goto free_power_gpio;
	ret = awp_read(p, 0x1e, &p->chip_id);
	if (ret || p->chip_id != AWP_CHIP_ID) {
		ret = ret ?: -ENODEV;
		goto power_off;
	}
	p->irq = gpiod_to_irq(gpio_to_desc(p->irq_gpio));
	if (p->irq < 0) {
		ret = p->irq;
		goto power_off;
	}
	ret = devm_request_threaded_irq(&client->dev, p->irq, NULL, awp_irq,
					IRQF_TRIGGER_FALLING | IRQF_ONESHOT,
					"awp1921", p);
	if (ret)
		goto power_off;
	/* Stock probe ends by turning the pump off; never start by default. */
	ret = awp_write(p, 0x06, 0x0008);
	if (!ret)
		ret = gpiod_direction_output_raw(gpio_to_desc(p->power_gpio), 0);
	if (ret)
		goto release_irq;
	i2c_set_clientdata(client, p);
	p->proc = proc_mkdir("driver/micropump", NULL);
	if (!p->proc) {
		ret = -ENOMEM;
		goto release_irq;
	}
	if (!proc_create_data("icid", 0444, p->proc, &icid_ops, p) ||
	    !proc_create_data("enable", 0644, p->proc, &enable_ops, p) ||
	    !proc_create_data("speed", 0644, p->proc, &speed_ops, p) ||
	    !proc_create_data("freq", 0644, p->proc, &freq_ops, p) ||
	    !proc_create_data("reg", 0600, p->proc, &reg_ops, p)) {
		mutex_lock(&p->lock);
		p->stopping = true;
		awp_stop_locked(p);
		mutex_unlock(&p->lock);
		proc_remove(p->proc);
		cancel_delayed_work_sync(&p->check);
		ret = -ENOMEM;
		goto release_irq;
	}
	return 0;
release_irq:
	devm_free_irq(&client->dev, p->irq, p);
power_off:
	gpiod_direction_output_raw(gpio_to_desc(p->power_gpio), 0);
free_power_gpio:
	gpio_free(p->power_gpio);
free_irq_gpio:
	gpio_free(p->irq_gpio);
	return ret;
}

static void awp_quiesce(struct awp1921 *p)
{
	mutex_lock(&p->lock);
	p->stopping = true;
	awp_stop_locked(p);
	mutex_unlock(&p->lock);
	cancel_delayed_work_sync(&p->check);
}
static void awp_remove(struct i2c_client *client)
{
	struct awp1921 *p = i2c_get_clientdata(client);
	awp_quiesce(p);
	proc_remove(p->proc);
	devm_free_irq(&client->dev, p->irq, p);
	gpio_free(p->power_gpio);
	gpio_free(p->irq_gpio);
}
static void awp_shutdown(struct i2c_client *client)
{
	awp_quiesce(i2c_get_clientdata(client));
}
static const struct i2c_device_id awp_ids[] = { { "awp1921", 0 }, { } };
MODULE_DEVICE_TABLE(i2c, awp_ids);
static const struct of_device_id awp_of[] = { { .compatible = "zte,awp1921" }, { } };
static struct i2c_driver awp_driver = {
	.driver = { .name = "awp1921", .of_match_table = awp_of },
	.probe = awp_probe, .remove = awp_remove, .shutdown = awp_shutdown,
	.id_table = awp_ids,
};
module_i2c_driver(awp_driver);
MODULE_DESCRIPTION("AWP1921 Driver");
MODULE_LICENSE("GPL v2");
