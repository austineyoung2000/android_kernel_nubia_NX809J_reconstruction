// SPDX-License-Identifier: GPL-2.0-only
/* NX809J msm_show_resume_irq private implementation, included once. */
#include <linux/cgroup.h>
#include <linux/cred.h>
#include <linux/slab.h>
#include <linux/workqueue.h>
#include <trace/hooks/binder.h>
#include <trace/hooks/signal.h>
#include "binder_internal.h"

/* Mirror kernel/cgroup/legacy_freezer.c. Fail closed on a layout change. */
struct nx_freezer {
	struct cgroup_subsys_state css;
	unsigned int state;
};

static_assert(offsetof(struct nx_freezer, state) == 0xd8);
static_assert(offsetof(struct task_struct, cgroups) == 0xb38);
static_assert(offsetof(struct css_set, subsys[freezer_cgrp_id]) == 0x28);
static_assert(offsetof(struct css_set, dfl_cgrp) == 0x50);
static_assert(offsetof(struct cgroup, freezer.freeze) == 0x770);
static_assert(offsetof(struct task_struct, pid) == 0x708);
static_assert(offsetof(struct task_struct, real_cred) == 0x8f8);
static_assert(offsetof(struct cred, uid) == 8);
static_assert(offsetof(struct binder_proc, tsk) == 0x48);
static_assert(offsetof(struct binder_proc, alloc.free_async_space) == 0x228);
static_assert(offsetof(struct binder_transaction_data, flags) == 0x14);

struct unfreeze_event {
	const char *reason;
	unsigned int uid, pid;
	struct work_struct work;
};

static int state = 1;
static struct device *dev;
static struct workqueue_struct *unfreeze_eventqueue;

bool cgroup_freezing(struct task_struct *task)
{
	struct nx_freezer *f;
	bool freezing;

	rcu_read_lock();
	f = container_of(task_css(task, freezer_cgrp_id), struct nx_freezer, css);
	freezing = READ_ONCE(f->state) & 0xe;
	rcu_read_unlock();
	return freezing;
}

/* Caller holds rcu_read_lock across the css_set and cgroup reads. */
bool cgroup_is_cgroup2_freezing(struct task_struct *task);
noinline bool cgroup_is_cgroup2_freezing(struct task_struct *task)
{
	struct cgroup *cg = task_dfl_cgroup(task);

	return cg && READ_ONCE(cg->freezer.freeze);
}

static inline bool unified_freezing(struct task_struct *task)
{
	bool freezing;

	rcu_read_lock();
	freezing = cgroup_is_cgroup2_freezing(task);
	rcu_read_unlock();
	return freezing;
}

static void sendevent_handler(struct work_struct *work)
{
	struct unfreeze_event *e = container_of(work, struct unfreeze_event, work);
	const char *reason = e->reason;
	unsigned int uid = e->uid;
	char buf[100] = {};
	char *env[] = { buf, NULL };

	if (e->pid)
		snprintf(buf, sizeof(buf), "%sUID=%u:%u", reason, uid, e->pid);
	else
		snprintf(buf, sizeof(buf), "%sUID=%u", reason, uid);
	kobject_uevent_env(&dev->kobj, KOBJ_CHANGE, env);
	kfree(e);
	pr_info("have send event uid is %u, reason is %s\n", uid, reason);
}

static inline bool unfreeze_enabled(void)
{
	if (READ_ONCE(state))
		return true;
	pr_err("cgroup event module state is %d, not send uevent!!!\n", 0);
	return false;
}

/* Each producer has its own allocation tag. Work owns the private payload. */
static __always_inline void queue_unfreeze(struct unfreeze_event *e,
		const char *reason, unsigned int uid, unsigned int pid)
{
	if (!e) {
		pr_err("send event malloc workqueue data is error!!!\n");
		return;
	}
	e->reason = reason;
	e->uid = uid;
	e->pid = pid;
	INIT_WORK(&e->work, sendevent_handler);
	queue_work(unfreeze_eventqueue, &e->work);
}

/* Match the vendor KCFI prototypes. Neither helper modifies the reason. */
void send_unfreeze_event_withpid(char *reason, unsigned int uid, unsigned int pid);
void send_unfreeze_event(char *reason, unsigned int uid);

void send_unfreeze_event_withpid(char *reason,
				 unsigned int uid, unsigned int pid)
{
	pr_info("Need send event uid is %u, reason is %s\n", uid, reason);
	if (unfreeze_enabled())
		queue_unfreeze(kzalloc(sizeof(struct unfreeze_event), GFP_ATOMIC),
			       reason, uid, pid);
}

