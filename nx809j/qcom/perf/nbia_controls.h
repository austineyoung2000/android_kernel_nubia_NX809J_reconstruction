/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef NX809J_NBIA_CONTROLS_H
#define NX809J_NBIA_CONTROLS_H

/* Called under nbia_lock. These are separate from Qualcomm's WALT margins. */
struct nbia_controls {
	int up[8];
	int down[8];
	unsigned long long active_ns;
	unsigned int debug;
};

static int nbia_parse_clusters(char *text, int values[3])
{
	char *part;
	int i;

	for (i = 0; i < 3; i++) {
		part = strsep(&text, "@");
		if (!part) {
			values[i] = 0;
			continue;
		}
		if (kstrtoint(strim(part), 10, &values[i]) || values[i] < 0)
			return -EINVAL;
	}
	return text ? -EINVAL : 0;
}

static int nbia_set_scalar(struct nbia_controls *state, bool debug, char *text)
{
	unsigned int value;

	if (kstrtouint(strim(text), 10, &value))
		return -EINVAL;
	if (debug) {
		if (value > 1)
			return -EINVAL;
		state->debug = value;
	} else {
		if (value > 60000)
			return -EINVAL;
		state->active_ns = value * 1000000ULL;
	}
	return 0;
}

static int nbia_expand(int dst[8], const int values[3],
		       const unsigned int masks[3], unsigned int levels)
{
	unsigned int i, cpu, used = 0;

	if (levels > 3)
		return -EINVAL;
	for (i = 0; i < levels; i++) {
		if ((masks[i] & ~255U) || (masks[i] & used))
			return -EINVAL;
		used |= masks[i];
	}
	for (i = 0; i < levels; i++)
		for (cpu = 0; cpu < 8; cpu++)
			if (masks[i] & (1U << cpu))
				dst[cpu] = values[i];
	return 0;
}
#endif
