/* SPDX-License-Identifier: GPL-2.0-only */
/* Userspace stand-ins for the scheduler API. No host tasks are modified. */
typedef unsigned long long u64;
typedef unsigned int cpumask_t;
struct task_struct {
	int pid, tgid, flags, policy, pi_lock, sched_reset_on_fork;
	u64 start_boottime;
	cpumask_t cpus_mask, *user_cpus_ptr;
	unsigned int rt_priority;
};
struct callback_head { void (*func)(struct callback_head *); };
struct sched_attr { int size, sched_policy, sched_nice, sched_flags; };
static struct task_struct creator = { .pid = 23, .tgid = 21, .start_boottime = 12,
				      .cpus_mask = 255 };
static struct task_struct *current = &creator;
static struct callback_head *pending;
static unsigned int allowed_mask = 255;
static int privileged = 1, denied, refs, last_nice, calls, queue_error;
static unsigned int mock_uid = 10000;
#define task_uid(t) mock_uid
#define __kuid_val(uid) (uid)
#define WRITE_ONCE(x,y) ((x) = (y))
#define capable(c) (privileged)
#define PF_EXITING 1
#define PF_KTHREAD 2
#define PF_NO_SETAFFINITY 4
#define SCHED_NORMAL 0
#define SCHED_FIFO 1
#define SCHED_RR 2
#define SCHED_FLAG_RESET_ON_FORK 1
#define nr_cpu_ids 8
#define DEFINE_RAW_SPINLOCK(name) int name
#define raw_spin_lock_irqsave(lock,flags) do { (void)(lock); (flags) = 1; } while (0)
#define raw_spin_unlock_irqrestore(lock,flags) assert(flags)
#define get_pid_task(pid,type) mock_get(pid)
#define find_vpid(tid) (tid)
#define put_task_struct(p) (--refs)
#define cpumask_copy(d,s) (*(d) = *(s))
#define cpumask_equal(a,b) (*(a) == *(b))
#define cpuset_cpus_allowed(p,m) (*(m) = allowed_mask)
#define cpumask_and(d,a,b) (*(d) = *(a) & *(b))
#define cpumask_clear(m) (*(m) = 0)
#define cpumask_test_cpu(i,m) (*(m) & BIT(i))
#define cpumask_set_cpu(i,m) (*(m) |= BIT(i))
#define cpumask_empty(m) (!*(m))
#define kmalloc(n,flags) malloc(n)
#define kfree(p) free(p)
#define init_task_work(cb,f) ((cb)->func = (f))
#define task_work_add(t,cb,mode) (queue_error ? -1 : (pending = (cb), 0))
#define container_of(p,t,field) ((t *)(p))
#define pr_debug(...) ((void)0)

static struct task_struct *mock_get(int tid)
{
	if (tid != creator.pid)
		return NULL;
	refs++;
	return &creator;
}

static int set_cpus_allowed_ptr(struct task_struct *p, cpumask_t *m)
{
	assert(*m && !(*m & ~allowed_mask));
	if (denied)
		return -EPERM;
	p->cpus_mask = *m;
	return 0;
}

static int sched_setattr(struct task_struct *p, struct sched_attr *a)
{
	calls++;
	assert(a->sched_policy == SCHED_NORMAL);
	if (denied)
		return -EPERM;
	last_nice = a->sched_nice;
	p->policy = a->sched_policy;
	return 0;
}
