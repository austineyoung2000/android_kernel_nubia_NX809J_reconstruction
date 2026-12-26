/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef NX809J_NBIA_TASKS_H
#define NX809J_NBIA_TASKS_H
#include <linux/capability.h>
#include <linux/cpuset.h>
#include <linux/task_work.h>
#include <uapi/linux/sched/types.h>

struct nbia_bound {
	int tid, mask;
	u64 born;
	cpumask_t original, applied, user;
	bool has_user;
};

struct nbia_record {
	struct nbia_priority rule;
	u64 born, generation;
};

static struct nbia_bound nbia_bindings[NBIA_SLOTS];
static struct nbia_record nbia_records[NBIA_SLOTS];
static unsigned int nbia_next_binding, nbia_next_record;
static struct nbia_class_table nbia_classes;
static DEFINE_RAW_SPINLOCK(nbia_record_lock);
static unsigned int nbia_record_count;
/* Never reset on clear. Reusing a slot must invalidate its old callbacks. */
static u64 nbia_generation;

static struct task_struct *nbia_get_task(int tid)
{
	struct task_struct *p;

	rcu_read_lock();
	p = get_pid_task(find_vpid(tid), PIDTYPE_PID);
	rcu_read_unlock();
	return p;
}

static void nbia_mask_snapshot(struct task_struct *p, struct nbia_bound *snap)
{
	unsigned long flags;

	raw_spin_lock_irqsave(&p->pi_lock, flags);
	cpumask_copy(&snap->original, &p->cpus_mask);
	snap->has_user = !!p->user_cpus_ptr;
	if (snap->has_user)
		cpumask_copy(&snap->user, p->user_cpus_ptr);
	raw_spin_unlock_irqrestore(&p->pi_lock, flags);
}

/* A new user request can leave the effective cpuset intersection unchanged. */
static bool nbia_owns_mask(const struct nbia_bound *snap, const struct nbia_bound *b)
{
	return snap->has_user == b->has_user &&
	       (!snap->has_user || cpumask_equal(&snap->user, &b->user)) &&
	       cpumask_equal(&snap->original, &b->applied);
}

/* Never set the early-hook skip flag. A later authorized user mask wins. */
static int nbia_unbind(struct nbia_bound *b)
{
	struct task_struct *p;
	struct nbia_bound seen = {};
	cpumask_t allowed;
	int ret = 0;

	if (!b->tid)
		return 0;
	p = nbia_get_task(b->tid);
	if (p) {
		if (p->start_boottime == b->born &&
		    !(READ_ONCE(p->flags) & (PF_EXITING | PF_NO_SETAFFINITY | PF_KTHREAD))) {
			nbia_mask_snapshot(p, &seen);
			if (nbia_owns_mask(&seen, b)) {
				cpuset_cpus_allowed(p, &allowed);
				if (seen.has_user)
					cpumask_and(&allowed, &allowed, &seen.user);
				if (cpumask_and(&allowed, &allowed, &b->original))
					ret = set_cpus_allowed_ptr(p, &allowed);
				else
					ret = -EINVAL;
			}
		}
		put_task_struct(p);
	}
	if (!ret)
		*b = (struct nbia_bound){};
	return ret;
}

static int nbia_set_binding(char *text)
{
	struct nbia_bound next = {}, *slot;
	struct task_struct *p;
	cpumask_t allowed, desired;
	int i, ret, cpu;
	bool adding;

	ret = nbia_pair(text, &next.tid, &next.mask);
	if (ret)
		return ret;
	if (!next.tid) {
		for (i = 0; i < NBIA_SLOTS; i++) {
			slot = &nbia_bindings[i];
			if (!next.mask || slot->tid == next.mask) {
				ret = nbia_unbind(slot);
				if (ret)
					return ret;
			}
		}
		return 0;
	}
	p = nbia_get_task(next.tid);
	if (!p)
		return -ESRCH;
	ret = -EPERM;
	if (READ_ONCE(p->flags) & (PF_EXITING | PF_KTHREAD | PF_NO_SETAFFINITY))
		goto out;
	next.born = p->start_boottime;
	for (i = 0; i < NBIA_SLOTS; i++)
		if (nbia_bindings[i].tid == next.tid)
			break;
	adding = i == NBIA_SLOTS;
	slot = &nbia_bindings[adding ? nbia_next_binding : i];
	nbia_mask_snapshot(p, &next);
	if (!adding && next.born == slot->born &&
	    nbia_owns_mask(&next, slot))
		cpumask_copy(&next.original, &slot->original);
	cpuset_cpus_allowed(p, &allowed);
	if (next.has_user)
		cpumask_and(&allowed, &allowed, &next.user);
	cpumask_clear(&desired);
	for (cpu = 0; cpu < 8 && cpu < nr_cpu_ids; cpu++)
		if ((next.mask & BIT(cpu)) && cpumask_test_cpu(cpu, &allowed) &&
		    cpumask_test_cpu(cpu, &next.original))
			cpumask_set_cpu(cpu, &desired);
	ret = -EINVAL;
	if (cpumask_empty(&desired))
		goto out;
	if (adding) {
		ret = nbia_unbind(slot);
		if (ret)
			goto out;
	}
	ret = set_cpus_allowed_ptr(p, &desired);
	if (!ret) {
		cpumask_copy(&next.applied, &desired);
		*slot = next;
		if (adding)
			nbia_next_binding = (nbia_next_binding + 1) % NBIA_SLOTS;
	}
out:
	put_task_struct(p);
	return ret;
}

