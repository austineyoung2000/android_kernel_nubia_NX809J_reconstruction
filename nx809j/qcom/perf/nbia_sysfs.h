/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef NX809J_NBIA_SYSFS_H
#define NX809J_NBIA_SYSFS_H
#include <linux/kobject.h>
#include <linux/sysfs.h>
#include "nbia_controls.h"

static DEFINE_MUTEX(nbia_lock);
static struct nbia_controls nbia_state = { .active_ns = 32000000ULL };

static ssize_t nbia_show(struct kobject *, struct kobj_attribute *, char *);
static ssize_t nbia_store(struct kobject *, struct kobj_attribute *,
			  const char *, size_t);
#define NBIA_ATTR(name) static struct kobj_attribute name = \
	__ATTR(name, 0664, nbia_show, nbia_store)
NBIA_ATTR(sched_early_upmigrate);
NBIA_ATTR(sched_early_downmigrate);
NBIA_ATTR(sched_class_persisted_active_tms);
NBIA_ATTR(sched_class_persisted_debug);
#undef NBIA_ATTR

static ssize_t nbia_show(struct kobject *obj, struct kobj_attribute *attr, char *buf)
{
	int len = 0, i;
	const int *values;

	mutex_lock(&nbia_lock);
	if (attr == &sched_class_persisted_active_tms) {
		len = scnprintf(buf, PAGE_SIZE, "%llu", nbia_state.active_ns);
	} else if (attr == &sched_class_persisted_debug) {
		len = scnprintf(buf, PAGE_SIZE, "%u", nbia_state.debug);
	} else {
		values = attr == &sched_early_upmigrate ? nbia_state.up : nbia_state.down;
		for (i = 0; i < 8; i++)
			len += scnprintf(buf + len, PAGE_SIZE - len, " %d", values[i]);
		len += scnprintf(buf + len, PAGE_SIZE - len, "\n");
	}
	mutex_unlock(&nbia_lock);
	return len;
}

static int nbia_set_migration(int *dst, char *text)
{
	struct walt_sched_cluster *cluster;
	unsigned int masks[3] = {}, n = 0, cpu;
	int values[3], levels, err;

	/* A write without the stock separator is acknowledged without change. */
	if (!strchr(text, '@'))
		return 0;
	err = nbia_parse_clusters(text, values);
	if (err)
		return err;
	rcu_read_lock();
	levels = READ_ONCE(num_sched_clusters) - 1;
	if (levels < 1 || levels > 3)
		goto invalid;
	for_each_sched_cluster(cluster) {
		for_each_cpu(cpu, &cluster->cpus) {
			if (cpu >= 8)
				goto invalid;
			masks[n] |= BIT(cpu);
		}
		if (++n == levels)
			break;
	}
	rcu_read_unlock();
	return n == levels ? nbia_expand(dst, values, masks, n) : -EINVAL;
invalid:
	rcu_read_unlock();
	return -EINVAL;
}

static ssize_t nbia_store(struct kobject *obj, struct kobj_attribute *attr,
			  const char *buf, size_t count)
{
	char text[256];
	int ret;

	if (!count || count >= sizeof(text) || strnlen(buf, count) != count)
		return -EINVAL;
	memcpy(text, buf, count);
	text[count] = 0;
	mutex_lock(&nbia_lock);
	if (attr == &sched_early_upmigrate || attr == &sched_early_downmigrate)
		ret = nbia_set_migration(attr == &sched_early_upmigrate ?
					 nbia_state.up : nbia_state.down, text);
	else
		ret = nbia_set_scalar(&nbia_state, attr == &sched_class_persisted_debug, text);
	mutex_unlock(&nbia_lock);
	if (ret)
		return ret;
	return count;
}

static struct attribute *nbia_attrs[] = {
	&sched_early_upmigrate.attr,
	&sched_early_downmigrate.attr,
	&sched_class_persisted_active_tms.attr,
	&sched_class_persisted_debug.attr,
	NULL,
};
static const struct attribute_group nbia_group = { .attrs = nbia_attrs };

static void nbia_controls_init(void)
{
	struct kobject *obj = kobject_create_and_add("nbia", NULL);

	if (!obj)
		return;
	/* WALT has a one-shot init and no unload path. */
	if (sysfs_create_group(obj, &nbia_group))
		kobject_put(obj);
}
#endif
