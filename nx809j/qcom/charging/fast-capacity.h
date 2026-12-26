// SPDX-License-Identifier: GPL-2.0-only
/* Reporting only. Keep fractional values out of the gauge and charge policy. */
/* ssoc_full and rsoc_full double as battery and USB polling bitmaps. */
static void nx_poll_properties(struct battery_chg_dev *bc)
{
	int group, id;

	for (group = 0; group < 2; group++) {
		struct psy_state *pst = &bc->psy_list[group ? PSY_TYPE_USB : PSY_TYPE_BATTERY];
		u32 mask = READ_ONCE(bc->poll_mask[group]);

		for (id = 0; id < 32 && id < pst->prop_count; id++) {
			if (!(mask & (1U << id)))
				continue;
			if (read_property_id(bc, pst, id))
				return;
		}
	}
}

static s64 nx_boot_seconds(void)
{
	struct timespec64 now;

	ktime_get_boottime_ts64(&now);
	return now.tv_sec;
}

static void send_capacity_event(struct battery_chg_dev *bc, int hundredths)
{
	char value[64];
	char *env[] = { value, NULL };

	snprintf(value, sizeof(value), "capacity=%d", hundredths);
	kobject_uevent_env(&bc->dev->kobj, KOBJ_CHANGE, env);
}

static unsigned int nx_fast_delay(u32 design_uah, u32 current_ua)
{
	u32 ma = current_ua / 1000;
	u32 mah = design_uah / 1000;

	/* The stock ARM64 unsigned divide produces zero for a zero divisor. */
	return clamp_t(u32, ma ? mah * 360 / ma : 0, 120, 500);
}

static void battery_chg_update_prop_work(struct work_struct *work)
{
	struct battery_chg_dev *bc = container_of(work, struct battery_chg_dev, update_prop_work);
	struct psy_state *usb = &bc->psy_list[PSY_TYPE_USB];
	struct psy_state *bat = &bc->psy_list[PSY_TYPE_BATTERY];
	int percent, type;
	u8 seed;

	guard(mutex)(&bc->fast_lock);
	if (!READ_ONCE(bc->fast_ready) ||
	    atomic_read(&bc->state) != PMIC_GLINK_STATE_UP)
		return;
	if (read_property_id(bc, usb, NX_USB_OEM_TYPE) ||
	    read_property_id(bc, bat, BATT_CAPACITY) ||
	    read_property_id(bc, bat, BATT_STATUS) ||
	    read_property_id(bc, bat, BATT_CURR_NOW))
		return;

	nx_poll_properties(bc);
	type = usb->prop[NX_USB_OEM_TYPE];
	if (!usb->prop[USB_ONLINE] || type != 7) {
		bc->last_oem_type = type;
		return;
	}
	if (bc->last_oem_type == 7 || bat->prop[BATT_CAPACITY] > 10000)
		return;
	bc->last_oem_type = type;
	percent = DIV_ROUND_CLOSEST(bat->prop[BATT_CAPACITY], 100);
	if (bc->fast_capacity / 100 != percent) {
		get_random_bytes(&seed, sizeof(seed));
		bc->fast_capacity = min(10000, percent * 100 + (seed & 15));
	}
	bc->fast_started = nx_boot_seconds();
	pm_wakeup_dev_event(bc->dev, 1100, true);
	cancel_delayed_work(&bc->report_fast_capacity_work);
	queue_delayed_work(system_wq, &bc->report_fast_capacity_work, msecs_to_jiffies(1000));
}

static void battery_chg_report_fast_capacity_work(struct work_struct *work)
{
	struct battery_chg_dev *bc = container_of(to_delayed_work(work),
			struct battery_chg_dev, report_fast_capacity_work);
	struct psy_state *usb = &bc->psy_list[PSY_TYPE_USB];
	struct psy_state *bat = &bc->psy_list[PSY_TYPE_BATTERY];
	unsigned int delay;
	int percent, status, next;

	guard(mutex)(&bc->fast_lock);
	if (!READ_ONCE(bc->fast_ready) ||
	    atomic_read(&bc->state) != PMIC_GLINK_STATE_UP ||
	    !usb->prop[USB_ONLINE] || usb->prop[NX_USB_OEM_TYPE] != 7 ||
	    bat->prop[BATT_CAPACITY] > 10000 || bc->fast_capacity < 0)
		return;
	percent = DIV_ROUND_CLOSEST(bat->prop[BATT_CAPACITY], 100);
	if (bat->prop[BATT_STATUS] != POWER_SUPPLY_STATUS_CHARGING ||
	    !READ_ONCE(bc->battery_charging_enabled)) {
		if (read_property_id(bc, bat, BATT_STATUS))
			return;
	}
	status = bat->prop[BATT_STATUS];
	if (status == POWER_SUPPLY_STATUS_FULL) {
		if (bc->fast_capacity / 100 < percent)
			bc->fast_capacity++;
		if (bc->fast_capacity == 10000) {
			send_capacity_event(bc, 10000);
			return;
		}
		delay = bc->fast_capacity / 100 < percent ? 200 : 1500;
	} else if (status == POWER_SUPPLY_STATUS_CHARGING &&
		   READ_ONCE(bc->battery_charging_enabled)) {
		next = min(10000, bc->fast_capacity + 1);
		if (next / 100 > percent) {
			/* Wait at xx.99 for the next whole gauge reading. */
			delay = 1500;
			power_supply_changed(bat->psy);
		} else if (next / 100 < percent) {
			bc->fast_capacity = percent * 100;
			delay = 200;
			power_supply_changed(bat->psy);
		} else {
			bc->fast_capacity = next;
			if (next == 10000) {
				send_capacity_event(bc, next);
				power_supply_changed(bat->psy);
				return;
			}
			if (read_property_id(bc, bat, BATT_CURR_NOW))
				return;
			delay = nx_fast_delay(bat->prop[BATT_CHG_FULL_DESIGN],
					      bat->prop[BATT_CURR_NOW]);
		}
		if (!(bc->fast_capacity % 100))
			power_supply_changed(bat->psy);
		send_capacity_event(bc, bc->fast_capacity);
	} else {
		return;
	}
	if (nx_boot_seconds() - bc->fast_started >= 16) {
		power_supply_changed(bat->psy);
		return;
	}
	pm_wakeup_dev_event(bc->dev, delay + 100, false);
	queue_delayed_work(system_wq, &bc->report_fast_capacity_work, msecs_to_jiffies(delay));
}

/* Close the notification gate before joining both producers. Never wait for
 * GLINK work under state_sem, since the response callback needs a reader.
 */
static void nx_stop_fast_capacity(struct battery_chg_dev *bc)
{
	down_write(&bc->state_sem);
	WRITE_ONCE(bc->fast_ready, false);
	up_write(&bc->state_sem);
	cancel_work_sync(&bc->update_prop_work);
	cancel_delayed_work_sync(&bc->report_fast_capacity_work);
}
