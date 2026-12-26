// SPDX-License-Identifier: GPL-2.0-only
/* NX809J vendor_boot thermal limits, in microamps, ten entries per bank. */
static const u32 array_100w[] = {
	16000000, 13000000, 10000000, 8000000, 6000000,
	4000000, 3000000, 2000000, 1000000, 800000,
	13000000, 10000000, 8000000, 6000000, 4000000,
	3000000, 2000000, 1500000, 1000000, 800000,
	16000000, 10000000, 8000000, 6000000, 4000000,
	3000000, 2000000, 1500000, 1000000, 800000,
	13000000, 8000000, 6000000, 4000000, 3000000,
	2000000, 1500000, 1500000, 1000000, 800000,
};

static const u32 array_80w[] = {
	13000000, 11000000, 9000000, 7000000, 6000000,
	4000000, 3000000, 1500000, 800000, 800000,
	12000000, 10000000, 8000000, 5000000, 4000000,
	2000000, 1500000, 1500000, 800000, 800000,
};

static u32 nx_bank_limit(int count, int level, bool screen, bool wireless, u32 dt_limit)
{
	const u32 *bank;
	int index;

	if (level <= 0 || level > count)
		return dt_limit;
	if (count == 40)
		bank = array_100w;
	else if (count == 20)
		bank = array_80w;
	else
		return dt_limit;

	/* Never spill a thermal request into the next bank or raise a DT limit. */
	index = min(level, 10) - 1;
	if (screen)
		index += 10;
	if (wireless && count == 40)
		index += 20;
	return min(bank[index], dt_limit);
}
