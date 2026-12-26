// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <limits.h>
#include <stdio.h>
#include "nbia_demand.h"

int main(void)
{
	unsigned int rules[12] = { 0 };
	unsigned int i, shift, pred, cases = 0;

	assert(nbia_prediction(512, 0, 1, rules) == 512);
	for (i = 0; i < 12; i += 3) {
		rules[i] = 42;
		rules[i + 1] = 128;
		for (shift = 0; shift <= 7; ++shift) {
			rules[i + 2] = shift;
			for (pred = 0; pred <= 1024; ++pred) {
				unsigned int expected = pred;

				if (pred >= 128 && shift >= 1 && shift <= 6)
					expected += pred / (1U << shift);
				assert(nbia_prediction(pred, 42, 1, rules) == expected);
				assert(nbia_prediction(pred, 42, 0, rules) == pred);
				assert(nbia_prediction(pred, 41, 1, rules) == pred);
				++cases;
			}
		}
		rules[i] = 0;
	}
	rules[0] = rules[3] = 42;
	rules[2] = 1;
	rules[5] = 2;
	assert(nbia_prediction(512, 42, 1, rules) == 768);
	rules[1] = 0;
	assert(nbia_prediction(512, 42, 1, rules) == 512);
	rules[1] = 128;
	assert(nbia_prediction(UINT_MAX, 42, 1, rules) == UINT_MAX);
	printf("%u prediction cases plus boundary checks passed\n", cases);
	return 0;
}
