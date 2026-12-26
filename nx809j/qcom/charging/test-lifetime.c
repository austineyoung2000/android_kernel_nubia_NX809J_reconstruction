// SPDX-License-Identifier: GPL-2.0-only
#include <stddef.h>
#include <errno.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <sched.h>
#include <callbacks.h>

#define NODE_OPS_COUNT 7
static struct zte_misc_ops node_ops_list[NODE_OPS_COUNT];
#include "mock-registry.h"
static struct zte_misc_ops nodes[7], *policy_nodes[7];
static char names[7][10];
static atomic_bool running, finish, detached;

static int blocked_get(char *buf, const void *arg)
{
	assert(arg);
	atomic_store(&running, true);
	while (!atomic_load(&finish))
		sched_yield();
	return 0;
}
static void *call(void *arg)
{
	char buf[8];

	assert(!node_call(names[0], NULL, buf));
	return NULL;
}
static void *detach(void *arg)
{
	nx_zte_detach_callbacks(arg);
	atomic_store(&detached, true);
	return NULL;
}

struct power_supply { void *drv_data; };
struct power_supply_config { void *drv_data; };
struct work_struct { int dummy; };
struct charger_policy {
	struct power_supply *policy_psy;
	struct { struct work_struct work; } probe_work;
	struct { int notifier_call; } nb;
	int *timeout_wq, *probe_wq, *ws;
	int timeout_alarm, timeout_work, attempts, retry_times;
	int raw_field_472, status, last_status, demo_sts, timeout_seconds_runtime;
	int timeout_seconds, force_discharging_sec, expired_sts, expired_mode;
	int force_discharging_sec_nanoseconds, force_discharging_start_time;
	int running_discharging, force_discharging_enable, have_power_path;
	int low_temp_status, low_temp;
	bool ready, stopping, notifier_live, callbacks_live;
};
static int fail, probe, timer, wake, notifier, retry, scheduled;
static struct power_supply supply;
DEFINE_STATIC_SRCU(policy_readers);
#define mutex_lock(x) ((void)0)
#define mutex_unlock(x) ((void)0)
#define smp_store_release(p,v) (*(p) = (v))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x) = (v))
#define power_supply_unreg_notifier(n) assert(notifier-- == 1)
#define alarm_cancel(a) (*(a) = 0)
#define cancel_delayed_work_sync(w) do { \
	if ((void *)(w) == (void *)&policy->timeout_work) { \
		scheduled = 0; policy->timeout_alarm = 1; \
	} else retry = 0; \
} while (0)
#define destroy_workqueue(q) do { \
	if ((q) == &timer) assert(!scheduled && !policy->timeout_alarm); \
	assert((*(q))-- == 1); \
} while (0)
#define wakeup_source_unregister(w) assert((*(w))-- == 1 && !timer)
#include <cleanup.h>
#define container_of(w,t,m) ((t *)((char *)(w) - offsetof(t, m)))
#define pr_info(...)
#define dev_err(...)
#define alarm_init(a,b,c) (*(a) = 0)
#define alloc_workqueue(...) (fail == 1 ? NULL : (timer++, &timer))
#define INIT_DELAYED_WORK(...)
#define wakeup_source_register(...) (fail == 2 ? NULL : (wake++, &wake))
#define charger_policy_notifier_switch 1
#define power_supply_reg_notifier(n) (fail == 3 ? -EINVAL : (notifier++, 0))
#define ARRAY_SIZE(a) 7
#define devm_power_supply_register(d,desc,cfg) (fail == 11 ? NULL : (supply.drv_data = (cfg)->drv_data, &supply))
#define IS_ERR(p) (!(p))
#define msecs_to_jiffies(v) (v)
#define queue_delayed_work(q,w,d) do { assert(*(q)); if (d == 100) scheduled++; else retry++; } while (0)
#include "probe.h"

int main(void)
{
	struct charger_policy p;
	int other = 0;
	pthread_t reader, writer;

	for (int i = 0; i < 7; i++) {
		snprintf(names[i], sizeof(names[i]), "node%d", i);
		nodes[i].node_name = node_ops_list[i].node_name = names[i];
		nodes[i].get = blocked_get;
		policy_nodes[i] = &nodes[i];
	}
	assert(!zte_misc_register_callback(&nodes[0], &p));
	assert(!pthread_create(&reader, NULL, call, NULL));
	while (!atomic_load(&running)) sched_yield();
	assert(!pthread_create(&writer, NULL, detach, &p));
	while (!atomic_load(&waiting)) sched_yield();
	assert(!atomic_load(&detached));
	atomic_store(&finish, true);
	assert(!pthread_join(reader, NULL) && !pthread_join(writer, NULL));
	assert(node_call(names[0], "1", NULL) == -EPERM);
	for (fail = 1; fail <= 11; fail++) {
		p = (struct charger_policy){ .probe_wq = &probe, .retry_times = 2 };
		probe = 1;
		if (fail >= 4 && fail <= 10)
			assert(!zte_misc_register_callback(&nodes[fail - 4], &other));
		charger_policy_probe_work(&p.probe_work.work);
		assert(retry == 1 && !timer && !wake && !notifier && !scheduled && !p.ready);
		retry = 0;
		charger_policy_probe_work(&p.probe_work.work);
		assert(!retry && p.attempts == 2 && !timer && !wake && !notifier);
		policy_stop(&p);
		assert(!probe);
		for (int i = 0; i < 7; i++)
			assert(node_ops_list[i].arg == (fail == i+4 ? &other : NULL));
		nx_zte_detach_callbacks(&other);
	}
	p = (struct charger_policy){ .probe_wq = &probe };
	probe = 1;
	charger_policy_probe_work(&p.probe_work.work);
	assert(p.ready && scheduled && wake && timer && notifier && supply.drv_data == &p);
	policy_stop(&p);
	policy_stop(&p);
	assert(!probe && !timer && !wake && !notifier && !scheduled && !supply.drv_data);
	for (int i = 0; i < 7; i++) assert(!node_ops_list[i].arg);
	puts("In-flight detach, 11 probe failures, retries and repeated teardown passed");
}
