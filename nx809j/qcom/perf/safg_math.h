/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef NX809J_SAFG_MATH_H
#define NX809J_SAFG_MATH_H

/* ARM64 counters in cycles, elapsed time in ns and frequencies in kHz. */
static inline unsigned long safg_util(unsigned long delta, unsigned long elapsed,
				      unsigned long capacity, unsigned long limit, bool core)
{
	if (!elapsed || !limit)
		return 0;
	if (!delta && core)
		return 2000UL * capacity / limit;
	return (delta * 1000000UL / elapsed) * capacity / limit;
}

static inline unsigned long safg_policy_util(unsigned long util, unsigned long normal,
					     unsigned long stall, int policy,
					     int reduction, int max_reduction)
{
	unsigned long cut, bound;

	if (normal > 1024)
		normal = 1024;
	if (stall > 1024)
		stall = 1024;
	if (reduction < 0 || reduction > 100 || max_reduction < 0 || max_reduction > 100)
		return util;
	cut = stall * reduction / 100;
	bound = util * max_reduction / 100;
	switch (policy) {
	case 1:
		return normal > util ? normal : util;
	case 3:
		return normal;
	case 4:
		return util - (cut < bound ? cut : bound);
	case 5:
		return normal > cut ? normal - cut : 0;
	default:
		return util;
	}
}
#endif
