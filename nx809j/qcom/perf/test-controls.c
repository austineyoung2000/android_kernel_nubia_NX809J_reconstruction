// SPDX-License-Identifier: GPL-2.0-only
/* Host harness. Supply empty linux/{kobject,sysfs}.h in a temporary include path. */
#define _GNU_SOURCE
#include <assert.h>
#include <ctype.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static char *strim(char *s)
{
	size_t n = strlen(s);

	while (n && isspace((unsigned char)s[n - 1]))
		s[--n] = 0;
	while (isspace((unsigned char)*s))
		s++;
	return s;
}

static int kstrtoint(char *s, int base, int *out)
{
	char *end;
	long n = strtol(s, &end, base);

	if (end == s || *end || n > INT_MAX || n < INT_MIN)
		return -EINVAL;
	*out = n;
	return 0;
}

static int kstrtouint(char *s, int base, unsigned int *out)
{
	int n;

	if (kstrtoint(s, base, &n) || n < 0)
		return -EINVAL;
	*out = n;
	return 0;
}

struct kobject { int refs; };
struct attribute { int mode; };
struct kobj_attribute {
	struct attribute attr;
	ssize_t (*show)(struct kobject *, struct kobj_attribute *, char *);
	ssize_t (*store)(struct kobject *, struct kobj_attribute *, const char *, size_t);
};
struct attribute_group { struct attribute **attrs; };
struct walt_sched_cluster { unsigned int cpus; };
static struct walt_sched_cluster clusters[] = {{15}, {48}, {192}};
static int num_sched_clusters = 3, fail, locked, reading;
static struct kobject mock_obj;
#define __ATTR(name,mode,show,store) {{mode},show,store}
#define DEFINE_MUTEX(m) int m
#define mutex_lock(m) do { assert(!locked); locked = 1; (void)(m); } while (0)
#define mutex_unlock(m) do { assert(locked); locked = 0; } while (0)
#define READ_ONCE(x) (x)
#define BIT(n) (1U << (n))
#define PAGE_SIZE 4096
#define scnprintf snprintf
#define rcu_read_lock() (++reading)
#define rcu_read_unlock() (--reading)
#define for_each_sched_cluster(c) for (c = clusters; c < clusters + 3; c++)
#define for_each_cpu(i,m) for (i = 0; i < 9; i++) if (*(m) & BIT(i))
#define kobject_create_and_add(name,parent) (fail == 1 ? NULL : (++mock_obj.refs, &mock_obj))
#define kobject_put(o) (--(o)->refs)
#define sysfs_create_group(o,g) ((void)(g), fail == 2)
#include "nbia_sysfs.h"

static void check(struct kobj_attribute *a, const char *input, const char *expected, bool ok)
{
	char buf[PAGE_SIZE];
	ssize_t n;

	assert(a->attr.mode == 0664);
	if (input) {
		n = a->store(&mock_obj, a, input, strlen(input));
		assert(n == (ok ? (ssize_t)strlen(input) : -EINVAL));
	}
	n = a->show(&mock_obj, a, buf);
	assert(n == (ssize_t)strlen(expected) && !strcmp(expected, buf));
	assert(!reading && !locked);
}

int main(void)
{
	const char *zero = " 0 0 0 0 0 0 0 0\n";
	const char *up = " 11 11 11 11 22 22 0 0\n";
	struct kobj_attribute *timer = &sched_class_persisted_active_tms;
	struct kobj_attribute *debug = &sched_class_persisted_debug;
	struct kobj_attribute *u = &sched_early_upmigrate;
	struct kobj_attribute *d = &sched_early_downmigrate;

	for (fail = 2; fail >= 0; fail--) {
		nbia_controls_init();
		assert(mock_obj.refs == !fail);
	}
	check(timer, NULL, "32000000", true);
	check(debug, NULL, "0", true);
	check(u, NULL, zero, true);
	check(d, NULL, zero, true);
	check(timer, "60000", "60000000000", true);
	check(timer, "60001", "60000000000", false);
	check(timer, "-1", "60000000000", false);
	check(timer, "0", "0", true);
	check(timer, "32\n", "32000000", true);
	check(debug, "1", "1", true);
	check(debug, "2", "1", false);
	check(debug, "0", "0", true);
	check(u, "11@22\n", up, true);
	check(u, "99", up, true);
	check(u, "1@-1", up, false);
	check(u, "1@2@3@4", up, false);
	check(u, "1@bad", up, false);
	check(u, "1@2147483648", up, false);
	check(d, NULL, zero, true);
	clusters[1].cpus = 31;
	check(u, "1@2", up, false);
	clusters[1].cpus = 256;
	check(u, "1@2", up, false);
	num_sched_clusters = 1;
	check(u, "1@2", up, false);
	puts("NBIA control tests passed");
}