void send_unfreeze_event(char *reason, unsigned int uid)
{
	if (unfreeze_enabled())
		queue_unfreeze(kzalloc(sizeof(struct unfreeze_event), GFP_ATOMIC),
			       reason, uid, 0);
}

static void signal_catch_for_freeze(void *data, int sig, struct task_struct *killer,
				    struct task_struct *dst)
{
	if (!dst)
		return;
	if (sig == SIGQUIT || sig == SIGABRT || sig == SIGKILL || sig == SIGSEGV) {
		if (cgroup_freezing(dst)) {
			send_unfreeze_event_withpid("KILL", task_uid(dst).val, dst->pid);
			pr_warn("send_unfreeze_event signal = %d  %d  %d \n",
				sig, task_uid(dst).val, dst->pid);
		} else if (unified_freezing(dst)) {
			send_unfreeze_event("KILL", task_uid(dst).val);
			pr_warn("send_unfreeze_event cgroup2 signal = %d  %d  %d\n",
				sig, task_uid(dst).val, dst->pid);
		}
	}
	if (sig == SIGSTOP || sig == SIGTSTP || sig == SIGINT)
		pr_warn("SIGSTOP SIGTSTP SIGINT signal = %d  %d  %d\n",
			sig, task_uid(dst).val, dst->pid);
}

static void binder_catch_for_freeze_notify(void *data, struct binder_proc *proc,
		struct binder_transaction *t, struct task_struct *thread,
		bool pending_async, bool sync)
{
	if (proc && proc->tsk && task_uid(proc->tsk).val > 10000 && sync &&
	    (unified_freezing(proc->tsk) || cgroup_freezing(proc->tsk)))
		send_unfreeze_event("BINDER", task_uid(proc->tsk).val);
}

static void binder_trans_for_freeze_notify(void *data, struct binder_proc *target,
		struct binder_proc *proc, struct binder_thread *thread,
		struct binder_transaction_data *tr)
{
	size_t space;

	if (!target || !target->tsk || !tr || task_uid(target->tsk).val <= 10000 ||
	    !(tr->flags & TF_ONE_WAY) ||
	    !(unified_freezing(target->tsk) || cgroup_freezing(target->tsk)))
		return;
	space = READ_ONCE(target->alloc.free_async_space);
	if (space <= 51200) {
		pr_warn("send_unfreeze_event uid=%d  insufficient free_async_mem=%d\n",
			task_uid(target->tsk).val, (int)space);
		send_unfreeze_event("BINDER", task_uid(target->tsk).val);
	}
}

static ssize_t send(struct device *device, struct device_attribute *attr,
		    const char *buf, size_t count)
{
	int enabled;
	char *env[2];
	char msg[100] = {};

	snprintf(msg, sizeof(msg), "UID=%s", buf);
	enabled = READ_ONCE(state);
	env[0] = msg;
	env[1] = NULL;
	if (enabled) {
		send_unfreeze_event("KILL", 1000);
		kobject_uevent_env(&dev->kobj, KOBJ_CHANGE, env);
	} else {
		pr_err("cgroup event module state is %d, not send uevent!!!\n", 0);
	}
	pr_info("send unfreeze event %s\n", msg);
	return count;
}

static ssize_t unfreeze_show_state(struct device *device,
		struct device_attribute *attr, char *buf)
{
	/* Regular sysfs attributes receive a cleared page from sysfs_kf_seq_show.
	 * Preserve the vendor 10-byte formatting limit and full reported count.
	 */
	pr_info("show unfreeze event state is %d\n", READ_ONCE(state));
	return snprintf(buf, 10, "%d\n", READ_ONCE(state));
}

static ssize_t unfreeze_set_state(struct device *device,
		struct device_attribute *attr, const char *buf, size_t count)
{
	int value;

	if (!kstrtoint(buf, 10, &value))
		WRITE_ONCE(state, value);
	pr_info("set unfreeze event state is %d\n", READ_ONCE(state));
	return count;
}

static DEVICE_ATTR(test, 0644, NULL, send);
static DEVICE_ATTR(state, 0644, unfreeze_show_state, unfreeze_set_state);
static struct attribute *unfreeze_event_attr[] = {
	&dev_attr_test.attr, &dev_attr_state.attr, NULL,
};
static const struct attribute_group unfreeze_event_attr_group = {
	.attrs = unfreeze_event_attr,
};
static struct class unfreeze_event_class = { .name = "cpufreezer" };
