// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include "safg_math.h"

int main(void)
{
	unsigned long u, s, tests = 0;

	assert(safg_util(16000000, 10000000, 1024, 3200000, true) == 512);
	assert(safg_util(8000000, 10000000, 1024, 3200000, false) == 256);
	assert(safg_util(0, 9000000, 1024, 1024000, true) == 2);
	assert(safg_util(0, 9000000, 1024, 1024000, false) == 0);
	assert(!safg_util(100, 0, 1024, 3200000, true));
	assert(!safg_util(100, 8000001, 1024, 0, true));
	assert(safg_policy_util(600, 700, 250, 1, 90, 100) == 700);
	assert(safg_policy_util(700, 600, 250, 1, 90, 100) == 700);
	assert(safg_policy_util(600, 700, 250, 2, 90, 100) == 600);
	assert(safg_policy_util(600, 2048, 250, 3, 90, 100) == 1024);
	assert(safg_policy_util(600, 700, 250, 4, 90, 100) == 375);
	assert(safg_policy_util(600, 700, 250, 4, 90, 20) == 480);
	assert(safg_policy_util(600, 700, 250, 5, 90, 20) == 475);
	assert(safg_policy_util(600, 100, 250, 5, 90, 20) == 0);
	assert(safg_policy_util(600, 700, 250, 4, -1, 100) == 600);
	assert(safg_policy_util(600, 700, 250, 4, 90, 101) == 600);
	for (u = 0; u <= 1024; u++)
		for (s = 0; s <= 1025; s++) {
			unsigned long cut = (s > 1024 ? 1024 : s) * 9 / 10;
			unsigned long expected = u > cut ? u - cut : 0;

			assert(safg_policy_util(u, 0, s, 4, 90, 100) == expected);
			tests++;
		}
	printf("%lu policy 4 combinations plus boundary checks passed\n", tests);
	return 0;
}
