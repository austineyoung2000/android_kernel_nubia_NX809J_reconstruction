// SPDX-License-Identifier: GPL-2.0-only
/* NX809J vendor_boot comparison only. Included after the QTI GLINK helpers. */
#include "supply.h"
#include "callbacks.h"

struct zte_power_supply *zte_devm_power_supply_register(struct device *parent,
		const struct zte_power_supply_desc *desc, const struct power_supply_config *cfg);
void *zte_power_supply_get_drvdata(struct zte_power_supply *psy);

static int zte_battery_psy_get_prop(struct zte_power_supply *psy,
		enum zte_power_supply_property prop, union power_supply_propval *val)
{
	struct battery_chg_dev *bc = zte_power_supply_get_drvdata(psy);

	guard(mutex)(&bc->zte_lock);
	if (bc->zte_stopped)
		return -ENODEV;
	switch (prop) {
	case POWER_SUPPLY_PROP_CHARGING_ENABLED:
		val->intval = bc->charging_enabled;
		return 0;
	case POWER_SUPPLY_PROP_BATTERY_CHARGING_ENABLED:
		val->intval = bc->battery_charging_enabled;
		return 0;
	default:
		return -EINVAL;
	}
}

static int zte_battery_psy_set_prop(struct zte_power_supply *psy,
		enum zte_power_supply_property prop, const union power_supply_propval *val)
{
	struct battery_chg_dev *bc = zte_power_supply_get_drvdata(psy);
	int rc;

	guard(mutex)(&bc->zte_lock);
	if (bc->zte_stopped)
		return -ENODEV;
	if (val->intval != 0 && val->intval != 1)
		return -EINVAL;
	switch (prop) {
	case POWER_SUPPLY_PROP_CHARGING_ENABLED:
		rc = usb_psy_set_icl(bc, USB_INPUT_CURR_LIMIT, val->intval ? -1 : 49000);
		if (!rc)
			bc->charging_enabled = val->intval;
		return rc;
	case POWER_SUPPLY_PROP_BATTERY_CHARGING_ENABLED:
		rc = write_property_id(bc, &bc->psy_list[PSY_TYPE_BATTERY],
				       NX_BATT_CHG_ENABLED, val->intval ? UINT_MAX : 0);
		if (!rc)
			WRITE_ONCE(bc->battery_charging_enabled, val->intval);
		return rc;
	default:
		return -EINVAL;
	}
}

static int zte_battery_psy_prop_is_writeable(struct zte_power_supply *psy,
		enum zte_power_supply_property prop)
{
	return prop == POWER_SUPPLY_PROP_CHARGING_ENABLED ||
	       prop == POWER_SUPPLY_PROP_BATTERY_CHARGING_ENABLED;
}

static int zte_usb_psy_get_prop(struct zte_power_supply *psy,
		enum zte_power_supply_property prop, union power_supply_propval *val)
{
	struct battery_chg_dev *bc = zte_power_supply_get_drvdata(psy);
	struct psy_state *usb = &bc->psy_list[PSY_TYPE_USB];
	int id, rc;

	guard(mutex)(&bc->zte_lock);
	if (bc->zte_stopped)
		return -ENODEV;
	if (prop == POWER_SUPPLY_PROP_USB_SUSPEND)
		id = NX_USB_SUSPEND;
	else if (prop == POWER_SUPPLY_PROP_USB_PRESENT)
		id = NX_USB_PRESENT;
	else
		return -EINVAL;
	rc = read_property_id(bc, usb, id);
	if (!rc)
		val->intval = !!usb->prop[id];
	return rc;
}

static int zte_usb_psy_set_prop(struct zte_power_supply *psy,
		enum zte_power_supply_property prop, const union power_supply_propval *val)
{
	return -EINVAL;
}

static int zte_usb_psy_prop_is_writeable(struct zte_power_supply *psy,
		enum zte_power_supply_property prop)
{
	/* Stock advertises suspend as writable but rejects writes. */
	return prop == POWER_SUPPLY_PROP_USB_SUSPEND;
}

static int battery_chg_get_oem_charger_type(char *buf, const void *arg)
{
	struct battery_chg_dev *bc = (struct battery_chg_dev *)arg;
	struct psy_state *usb = &bc->psy_list[PSY_TYPE_USB];
	int rc;

	guard(mutex)(&bc->zte_lock);
	if (bc->zte_stopped)
		return -ENODEV;
	rc = read_property_id(bc, usb, NX_USB_OEM_TYPE);
	if (rc)
		return rc;
	return scnprintf(buf, PAGE_SIZE, "%d\n", (int)usb->prop[NX_USB_OEM_TYPE]);
}

