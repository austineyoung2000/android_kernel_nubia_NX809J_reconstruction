/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef NX809J_NBIA_RULES_H
#define NX809J_NBIA_RULES_H

#define NBIA_SLOTS 100
#define NBIA_NAMES 10

struct nbia_priority {
	int pid, tid, policy, prio, mask;
};

struct nbia_class_rule {
	char comm[16];
	int policy, prio;
};

struct nbia_class_table {
	int pid, count;
	struct nbia_class_rule rules[NBIA_NAMES];
};

static int nbia_number(char *part, int *value)
{
	return !part || kstrtoint(strim(part), 10, value) || *value < 0 ? -EINVAL : 0;
}

static int nbia_pair(char *text, int *tid, int *mask)
{
	char *first = strsep(&text, "@");

	if (nbia_number(first, tid) || nbia_number(text, mask))
		return -EINVAL;
	if (*tid && (!*mask || *mask > 255))
		return -EINVAL;
	return 0;
}

static int nbia_priority_parse(char *text, struct nbia_priority *p)
{
	int fields[5] = {};
	int i;

	for (i = 0; i < 5 && text; i++)
		if (nbia_number(strsep(&text, "@"), &fields[i]))
			return -EINVAL;
	if (i < 4 || text)
		return -EINVAL;
	*p = (struct nbia_priority){fields[0], fields[1], fields[2], fields[3], fields[4]};
	if (!p->pid)
		return p->policy || p->prio || p->mask ? -EINVAL : 0;
	if (!p->tid || (p->policy != 0 && p->policy != 3 && p->policy != 7) ||
	    p->prio <= 100 || p->prio > 140 || p->mask > 255)
		return -EINVAL;
	return 0;
}

static int nbia_parse_classes(char *text, struct nbia_class_table *out)
{
	struct nbia_class_table next = {};
	int i;

	if (nbia_number(strsep(&text, "@"), &next.pid) ||
	    nbia_number(strsep(&text, "@"), &next.count) ||
	    next.count > NBIA_NAMES || (!next.pid && next.count))
		return -EINVAL;
	for (i = 0; i < next.count; i++) {
		struct nbia_class_rule *rule = &next.rules[i];
		char *entry = strsep(&text, "@");
		char *name;
		size_t len;

		if (!entry)
			return -EINVAL;
		name = strim(strsep(&entry, ":"));
		len = strlen(name);
		if (!len || len >= sizeof(rule->comm) ||
		    nbia_number(strsep(&entry, ":"), &rule->policy) ||
		    nbia_number(entry, &rule->prio) || rule->policy > 2 ||
		    rule->prio > (rule->policy ? 99 : 140))
			return -EINVAL;
		memcpy(rule->comm, name, len + 1);
	}
	if (text)
		return -EINVAL;
	*out = next;
	return 0;
}

/* The reference contains this decision path but no verified wakeup registration.
 * Keep it available to host tests without creating a new RT promotion path.
 */
static inline const struct nbia_class_rule *
nbia_class_match(const struct nbia_class_table *table, int pid, const char *comm,
		 unsigned long long now, unsigned long long arrival,
		 unsigned long long runtime, unsigned long long window)
{
	int i;

	if (!pid || pid != table->pid || arrival > now ||
	    now - arrival >= window || runtime <= window)
		return NULL;
	for (i = 0; i < table->count; i++)
		if (!strcmp(comm, table->rules[i].comm))
			return &table->rules[i];
	return NULL;
}

static inline int nbia_child_nice(const struct nbia_priority *p, int tgid,
				  int creator, int policy, int *nice)
{
	if (!p->pid || p->pid != tgid || p->tid != creator ||
	    (policy != 1 && policy != 2))
		return -EINVAL;
	*nice = p->prio < 140 ? p->prio - 120 : 19;
	return 0;
}
#endif
