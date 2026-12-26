/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef NX809J_NBIA_SYSFS_H
#define NX809J_NBIA_SYSFS_H
#include <linux/kobject.h>
#include <linux/sysfs.h>
#include "nbia_controls.h"
#include "nbia_rules.h"
#include "nbia_tasks.h"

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
NBIA_ATTR(sched_affinity_ctrl);
NBIA_ATTR(sched_prio_adjusted_info);
NBIA_ATTR(sched_class_persisted);
NBIA_ATTR(sched_nbia_debug);
NBIA_ATTR(sched_nbia_queuework_enable);
NBIA_ATTR(sched_nbia_rate_tns);
NBIA_ATTR(sched_nbia_rbuffer_size);
#undef NBIA_ATTR

/* Only control-plane accesses were identified in the reference. The buffer
 * remains logically empty until an actual sample producer is established.
 */
struct nbia_scalar {
	struct kobj_attribute *attr;
	unsigned int value, minimum, maximum;
};
static struct nbia_scalar nbia_scalars[] = {
	{ &sched_nbia_debug, 0, 0, 1 },
	{ &sched_nbia_queuework_enable, 1, 0, 1 },
	{ &sched_nbia_rate_tns, 0, 0, 1000000000 },
	{ &sched_nbia_rbuffer_size, 10000, 1, 10000 },
};

static struct nbia_scalar *nbia_find_scalar(struct kobj_attribute *attr)
{
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(nbia_scalars); i++)
		if (attr == nbia_scalars[i].attr)
			return &nbia_scalars[i];
	return NULL;
}

static ssize_t nbia_show(struct kobject *obj, struct kobj_attribute *attr, char *buf)
{
	struct nbia_scalar *scalar = nbia_find_scalar(attr);
	int len = 0, i;
	const int *values;

	mutex_lock(&nbia_lock);
	if (scalar) {
		len = scnprintf(buf, PAGE_SIZE, "%u", scalar->value);
	} else if (attr == &sched_affinity_ctrl || attr == &sched_prio_adjusted_info) {
		for (i = 0; i < 4; i++) {
			const struct nbia_bound *a = &nbia_bindings[i];
			const struct nbia_priority *r = &nbia_records[i].rule;

			if (attr == &sched_affinity_ctrl)
				len += scnprintf(buf + len, PAGE_SIZE - len, "%s[%d, %d]",
						 i ? " " : "", a->tid, a->mask);
			else
				len += scnprintf(buf + len, PAGE_SIZE - len,
						 "%s[%d, %d, %d, %d, %d]", i ? " " : "",
						 r->pid, r->tid, r->policy, r->prio, r->mask);
		}
		len += scnprintf(buf + len, PAGE_SIZE - len, "\n\n");
	} else if (attr == &sched_class_persisted) {
		len = scnprintf(buf, PAGE_SIZE, "scp_data:%d.%d\n\n",
				nbia_classes.pid, nbia_classes.count);
	} else if (attr == &sched_class_persisted_active_tms) {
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
	struct nbia_scalar *scalar = nbia_find_scalar(attr);
	char text[1024];
	int ret;

	if (!count || count >= sizeof(text) ||
	    (attr != &sched_class_persisted && count >= 256) ||
	    strnlen(buf, count) != count)
		return -EINVAL;
	memcpy(text, buf, count);
	text[count] = 0;
	mutex_lock(&nbia_lock);
	if (scalar) {
		unsigned int value;

		ret = kstrtouint(strim(text), 10, &value);
		if (!ret && (value < scalar->minimum || value > scalar->maximum))
			ret = -EINVAL;
		if (!ret)
			scalar->value = value;
	} else if (attr == &sched_affinity_ctrl || attr == &sched_prio_adjusted_info ||
	    attr == &sched_class_persisted) {
		if (!capable(CAP_SYS_NICE))
			ret = -EPERM;
		else if (attr == &sched_affinity_ctrl)
			ret = nbia_set_binding(text);
		else if (attr == &sched_prio_adjusted_info)
			ret = nbia_set_priority(text);
		else
			ret = nbia_parse_classes(text, &nbia_classes);
	} else if (attr == &sched_early_upmigrate || attr == &sched_early_downmigrate)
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
	&sched_nbia_debug.attr,
	&sched_nbia_queuework_enable.attr,
	&sched_nbia_rate_tns.attr,
	&sched_nbia_rbuffer_size.attr,
	&sched_affinity_ctrl.attr,
	&sched_prio_adjusted_info.attr,
	&sched_class_persisted.attr,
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