static void battery_chg_update_soc_work(struct work_struct *work)
{
	struct battery_chg_dev *bc = container_of(to_delayed_work(work),
			struct battery_chg_dev, update_soc_work);
	struct psy_state *batt = &bc->psy_list[PSY_TYPE_BATTERY];
	u32 capacity;

	guard(mutex)(&bc->zte_lock);
	if (bc->zte_stopped)
		return;
	if (!read_property_id(bc, batt, BATT_CAPACITY)) {
		capacity = batt->prop[BATT_CAPACITY];
		nx_poll_properties(bc);
		if (bc->last_capacity && bc->last_capacity != capacity)
			power_supply_changed(batt->psy);
		bc->last_capacity = capacity;
	}
	queue_delayed_work(system_wq, &bc->update_soc_work,
			   msecs_to_jiffies(bc->screen_on ? 10000 : 600000));
}

static void battery_chg_screen_on_select_fcc_work(struct work_struct *work)
{
	struct battery_chg_dev *bc = container_of(to_delayed_work(work),
			struct battery_chg_dev, screen_on_select_fcc_work);

	guard(mutex)(&bc->zte_lock);
	if (!bc->zte_stopped)
		battery_psy_set_charge_current(bc, bc->curr_thermal_level);
}

static int battery_chg_set_screen_on(const char *val, const void *arg)
{
	struct battery_chg_dev *bc = (struct battery_chg_dev *)arg;
	bool on;
	int rc;

	if (kstrtobool(val, &on))
		return -EINVAL;
	guard(mutex)(&bc->screen_lock);
	scoped_guard(mutex, &bc->zte_lock) {
		if (bc->zte_stopped)
			return -ENODEV;
		rc = write_property_id(bc, &bc->psy_list[PSY_TYPE_BATTERY], NX_BATT_SCREEN_ON, on);
		if (rc)
			return rc;
	}
	/* The worker takes zte_lock. Never wait for it under that lock. */
	cancel_delayed_work_sync(&bc->screen_on_select_fcc_work);
	guard(mutex)(&bc->zte_lock);
	if (bc->zte_stopped)
		return -ENODEV;
	bc->screen_on = on;
	if (on) {
		cancel_delayed_work(&bc->update_soc_work);
		queue_delayed_work(system_wq, &bc->update_soc_work, msecs_to_jiffies(50));
	}
	queue_delayed_work(system_wq, &bc->screen_on_select_fcc_work,
			   msecs_to_jiffies(on ? 70000 : 1000));
	return 0;
}

static int battery_chg_get_screen_on(char *buf, const void *arg)
{
	struct battery_chg_dev *bc = (struct battery_chg_dev *)arg;

	guard(mutex)(&bc->zte_lock);
	if (bc->zte_stopped)
		return -ENODEV;
	return scnprintf(buf, PAGE_SIZE, "%d\n", bc->screen_on);
}

static struct zte_misc_ops screen_on_node = {
	.node_name = "screen_on",
	.get = battery_chg_get_screen_on,
	.set = battery_chg_set_screen_on,
};

static struct zte_misc_ops oem_charger_type_node = {
	.node_name = "charge_type_oem",
	.get = battery_chg_get_oem_charger_type,
};

static enum zte_power_supply_property zte_battery_props[] = {
	POWER_SUPPLY_PROP_CHARGING_ENABLED, POWER_SUPPLY_PROP_BATTERY_CHARGING_ENABLED,
};
static enum zte_power_supply_property zte_usb_props[] = {
	POWER_SUPPLY_PROP_USB_SUSPEND, POWER_SUPPLY_PROP_USB_PRESENT,
};

static const struct zte_power_supply_desc zte_batt_psy_desc = {
	.name = "zte_battery",
	.type = POWER_SUPPLY_TYPE_UNKNOWN,
	.properties = zte_battery_props,
	.num_properties = ARRAY_SIZE(zte_battery_props),
	.get_property = zte_battery_psy_get_prop,
	.set_property = zte_battery_psy_set_prop,
	.property_is_writeable = zte_battery_psy_prop_is_writeable,
};
static const struct zte_power_supply_desc zte_usb_psy_desc = {
	.name = "zte_usb",
	.type = POWER_SUPPLY_TYPE_USB,
	.properties = zte_usb_props,
	.num_properties = ARRAY_SIZE(zte_usb_props),
	.get_property = zte_usb_psy_get_prop,
	.set_property = zte_usb_psy_set_prop,
	.property_is_writeable = zte_usb_psy_prop_is_writeable,
};

static int nx_register_supplies(struct battery_chg_dev *bc, struct power_supply_config *cfg)
{
	struct zte_power_supply *psy;

	psy = zte_devm_power_supply_register(bc->dev, &zte_batt_psy_desc, cfg);
	if (IS_ERR(psy))
		return PTR_ERR(psy);
	bc->zte_battery = psy;
	psy = zte_devm_power_supply_register(bc->dev, &zte_usb_psy_desc, cfg);
	if (IS_ERR(psy))
		return PTR_ERR(psy);
	bc->zte_usb = psy;
	return 0;
}

static void nx_stop_supplies(struct battery_chg_dev *bc)
{
	mutex_lock(&bc->zte_lock);
	bc->zte_stopped = true;
	mutex_unlock(&bc->zte_lock);
	nx_zte_detach_callbacks(bc);
	cancel_delayed_work_sync(&bc->update_soc_work);
	cancel_delayed_work_sync(&bc->screen_on_select_fcc_work);
}
