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
		bc->last_oem_type = usb->prop[USB_ONLINE] ? type : -EINVAL;
		return;
	}
	if (bc->last_oem_type == 7 || bat->prop[BATT_CAPACITY] > 10000)
		return;
	bc->last_oem_type = type;
	bc->discharge_held = false;
	bc->status_retries = 0;
	percent = READ_ONCE(bc->fake_soc);
	if (percent <= 0 || percent > 100)
		percent = DIV_ROUND_CLOSEST(bat->prop[BATT_CAPACITY], 100);
	if (bc->fast_capacity < 0 || bc->fast_capacity / 100 != percent) {
		get_random_bytes(&seed, sizeof(seed));
		bc->fast_capacity = min(10000, percent * 100 + (seed & 15));
	}
	bc->fast_started = nx_boot_seconds();
	pm_wakeup_dev_event(bc->dev, 1100, true);
	cancel_delayed_work(&bc->report_fast_capacity_work);
	queue_delayed_work(system_wq, &bc->report_fast_capacity_work, msecs_to_jiffies(1000));
}

/* Return the next interval in milliseconds. Zero finishes the sequence.
 * Call with fast_lock held. Never write the underlying gauge property.
 */
static unsigned int nx_capacity_step(struct battery_chg_dev *bc, int percent, int status)
{
	struct psy_state *bat = &bc->psy_list[PSY_TYPE_BATTERY];
	struct psy_state *usb = &bc->psy_list[PSY_TYPE_USB];
	int shown = READ_ONCE(bc->fake_soc);
	int whole, next;
	unsigned int delay;

	if (shown > 100)
		shown = -EINVAL;
	switch (status) {
	case POWER_SUPPLY_STATUS_NOT_CHARGING:
		if (shown < 0)
			return 0;
		if (shown == percent)
			goto release;
		return 60000;
	case POWER_SUPPLY_STATUS_DISCHARGING:
		if (shown < 0)
			return 0;
		if (shown == percent)
			goto release;
		if (shown > percent) {
			if (!bc->discharge_held) {
				bc->discharge_held = true;
				return 60000;
			}
			shown--;
			WRITE_ONCE(bc->fake_soc, shown);
			power_supply_changed(bat->psy);
			if (shown == percent)
				goto release;
		}
		return 60000;
	case POWER_SUPPLY_STATUS_CHARGING:
	case POWER_SUPPLY_STATUS_FULL:
		break;
	default:
		goto release;
	}

	if (usb->prop[NX_USB_OEM_TYPE] != 7 || !usb->prop[USB_ONLINE]) {
		bc->fast_capacity = -EINVAL;
		if (shown < 0)
			return 0;
		if (shown < percent) {
			shown++;
			WRITE_ONCE(bc->fake_soc, shown);
			if (shown == percent)
				goto release;
		}
		return percent - shown > 2 ? 30000 : 60000;
	}
	if (bc->fast_capacity < 0 || bc->fast_capacity > 10000)
		return 0;
	if (status == POWER_SUPPLY_STATUS_FULL) {
		if (bc->fast_capacity / 100 < percent)
			bc->fast_capacity++;
		whole = bc->fast_capacity / 100;
		if (whole == percent) {
			WRITE_ONCE(bc->fake_soc, -EINVAL);
			if (whole == 100) {
				send_capacity_event(bc, 10000);
				return 0;
			}
			return 1500;
		}
		if (whole != shown) {
			WRITE_ONCE(bc->fake_soc, whole);
			power_supply_changed(bat->psy);
		}
		return whole < percent ? 200 : 1500;
	}

	next = min(10000, bc->fast_capacity + 1);
	if (next / 100 > percent) {
		delay = 1500;
		power_supply_changed(bat->psy);
	} else if (next / 100 < percent) {
		bc->fast_capacity = percent * 100;
		delay = 200;
		power_supply_changed(bat->psy);
	} else {
		WRITE_ONCE(bc->fake_soc, -EINVAL);
		if (next == 10000) {
			bc->fast_capacity = next;
			send_capacity_event(bc, next);
			power_supply_changed(bat->psy);
			return 0;
		}
		if (read_property_id(bc, bat, BATT_CURR_NOW))
			return 0;
		bc->fast_capacity = next;
		delay = nx_fast_delay(bat->prop[BATT_CHG_FULL_DESIGN],
				      bat->prop[BATT_CURR_NOW]);
	}
	if (!(bc->fast_capacity % 100))
		power_supply_changed(bat->psy);
	send_capacity_event(bc, bc->fast_capacity);
	return delay;

release:
	WRITE_ONCE(bc->fake_soc, -EINVAL);
	power_supply_changed(bat->psy);
	return 0;
}

static void battery_chg_report_fast_capacity_work(struct work_struct *work)
{
	struct battery_chg_dev *bc = container_of(to_delayed_work(work),
			struct battery_chg_dev, report_fast_capacity_work);
	struct psy_state *bat = &bc->psy_list[PSY_TYPE_BATTERY];
	unsigned int delay;
	int percent, status;
	u32 raw;

	guard(mutex)(&bc->fast_lock);
	raw = READ_ONCE(bat->prop[BATT_CAPACITY]);
	if (!READ_ONCE(bc->fast_ready))
		return;
	if (atomic_read(&bc->state) != PMIC_GLINK_STATE_UP || raw > 10000)
		goto stale;
	percent = DIV_ROUND_CLOSEST(raw, 100);
	status = bat->prop[BATT_STATUS];
	if (status == POWER_SUPPLY_STATUS_CHARGING &&
	    READ_ONCE(bc->battery_charging_enabled)) {
		bc->status_retries = 0;
	} else {
		if (read_property_id(bc, bat, BATT_STATUS))
			goto stale;
		status = bat->prop[BATT_STATUS];
		if (bc->status_retries < 2)
			bc->status_retries++;
		if (status == POWER_SUPPLY_STATUS_CHARGING &&
		    !READ_ONCE(bc->battery_charging_enabled))
			status = POWER_SUPPLY_STATUS_NOT_CHARGING;
		if (status != POWER_SUPPLY_STATUS_CHARGING &&
		    READ_ONCE(bc->fake_soc) < 0 && bc->status_retries >= 2)
			return;
	}
	delay = nx_capacity_step(bc, percent, status);
	if (!delay)
		return;
	if (READ_ONCE(bc->fake_soc) < 0 && nx_boot_seconds() - bc->fast_started >= 16) {
		power_supply_changed(bat->psy);
		return;
	}
	pm_wakeup_dev_event(bc->dev, delay + 100, false);
	queue_delayed_work(system_wq, &bc->report_fast_capacity_work, msecs_to_jiffies(delay));
	return;

stale:
	/* A failed read must not strand an old percentage until unplug. */
	bc->last_oem_type = -EINVAL;
	if (READ_ONCE(bc->fake_soc) >= 0) {
		WRITE_ONCE(bc->fake_soc, -EINVAL);
		power_supply_changed(bat->psy);
	}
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
