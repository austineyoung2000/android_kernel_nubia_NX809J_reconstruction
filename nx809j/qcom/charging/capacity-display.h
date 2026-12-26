// SPDX-License-Identifier: GPL-2.0-only
/* Only the reported percentage uses the temporary whole-number value. */
static int nx_display_capacity(struct battery_chg_dev *bc, u32 raw)
{
	int shown = READ_ONCE(bc->fake_soc);

	if (READ_ONCE(bc->fast_ready) && shown >= 0 && shown <= 100)
		return shown;
	return DIV_ROUND_CLOSEST(raw, 100);
}
