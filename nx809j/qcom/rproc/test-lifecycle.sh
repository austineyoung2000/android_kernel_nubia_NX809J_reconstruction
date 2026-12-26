#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Compile selected staged C functions against host-only kernel service mocks.
set -eu
stage=${1:?Pass the built SYSMON directory}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
{
cat <<'C'
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <limits.h>
#define BIT(i) (1UL << (i))
#define HZ 250
#define RPROC_RUNNING 2
struct rproc { int state; };
struct qcom_sysmon { bool ack; };
struct qcom_q6v5 { struct rproc *rproc; bool running; int stop_bit; };
static int events, completion;
#define qcom_sysmon_shutdown_acked(s) ((s)->ack)
#define qcom_smem_state_update_bits(s,m,v) update(m,v)
#define wait_for_completion_timeout(c,t) wait_stop(t)
static void update(unsigned long mask, unsigned long value)
{
	assert(mask == BIT(7));
	assert((events == 0 && value == mask) || (events == 2 && !value));
	events++;
}
static int wait_stop(int ticks)
{
	assert(events++ == 1 && ticks == 1250);
	return completion;
}

struct device { int id, refs, vote, attached, pm_domain; };
struct qcom_adsp { struct device *dev; };
static int fail, count;
static struct device pool[3];
#define IS_ERR_OR_NULL(d) (!(d))
#define PTR_ERR(d) ((d) ? -EIO : 0)
#define IS_ERR(d) ((d) == (void *)-1)
#define pm_runtime_enable(d) ((d)->refs++)
#define pm_runtime_disable(d) ((d)->refs--)
#define pm_runtime_put(d) assert(--(d)->refs == 0)
#define pm_runtime_put_noidle(d) pm_runtime_put(d)
#define dev_pm_genpd_set_performance_state(d,v) ((d)->vote=(v))
#define dev_pm_domain_detach(d,p) assert(--(d)->attached == 0)
static int pm_runtime_get_sync(struct device *d)
{
	assert(!d->refs && d->vote == INT_MAX);
	d->refs++;
	return d->id == fail ? -EIO : 0;
}
static struct device *dev_pm_domain_attach_by_name(struct device *d, char *name)
{
	int i = count++;
	assert(i < 3);
	if (i == fail)
		return NULL;
	pool[i].id = i;
	assert(!pool[i].attached++);
	return &pool[i];
}
C
sed -n '/^int qcom_q6v5_request_stop(/,/^}/p' "$stage/drivers/remoteproc/qcom_q6v5.c"
sed -n '/^static .* adsp_pds_.*(/,/^}/p' "$stage/drivers/remoteproc/qcom_q6v5_pas.c"
cat <<'C'
static void power_tests(void)
{
	struct device dev = {0}, *pds[3];
	struct qcom_adsp adsp = {&dev};
	char *names[4] = {0};
	assert(!adsp_pds_attach(&dev, pds, NULL));
	for (int n = 0; n <= 3; n++) {
		if (n)
			names[n-1] = "pd";
		for (int i = -1; i < n; i++) {
			count = 0;
			fail = i;
			int ret = adsp_pds_attach(&dev, pds, names);
			assert(ret == (i < 0 ? n : -ENODATA));
			if (i < 0) {
				for (int j = -1; j < n; j++) {
					fail = j;
					assert(adsp_pds_enable(&adsp, pds, n) == (j < 0 ? 0 : -EIO));
					if (j < 0)
						adsp_pds_disable(&adsp, pds, n);
					for (int k = 0; k < n; k++)
						assert(!pool[k].refs && !pool[k].vote);
				}
				adsp_pds_detach(&adsp, pds, n);
			}
			for (int k = 0; k < 3; k++)
				assert(!pool[k].attached);
		}
	}
	dev.pm_domain = 1;
	assert(adsp_pds_attach(&dev, pds, names) == 1 && dev.refs == 1);
	adsp_pds_detach(&adsp, pds, 1);
	assert(!dev.refs);
}
#define __init
#define __exit
#define pr_info(...)
#define pr_debug(...)
#define pr_err(...)
#define THIS_MODULE 1
struct subsystem_stats {
	void *dev, *dev_class;
	struct { int owner; } sysmon_cdev;
};
static struct subsystem_stats g_subsystem_stats;
static struct { void *debugfs_dir, *debugfs_master_adsp_stats, *debugfs_master_cdsp_stats; } g_sysmon_stats;
enum resource { DEBUG = 1, CDSP, ADSP, REGION, CDEV, CLASS, DEVICE };
static unsigned int held;
static int acquire(int id)
{
	assert(!(held & BIT(id)));
	if (fail == id)
		return -EIO;
	held |= BIT(id);
	return 0;
}
static void release(int id)
{
	assert(held & BIT(id));
	held &= ~BIT(id);
}
static int dsp(const char *name)
{
	if (!strcmp(name,"master_cdsp_stats"))
		return CDSP;
	assert(!strcmp(name,"master_adsp_stats"));
	return ADSP;
}
#define debugfs_create_dir(...) (acquire(DEBUG) ? NULL : (void *)1)
#define debugfs_create_file(...) ((void *)1)
#define debugfs_remove_recursive(...) release(DEBUG)
#define proc_create(n,m,p,o) ((m) == 0 && !(p) && !acquire(dsp(n)))
#define remove_proc_entry(n,p) release(dsp(n))
#define alloc_chrdev_region(...) acquire(REGION)
#define unregister_chrdev_region(...) release(REGION)
#define cdev_init(...)
#define cdev_add(...) acquire(CDEV)
#define cdev_del(...) release(CDEV)
#define class_create(...) (acquire(CLASS) ? (void *)-1 : (void *)1)
#define class_destroy(...) release(CLASS)
#define device_create(...) (acquire(DEVICE) ? (void *)-1 : (void *)1)
#define device_destroy(...) release(DEVICE)
C
sed -n '/^static int __init sysmon_stats_init(/,/^}/p; /^static void __exit sysmon_stats_exit(/,/^}/p' "$stage/drivers/soc/qcom/sysmon_subsystem_stats.c"
cat <<'C'
int main(void)
{
	for (int i = 0; i < 8; i++) {
		struct rproc rp = {i & 2};
		struct qcom_sysmon mon = {i & 1};
		struct qcom_q6v5 q = {&rp, true, 7};
		bool handshake = !mon.ack && rp.state == RPROC_RUNNING;
		events = 0;
		completion = i & 4;
		assert(qcom_q6v5_request_stop(&q, &mon) ==
		       (handshake && !completion ? -ETIMEDOUT : 0));
		assert(!q.running && events == (handshake ? 3 : 0));
	}
	power_tests();
	for (fail = 0; fail <= DEVICE; fail++) {
		int ret = sysmon_stats_init();
		if (!fail) {
			assert(!ret && held == 0xfe);
			sysmon_stats_exit();
		} else {
			assert(ret == (fail <= ADSP ? -ENOMEM : -EIO));
		}
		assert(!held);
	}
	puts("PASS 8 stop paths, 0-3 power domains and rollback, stats teardown and 7 init failures");
}
C
} >"$tmp/test.c"
gcc -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all "$tmp/test.c" -o "$tmp/test"
"$tmp/test"