static int nbia_set_priority(char *text)
{
	struct nbia_record next = {};
	struct task_struct *p;
	unsigned long flags;
	int i, ret = nbia_priority_parse(text, &next.rule);

	if (ret)
		return ret;
	if (next.rule.pid) {
		p = nbia_get_task(next.rule.tid);
		if (!p)
			return -ESRCH;
		next.born = p->start_boottime;
		if (p->tgid != next.rule.pid || p->pid != next.rule.tid ||
		    (READ_ONCE(p->flags) & (PF_EXITING | PF_KTHREAD)))
			ret = -EINVAL;
		put_task_struct(p);
		if (ret)
			return ret;
	}
	raw_spin_lock_irqsave(&nbia_record_lock, flags);
	if (!next.rule.tid) {
		memset(nbia_records, 0, sizeof(nbia_records));
		nbia_next_record = 0;
		WRITE_ONCE(nbia_record_count, 0);
	} else {
		for (i = 0; i < NBIA_SLOTS; i++)
			if (nbia_records[i].rule.tid == next.rule.tid)
				break;
		if (i == NBIA_SLOTS && next.rule.pid) {
			i = nbia_next_record;
			nbia_next_record = (i + 1) % NBIA_SLOTS;
		}
		if (i < NBIA_SLOTS) {
			unsigned int count = nbia_record_count;

			if (nbia_records[i].rule.tid)
				count--;
			next.generation = ++nbia_generation;
			nbia_records[i] = next.rule.pid ? next : (struct nbia_record){};
			WRITE_ONCE(nbia_record_count, count + !!next.rule.pid);
		}
	}
	raw_spin_unlock_irqrestore(&nbia_record_lock, flags);
	return 0;
}

struct nbia_restore {
	struct callback_head cb;
	int nice, slot;
	unsigned int policy, rt_priority;
	u64 generation;
};

static void nbia_restore_child(struct callback_head *cb)
{
	struct nbia_restore *work = container_of(cb, struct nbia_restore, cb);
	unsigned long flags;
	bool active;
	struct sched_attr attr = {
		.size = sizeof(attr),
		.sched_policy = SCHED_NORMAL,
		.sched_nice = work->nice,
	};

	/* Recheck at dispatch, then release the lock before entering the scheduler. */
	raw_spin_lock_irqsave(&nbia_record_lock, flags);
	active = nbia_records[work->slot].generation == work->generation &&
		 nbia_records[work->slot].rule.pid == current->tgid;
	raw_spin_unlock_irqrestore(&nbia_record_lock, flags);
	if (active && !(current->flags & (PF_EXITING | PF_KTHREAD)) &&
	    READ_ONCE(current->policy) == work->policy &&
	    READ_ONCE(current->rt_priority) == work->rt_priority &&
	    __kuid_val(task_uid(current)) >= 10000) {
		if (current->sched_reset_on_fork)
			attr.sched_flags = SCHED_FLAG_RESET_ON_FORK;
		if (sched_setattr(current, &attr))
			pr_debug("nbia: child class restore declined\n");
	}
	kfree(work);
}

static void nbia_new_task(struct task_struct *child)
{
	struct nbia_restore *work;
	unsigned long flags;
	int i, nice = 0;
	u64 generation = 0;
	unsigned int policy = READ_ONCE(child->policy);

	if (!READ_ONCE(nbia_record_count) ||
	    (policy != SCHED_FIFO && policy != SCHED_RR) ||
	    (child->flags & PF_KTHREAD) || __kuid_val(task_uid(child)) < 10000)
		return;
	raw_spin_lock_irqsave(&nbia_record_lock, flags);
	for (i = 0; i < NBIA_SLOTS; i++) {
		const struct nbia_record *r = &nbia_records[i];

		if (r->born == current->start_boottime &&
		    !nbia_child_nice(&r->rule, child->tgid, current->pid, policy, &nice)) {
			generation = r->generation;
			break;
		}
	}
	raw_spin_unlock_irqrestore(&nbia_record_lock, flags);
	if (i == NBIA_SLOTS)
		return;
	work = kmalloc(sizeof(*work), GFP_ATOMIC);
	if (!work)
		return;
	work->slot = i;
	work->generation = generation;
	work->nice = nice;
	work->policy = policy;
	work->rt_priority = READ_ONCE(child->rt_priority);
	init_task_work(&work->cb, nbia_restore_child);
	if (task_work_add(child, &work->cb, TWA_RESUME))
		kfree(work);
}
#endif
