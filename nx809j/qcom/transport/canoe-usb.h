/* SPDX-License-Identifier: GPL-2.0-only */
/* Included in the staged DWC3 driver after dwc3_ext_event_notify(). */
static ssize_t set_usb_online_fn(struct device *dev, struct device_attribute *attr,
				 const char *buf, size_t count)
{
	struct dwc3_msm *mdwc = dev_get_drvdata(dev);
	int online;

	if (kstrtoint(buf, 10, &online))
		return -EINVAL;
	if (!mdwc || IS_ERR_OR_NULL(mdwc->dwc3) || IS_ERR_OR_NULL(mdwc->hs_phy))
		return -ENODEV;
	if (online && READ_ONCE(mdwc->dynamic_disable))
		return -EBUSY;
	WRITE_ONCE(mdwc->vbus_active, !!online);
	dwc3_ext_event_notify(mdwc);
	return count;
}
static DEVICE_ATTR(set_usb_online, 0200, NULL, set_usb_online_fn);

static void canoe_usb_init(struct dwc3_msm *mdwc)
{
	struct class *cls;
	struct device *dev;

	cls = class_create("charger");
	if (IS_ERR(cls))
		return;
	dev = device_create(cls, NULL, 0, mdwc, "test");
	if (IS_ERR(dev))
		goto drop_class;
	if (device_create_file(dev, &dev_attr_set_usb_online)) {
		device_destroy(cls, 0);
		goto drop_class;
	}
	mutex_lock(&mdwc->canoe_lock);
	mdwc->canoe_dev = dev;
	mutex_unlock(&mdwc->canoe_lock);
	return;
drop_class:
	class_destroy(cls);
}

static void canoe_usb_event(struct dwc3_msm *mdwc, int on)
{
	char *env[] = { on ? "USB_STATE=ONLINE" : "USB_STATE=OFFLINE", NULL };

	mutex_lock(&mdwc->canoe_lock);
	if (mdwc->canoe_dev)
		kobject_uevent_env(&mdwc->canoe_dev->kobj, KOBJ_CHANGE, env);
	mutex_unlock(&mdwc->canoe_lock);
}

static void canoe_usb_exit(struct dwc3_msm *mdwc)
{
	struct device *dev;
	const struct class *cls;

	/* Drain sysfs outside the event lock. A writer can flush sm_work. */
	mutex_lock(&mdwc->canoe_lock);
	dev = mdwc->canoe_dev;
	mdwc->canoe_dev = NULL;
	mutex_unlock(&mdwc->canoe_lock);
	if (!dev)
		return;
	cls = dev->class;
	device_remove_file(dev, &dev_attr_set_usb_online);
	device_destroy(cls, 0);
	class_destroy(cls);
}
