// SPDX-License-Identifier: GPL-2.0-only
/* Both user interfaces share the same state and GLINK error handling. */
static ssize_t nx_class_show(const struct class *c, const struct class_attribute *attr,
			     char *buf);
static ssize_t nx_class_store(const struct class *c, const struct class_attribute *attr,
			      const char *buf, size_t count);

#define NX_CLASS_RW(name) static struct class_attribute class_attr_##name = \
	__ATTR(name, 0644, nx_class_show, nx_class_store)
#define NX_CLASS_RO(name) static struct class_attribute class_attr_##name = \
	__ATTR(name, 0444, nx_class_show, NULL)

NX_CLASS_RW(charging_enabled);
NX_CLASS_RW(battery_charging_enabled);
NX_CLASS_RW(screen_is_on);
NX_CLASS_RO(oem_charger_type);
NX_CLASS_RO(usb_suspend);
NX_CLASS_RO(usb_present);

static ssize_t nx_class_show(const struct class *c, const struct class_attribute *attr,
			     char *buf)
{
	struct battery_chg_dev *bc = container_of(c, struct battery_chg_dev, battery_class);
	union power_supply_propval val;
	int rc;

	if (attr == &class_attr_screen_is_on)
		return battery_chg_get_screen_on(buf, bc);
	if (attr == &class_attr_oem_charger_type)
		return battery_chg_get_oem_charger_type(buf, bc);
	if (attr == &class_attr_usb_suspend || attr == &class_attr_usb_present)
		rc = zte_usb_psy_get_prop(bc->zte_usb, attr == &class_attr_usb_suspend ?
			POWER_SUPPLY_PROP_USB_SUSPEND : POWER_SUPPLY_PROP_USB_PRESENT, &val);
	else if (attr == &class_attr_charging_enabled || attr == &class_attr_battery_charging_enabled)
		rc = zte_battery_psy_get_prop(bc->zte_battery, attr == &class_attr_charging_enabled ?
			POWER_SUPPLY_PROP_CHARGING_ENABLED : POWER_SUPPLY_PROP_BATTERY_CHARGING_ENABLED, &val);
	else
		return -EINVAL;
	if (rc)
		return rc;
	return scnprintf(buf, PAGE_SIZE, "%d\n", val.intval);
}

static ssize_t nx_class_store(const struct class *c, const struct class_attribute *attr,
			      const char *buf, size_t count)
{
	struct battery_chg_dev *bc = container_of(c, struct battery_chg_dev, battery_class);
	union power_supply_propval val;
	bool on;
	int rc;

	if (attr == &class_attr_screen_is_on) {
		rc = battery_chg_set_screen_on(buf, bc);
	} else {
		if (attr != &class_attr_charging_enabled && attr != &class_attr_battery_charging_enabled)
			return -EINVAL;
		if (kstrtobool(buf, &on))
			return -EINVAL;
		val.intval = on;
		rc = zte_battery_psy_set_prop(bc->zte_battery, attr == &class_attr_charging_enabled ?
			POWER_SUPPLY_PROP_CHARGING_ENABLED : POWER_SUPPLY_PROP_BATTERY_CHARGING_ENABLED, &val);
	}
	if (rc)
		return rc;
	return count;
}

/* The numeric IDs are firmware properties, not Linux power_supply enums. */
struct nx_field {
	struct class_attribute attr;
	int supply;
	u32 id;
};

static int nx_short_command(struct battery_chg_dev *bc, u32 opcode, u32 value)
{
	struct nx_short_msg msg = {
		.hdr = { .owner = MSG_OWNER_BC, .type = MSG_TYPE_REQ_RESP, .opcode = opcode },
		.value = value,
	};

	return battery_chg_write(bc, &msg, sizeof(msg), BC_WAIT_TIME_MS);
}

static ssize_t nx_field_show(const struct class *c, const struct class_attribute *attr,
			     char *buf)
{
	struct battery_chg_dev *bc = container_of(c, struct battery_chg_dev, battery_class);
	const struct nx_field *field = container_of(attr, struct nx_field, attr);
	struct psy_state *pst;
	int rc;
	u32 value;

	guard(mutex)(&bc->zte_lock);
	if (bc->zte_stopped)
		return -ENODEV;
	if (field->supply < 0) {
		if (field->id == NX_ADSP_DEBUG)
			value = bc->adsp_debug;
		else {
			rc = nx_short_command(bc, NX_RESISTANCE, 0);
			if (rc)
				return rc;
			value = READ_ONCE(bc->resistance_id);
		}
	} else {
		pst = &bc->psy_list[field->supply];
		if (field->id >= pst->prop_count)
			return -EINVAL;
		rc = read_property_id(bc, pst, field->id);
		if (rc)
			return rc;
		if (field->id == 35 || field->id == 36)
			value = READ_ONCE(bc->poll_mask[field->id - 35]);
		else
			value = pst->prop[field->id];
	}
	return scnprintf(buf, PAGE_SIZE, "%d\n", (int)value);
}

