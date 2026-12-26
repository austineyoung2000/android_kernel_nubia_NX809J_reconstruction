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
#define ARRAY_SIZE(x) (sizeof(x) / sizeof((x)[0]))
#define PAGE_SIZE 4096
#define scnprintf snprintf
#define rcu_read_lock() (++reading)
#define rcu_read_unlock() (--reading)
#define for_each_sched_cluster(c) for (c = clusters; c < clusters + 3; c++)
#define for_each_cpu(i,m) for (i = 0; i < 9; i++) if (*(m) & BIT(i))
#define kobject_create_and_add(name,parent) (fail == 1 ? NULL : (++mock_obj.refs, &mock_obj))
#define kobject_put(o) (--(o)->refs)
#define sysfs_create_group(o,g) ((void)(g), fail == 2)
#include "test-tasks.h"
#include "nbia_sysfs.h"
#include "test-persistence.h"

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

static void run_child(struct task_struct *child)
{
	assert(pending);
	current = child;
	pending->func(pending);
	pending = NULL;
	current = &creator;
}

static void task_tests(void)
{
	struct kobj_attribute *a = &sched_affinity_ctrl, *p = &sched_prio_adjusted_info;
	struct kobj_attribute *c = &sched_class_persisted;
	cpumask_t user = 7;
	struct task_struct child = { .pid = 24, .tgid = 21, .policy = SCHED_FIFO };
	const char *empty = "[0, 0] [0, 0] [0, 0] [0, 0]\n\n";
	const char *first = "[23, 3] [0, 0] [0, 0] [0, 0]\n\n";
	const char *none = "[0, 0, 0, 0, 0] [0, 0, 0, 0, 0] [0, 0, 0, 0, 0] [0, 0, 0, 0, 0]\n\n";
	const char *rule = "[21, 23, 0, 125, 7] [0, 0, 0, 0, 0] [0, 0, 0, 0, 0] [0, 0, 0, 0, 0]\n\n";
	int i;

	privileged = 0;
	assert(a->store(&mock_obj, a, "23@3", 4) == -EPERM);
	assert(c->store(&mock_obj, c, "0@0", 3) == -EPERM);
	assert(p->store(&mock_obj, p, "0@0@0@0", 7) == -EPERM);
	privileged = 1;
	check(a, NULL, empty, true);
	check(a, "23@256", empty, false);
	check(a, "23@0", empty, false);
	denied = 1;
	assert(a->store(&mock_obj, a, "23@3", 4) == -EPERM);
	denied = 0;
	check(a, "23@3", first, true);
	assert(creator.cpus_mask == 3);
	check(a, "23@4", "[23, 4] [0, 0] [0, 0] [0, 0]\n\n", true);
	assert(creator.cpus_mask == 4);
	allowed_mask = 15;
	check(a, "0@23", empty, true);
	assert(creator.cpus_mask == 15);
	check(a, "23@16", empty, false);
	check(a, "23@3", "[0, 0] [23, 3] [0, 0] [0, 0]\n\n", true);
	creator.cpus_mask = 8;
	check(a, "0@0", empty, true);
	assert(creator.cpus_mask == 8);
	creator.cpus_mask = allowed_mask = 255;
	creator.user_cpus_ptr = &user;
	check(a, "23@8", empty, false);
	assert(a->store(&mock_obj, a, "23@3", 4) == 4);
	user = 11;
	check(a, "0@23", empty, true);
	assert(creator.cpus_mask == 3);
	creator.cpus_mask = 255;
	assert(a->store(&mock_obj, a, "23@15", 5) == 5);
	assert(creator.cpus_mask == 11);
	creator.user_cpus_ptr = NULL;
	check(a, "0@23", empty, true);
	assert(creator.cpus_mask == 11);
	creator.cpus_mask = 255;
	check(p, NULL, none, true);
	check(p, "21@23@1@125@7", none, false);
	check(p, "21@23@0@100@7", none, false);
	check(p, "21@23@0@141@7", none, false);
	check(p, "21@23@0@125@7", rule, true);
	mock_uid = 9999;
	nbia_new_task(&child);
	assert(!pending);
	mock_uid = 10000;
	child.tgid = 50;
	nbia_new_task(&child);
	assert(!pending);
	child.tgid = 21;
	creator.start_boottime++;
	nbia_new_task(&child);
	assert(!pending);
	creator.start_boottime--;
	queue_error = 1;
	nbia_new_task(&child);
	assert(!pending);
	queue_error = 0;
	nbia_new_task(&child);
	child.policy = SCHED_RR;
	run_child(&child);
	assert(!calls && child.policy == SCHED_RR);
	nbia_new_task(&child);
	child.rt_priority++;
	run_child(&child);
	assert(!calls && child.policy == SCHED_RR);
	child.policy = SCHED_FIFO;
	nbia_new_task(&child);
	check(p, "0@23@0@0@0", none, true);
	run_child(&child);
	assert(!calls && child.policy == SCHED_FIFO);
	check(p, "0@0@0@0@0", none, true);
	check(p, "21@23@0@125@7", rule, true);
	nbia_new_task(&child);
	check(p, "0@0@0@0@0", none, true);
	check(p, "21@23@0@125@7", rule, true);
	run_child(&child);
	assert(!calls && child.policy == SCHED_FIFO);
	nbia_new_task(&child);
	check(p, "21@23@0@125@7", rule, true);
	run_child(&child);
	assert(!calls && child.policy == SCHED_FIFO);
	nbia_new_task(&child);
	denied = 1;
	run_child(&child);
	assert(child.policy == SCHED_FIFO && calls == 1);
	denied = 0;
	nbia_new_task(&child);
	run_child(&child);
	assert(child.policy == SCHED_NORMAL && last_nice == 5 && calls == 2);
	nbia_new_task(&child);
	assert(!pending);
	check(p, "0@23@0@0@0", none, true);
	check(p, "0@0@0@0@0", none, true);
	for (i = 1; i <= 101; i++) {
		char input[64];
		int n = snprintf(input, sizeof(input), "21@%d@3@120@0", i);

		creator.pid = i;
		assert(p->store(&mock_obj, p, input, n) == n);
	}
	assert(nbia_records[0].rule.tid == 101);
	check(p, "0@0@0@0@0", none, true);
	assert(!nbia_records[99].rule.tid && !nbia_record_count);
	check(c, NULL, "scp_data:0.0\n\n", true);
	check(c, "21@2@Render:1:8@Main:0:120", "scp_data:21.2\n\n", true);
	check(c, "21@11", "scp_data:21.2\n\n", false);
	check(c, "21@1@Render:1:100", "scp_data:21.2\n\n", false);
	check(c, "21@1@Render:3:1", "scp_data:21.2\n\n", false);
	check(c, "21@1@ABCDEFGHIJKLMNOP:1:2", "scp_data:21.2\n\n", false);
	persistence_tests();
	assert(nbia_class_match(&nbia_classes, 21, "Render", 100, 69, 33, 32)->prio == 8);
	assert(!nbia_class_match(&nbia_classes, 21, "Render", 100, 68, 33, 32));
	assert(!nbia_class_match(&nbia_classes, 21, "Render", 100, 69, 32, 32));
	assert(!nbia_class_match(&nbia_classes, 21, "RenderX", 100, 69, 33, 32));
	assert(!nbia_class_match(&nbia_classes, 22, "Render", 100, 69, 33, 32));
	check(c, "0@0", "scp_data:0.0\n\n", true);
	assert(!refs);
}

