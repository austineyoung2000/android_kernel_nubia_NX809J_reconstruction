// SPDX-License-Identifier: GPL-2.0-only
/* NX809J vendor_boot zte_misc, .data offsets 0 and 0x24. */
static int nx_pack_vendor(char *buf, const char *input)
{
	static const int ids[] = { 2, 3, 4, 17, 10, 12, 15, 20, 20 };
	static const int kohm[] = { 10, 20, 33, 82, 180, 240, 330, 430, 470 };
	int value, i, vendor = 0;

	if (kstrtoint(input, 10, &value))
		return -1;
	value /= 1000;
	if (value < kohm[0] * 91 / 100 ||
	    value > kohm[ARRAY_SIZE(kohm) - 1] * 109 / 100)
		return -1;
	/* Only the first eight entries are compared. The ninth bounds the range. */
	for (i = 0; i < ARRAY_SIZE(kohm) - 1; i++) {
		if (value > kohm[i] * 91 / 100 && value < kohm[i] * 109 / 100) {
			vendor = ids[i];
			break;
		}
	}
	return snprintf(buf, PAGE_SIZE, "%2d", vendor);
}

static ssize_t battery_module_pack_vendor_get(char *buf)
{
	/* This stock build zeroes the input and supplies no resistance reading. */
	char reading[10] = {};

	return nx_pack_vendor(buf, reading);
}
