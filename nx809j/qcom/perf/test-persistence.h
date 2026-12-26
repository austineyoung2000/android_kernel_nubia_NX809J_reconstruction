/* SPDX-License-Identifier: GPL-2.0-only */
/* Host-only replay of q_scp_work and scp_work. No scheduler calls. */
enum scp_state { SCP_NEW, SCP_MATCH, SCP_MISS, SCP_RELEASE };
struct scp_sample {
	enum scp_state state;
	u64 stamp, arrival, runtime;
	int tgid, policy, prio, static_prio, saved;
	const char *comm;
};

static bool scp_rt(int policy)
{
	return policy == SCHED_FIFO || policy == SCHED_RR;
}

static const struct nbia_class_rule *
scp_replay(struct scp_sample *t, int waker_group, bool both_apps,
	   u64 stamp, u64 now, u64 window)
{
	const struct nbia_class_rule *rule;
	bool same = stamp && stamp == t->stamp;

	if (!both_apps || waker_group != t->tgid)
		return NULL;
	if (!nbia_classes.pid || t->tgid != nbia_classes.pid) {
		if (t->state != SCP_MATCH && t->state != SCP_RELEASE)
			return NULL;
		t->state = SCP_RELEASE;
	} else if (same) {
		if (t->state == SCP_MISS || (t->state == SCP_MATCH && scp_rt(t->policy)))
			return NULL;
	} else if (t->state == SCP_MATCH) {
		t->state = SCP_RELEASE;
	} else if (t->state == SCP_MISS) {
		t->state = SCP_NEW;
	}
	if (t->state == SCP_RELEASE) {
		if (t->prio >= 100 && t->static_prio >= 100) {
			t->state = SCP_NEW;
			t->stamp = 0;
		}
		return NULL;
	}
	rule = nbia_class_match(&nbia_classes, t->tgid, t->comm, now,
				t->arrival, t->runtime, window);
	if (t->state == SCP_NEW) {
		t->stamp = stamp;
		t->state = rule ? SCP_MATCH : SCP_MISS;
	} else if (t->arrival > now || now - t->arrival >= window || t->runtime <= window) {
		t->stamp = stamp;
		t->state = SCP_MISS;
	}
	if (!rule || scp_rt(t->policy))
		return NULL;
	t->saved = t->static_prio;
	return rule;
}

static int scp_child_priority(const struct scp_sample *parent, int child_policy)
{
	if (parent->state == SCP_MATCH && scp_rt(parent->policy) && scp_rt(child_policy))
		return parent->saved;
	return 0;
}

static void persistence_tests(void)
{
	struct scp_sample t = { .arrival = 69, .runtime = 32, .tgid = 21,
				.prio = 125, .static_prio = 125, .comm = "Render" };
	int a, b;

	assert(!scp_replay(&t, 20, true, 1, 100, 32));
	assert(!scp_replay(&t, 21, false, 1, 100, 32));
	assert(t.state == SCP_NEW);
	assert(!scp_replay(&t, 21, true, 1, 100, 32));
	assert(t.state == SCP_MISS);
	t.runtime++;
	assert(!scp_replay(&t, 21, true, 1, 100, 32));
	assert(scp_replay(&t, 21, true, 2, 100, 32) == &nbia_classes.rules[0]);
	assert(t.state == SCP_MATCH && t.saved == 125);
	for (a = 0; a <= 7; a++) {
		t.policy = a;
		for (b = 0; b <= 7; b++)
			assert(scp_child_priority(&t, b) ==
			       ((a == 1 || a == 2) && (b == 1 || b == 2) ? 125 : 0));
	}
	t.policy = SCHED_RR;
	t.prio = 80;
	assert(!scp_replay(&t, 21, true, 2, 150, 32));
	assert(t.state == SCP_MATCH);
	assert(!scp_replay(&t, 21, true, 3, 150, 32));
	assert(t.state == SCP_RELEASE && !scp_child_priority(&t, SCHED_FIFO));
	t.policy = SCHED_NORMAL;
	t.prio = 125;
	assert(!scp_replay(&t, 21, true, 3, 150, 32));
	assert(t.state == SCP_NEW && !t.stamp);
	puts("Persistence replay passed, including 64 parent/child class pairs");
}