static ssize_t nx_field_store(const struct class *c, const struct class_attribute *attr,
			      const char *buf, size_t count)
{
	struct battery_chg_dev *bc = container_of(c, struct battery_chg_dev, battery_class);
	const struct nx_field *field = container_of(attr, struct nx_field, attr);
	struct psy_state *pst;
	int rc, mode;
	u32 value;

	if (field->id == 37) {
		rc = kstrtoint(buf, 0, &mode);
		if (rc)
			return rc;
		value = mode;
	} else {
		rc = kstrtouint(buf, 10, &value);
		if (rc)
			return rc;
	}
	guard(mutex)(&bc->zte_lock);
	if (bc->zte_stopped)
		return -ENODEV;
	if (field->supply < 0) {
		if (field->id != NX_ADSP_DEBUG)
			return -EINVAL;
		rc = nx_short_command(bc, NX_ADSP_DEBUG, value);
		if (!rc)
			bc->adsp_debug = value;
	} else {
		pst = &bc->psy_list[field->supply];
		if (field->id >= pst->prop_count)
			return -EINVAL;
		rc = write_property_id(bc, pst, field->id, value);
		if (!rc && (field->id == 35 || field->id == 36))
			WRITE_ONCE(bc->poll_mask[field->id - 35], value);
	}
	if (rc)
		return rc;
	return count;
}

#define NX_FIELD(name, mode, supply_id, prop) \
	static struct nx_field class_attr_##name = { \
		.attr = __ATTR(name, mode, ((mode) & 0444) ? nx_field_show : NULL, \
			       ((mode) & 0200) ? nx_field_store : NULL), \
		.supply = supply_id, .id = prop, \
	}
#define NX_BATTERY(name, mode, prop) NX_FIELD(name, mode, PSY_TYPE_BATTERY, prop)
#define NX_WIRELESS(name, mode, prop) NX_FIELD(name, mode, PSY_TYPE_WLS, prop)

NX_BATTERY(battery_type, 0444, 29);
NX_BATTERY(chip_type, 0444, 30);
NX_BATTERY(typec_cc_orientation, 0444, 32);
NX_BATTERY(recharge_soc, 0644, 33);
NX_BATTERY(smb139x_state, 0444, 34);
NX_BATTERY(ssoc_full, 0644, 35);
NX_BATTERY(rsoc_full, 0644, 36);
NX_BATTERY(charge_mode, 0644, 37);
NX_BATTERY(batt_pmic_temp, 0444, 39);
NX_BATTERY(batt_smb139x_temp1, 0444, 40);
NX_BATTERY(batt_smb139x_temp2, 0444, 41);
NX_BATTERY(battery_cycle, 0644, 42);
NX_BATTERY(skin_temp, 0644, 43);
NX_BATTERY(hsoh_time, 0444, 45);
NX_BATTERY(soh_hltime, 0444, 46);
NX_BATTERY(reset_sohinfo, 0200, 47);
NX_BATTERY(cis_level, 0444, 48);
NX_BATTERY(expan_level, 0444, 49);
NX_BATTERY(deta_vbat_2s, 0444, 50);
NX_BATTERY(enable_otg, 0644, 44);
NX_FIELD(resistance_id, 0444, -1, NX_RESISTANCE);
NX_FIELD(adsp_debug, 0644, -1, NX_ADSP_DEBUG);
NX_WIRELESS(wls_vout, 0644, 11);
NX_WIRELESS(wls_iout, 0444, 12);
NX_WIRELESS(wls_vrect, 0444, 13);
NX_WIRELESS(wls_dietemp, 0444, 14);
NX_WIRELESS(wls_boost_state, 0444, 15);
NX_WIRELESS(wls_boost_vout, 0444, 16);
NX_WIRELESS(wls_boost_iout, 0444, 17);
NX_WIRELESS(wls_boost_vrect, 0444, 18);
NX_WIRELESS(wls_boost_dietemp, 0444, 19);
NX_WIRELESS(wls_boost_connect, 0444, 20);
NX_WIRELESS(wls_en, 0644, 21);
