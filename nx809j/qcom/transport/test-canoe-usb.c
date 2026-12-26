// SPDX-License-Identifier: GPL-2.0-only
/* Host harness. No USB device or sysfs operations. */
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

struct class { int live; };
struct device_attribute { int mode; };
struct device { struct class *class; void *data; int kobj; };
struct dwc3_msm {
	int canoe_lock;
	struct device *canoe_dev;
	void *dwc3, *hs_phy;
	bool dynamic_disable, vbus_active;
};
static struct class cls_mock;
static struct device usb_dev;
static int fail, present, file_present, notifications, events;
static char message[64];

#define IS_ERR(p) (!(p))
#define IS_ERR_OR_NULL(p) (!(p))
#define dev_get_drvdata(dev) ((dev)->data)
#define DEVICE_ATTR(name, mode, show, store) struct device_attribute dev_attr_##name = { mode }
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, y) ((x) = (y))
#define mutex_lock(p) do { assert(!*(p)); *(p) = 1; } while (0)
#define mutex_unlock(p) do { assert(*(p)); *(p) = 0; } while (0)
#define KOBJ_CHANGE 2
#define dwc3_ext_event_notify(m) (++notifications)
#define device_create(cls, parent, id, data, name) make_device(cls, data, name)

static int kstrtoint(const char *buf, int base, int *out)
{
	char *end;
	long n = strtol(buf, &end, base);

	assert(base == 10);
	if (end == buf || (*end && strcmp(end, "\n")) || n < INT_MIN || n > INT_MAX)
		return -EINVAL;
	*out = n;
	return 0;
}

static struct class *class_create(const char *name)
{
	assert(!strcmp(name, "charger"));
	if (fail == 1)
		return NULL;
	cls_mock.live = 1;
	return &cls_mock;
}

static struct device *make_device(struct class *cls, void *data, const char *name)
{
	assert(cls->live && !strcmp(name, "test"));
	if (fail == 2)
		return NULL;
	present = 1;
	usb_dev = (struct device){ .class = cls, .data = data };
	return &usb_dev;
}

static int device_create_file(struct device *dev, struct device_attribute *a)
{
	assert(dev == &usb_dev && present && a->mode == 0200);
	if (fail == 3)
		return -ENOMEM;
	file_present = 1;
	return 0;
}

static void device_remove_file(struct device *dev, struct device_attribute *a)
{
	struct dwc3_msm *m = dev->data;

	assert(!m->canoe_lock && !m->canoe_dev && file_present);
	file_present = 0;
}

static void device_destroy(const struct class *cls, int id)
{
	assert(cls->live && !file_present && present && !id);
	present = 0;
}

static void class_destroy(const struct class *cls)
{
	assert(!present && cls->live);
	cls_mock.live = 0;
}

static void kobject_uevent_env(int *obj, int action, char **env)
{
	assert(present && obj == &usb_dev.kobj && action == KOBJ_CHANGE && !env[1]);
	snprintf(message, sizeof(message), "%s", env[0]);
	events++;
}

#include "canoe-usb.h"

int main(void)
{
	struct dwc3_msm m = {};
	struct device_attribute *a = &dev_attr_set_usb_online;

	for (fail = 1; fail <= 3; fail++) {
		canoe_usb_init(&m);
		canoe_usb_event(&m, 1);
		assert(!present && !file_present && !cls_mock.live && !events);
	}
	fail = 0;
	canoe_usb_init(&m);
	assert(file_present && !notifications);
	assert(set_usb_online_fn(&usb_dev, a, "1", 1) == -ENODEV);
	m.hs_phy = m.dwc3 = &m;
	assert(set_usb_online_fn(&usb_dev, a, "bad", 3) == -EINVAL);
	m.dynamic_disable = true;
	assert(set_usb_online_fn(&usb_dev, a, "1", 1) == -EBUSY);
	assert(!m.vbus_active && !notifications);
	m.dynamic_disable = false;
	assert(set_usb_online_fn(&usb_dev, a, "1\n", 2) == 2);
	assert(m.vbus_active && notifications == 1);
	canoe_usb_event(&m, 1);
	assert(!strcmp(message, "USB_STATE=ONLINE"));
	assert(set_usb_online_fn(&usb_dev, a, "0", 1) == 1);
	assert(!m.vbus_active && notifications == 2);
	canoe_usb_event(&m, 0);
	assert(!strcmp(message, "USB_STATE=OFFLINE"));
	canoe_usb_exit(&m);
	canoe_usb_event(&m, 1);
	canoe_usb_exit(&m);
	assert(events == 2 && !present && !cls_mock.live && !file_present);
	puts("Canoe USB registration, control, notifications and teardown tests passed");
}
