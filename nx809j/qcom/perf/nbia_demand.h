/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef NX809J_NBIA_DEMAND_H
#define NX809J_NBIA_DEMAND_H

/* Four ordered {thread ID, minimum prediction, right shift} triples.
 * The first matching thread consumes the lookup even if its rule is inactive.
 * Keep the caller's original prediction as a floor.
 */
static inline unsigned int nbia_prediction(unsigned int prediction,
					  unsigned int tid, unsigned int enabled,
					  const unsigned int rules[12])
{
	unsigned int i, minimum, shift, boosted;

	if (!enabled || !tid)
		return prediction;

	for (i = 0; i < 12; i += 3) {
		if (rules[i] != tid)
			continue;
		minimum = rules[i + 1];
		shift = rules[i + 2];
		if (!minimum || prediction < minimum || shift < 1 || shift > 6)
			break;
		boosted = prediction + (prediction >> shift);
		if (boosted > prediction)
			return boosted;
		break;
	}
	return prediction;
}

#endif