/* Compare the read-only polling format with a fresh, empty control group.
 * Disclose counts only. An active sample is a difference, not a parse error.
 */
static int compare_capture(const char *path)
{
	struct kobj_attribute *attrs[] = {
		&sched_affinity_ctrl, &sched_class_persisted, &sched_prio_adjusted_info
	};
	const char *names[] = {
		"sched_affinity_ctrl\n", "sched_class_persisted\n", "sched_prio_adjusted_info\n"
	};
	char line[PAGE_SIZE], expected[PAGE_SIZE];
	FILE *fp = fopen(path, "r");
	unsigned int samples = 0, changed[3] = {};
	int i;

	if (!fp)
		return 2;
	if (!fgets(line, sizeof(line), fp) || !strchr(line, '\n'))
		goto invalid;
	while (fgets(line, sizeof(line), fp)) {
		if (strncmp(line, "===== ", 6) || !strstr(line, " =====\n"))
			goto invalid;
		for (i = 0; i < 3; i++) {
			if (!fgets(line, sizeof(line), fp) || strcmp(line, names[i]))
				goto invalid;
			if (!fgets(line, sizeof(line), fp) || !strchr(line, '\n') || line[0] == '\n')
				goto invalid;
			ssize_t n = attrs[i]->show(&mock_obj, attrs[i], expected);
			if (n < 2 || n >= PAGE_SIZE || expected[n - 1] != '\n' || expected[n - 2] != '\n')
				goto invalid;
			expected[n - 1] = 0;
			changed[i] += strcmp(line, expected) != 0;
			/* Second sysfs newline and the collector's echo. */
			if (fgetc(fp) != '\n' || fgetc(fp) != '\n')
				goto invalid;
		}
		samples++;
	}
	if (ferror(fp) || !samples)
		goto invalid;
	fclose(fp);
	printf("%u samples, differing readouts: affinity %u, persistence %u, priority %u\n",
	       samples, changed[0], changed[1], changed[2]);
	return !!(changed[0] || changed[1] || changed[2]);
invalid:
	fclose(fp);
	fprintf(stderr, "Incomplete polling record near sample %u\n", samples + 1);
	return 2;
}

int main(int argc, char **argv)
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
	if (argc == 2)
		return compare_capture(argv[1]);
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
	assert(ARRAY_SIZE(nbia_attrs) == 12 && !nbia_attrs[11]);
	check(&sched_nbia_debug, NULL, "0", true);
	check(&sched_nbia_debug, "2", "0", false);
	check(&sched_nbia_queuework_enable, NULL, "1", true);
	check(&sched_nbia_queuework_enable, "-1", "1", false);
	check(&sched_nbia_rate_tns, NULL, "0", true);
	check(&sched_nbia_rate_tns, "1000000000", "1000000000", true);
	check(&sched_nbia_rate_tns, "1000000001", "1000000000", false);
	check(&sched_nbia_rbuffer_size, NULL, "10000", true);
	check(&sched_nbia_rbuffer_size, "0", "10000", false);
	check(&sched_nbia_rbuffer_size, "10001", "10000", false);
	check(&sched_nbia_rbuffer_size, "1", "1", true);
	task_tests();
	puts("NBIA control and task tests passed");
}
