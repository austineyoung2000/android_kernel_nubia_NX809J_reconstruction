// SPDX-License-Identifier: GPL-2.0-only
#ifndef NX_ZTE_SUPPLY_H
#define NX_ZTE_SUPPLY_H

#include <linux/leds.h>
#include <linux/thermal.h>
#include <linux/power_supply.h>
#include "properties.h"

struct zte_power_supply;

struct zte_power_supply_desc {
	const char *name;
	enum power_supply_type type;
	enum power_supply_usb_type *usb_types;
	size_t num_usb_types;
	enum zte_power_supply_property *properties;
	size_t num_properties;
	int (*get_property)(struct zte_power_supply *psy, enum zte_power_supply_property psp, union power_supply_propval *val);
	int (*set_property)(struct zte_power_supply *psy, enum zte_power_supply_property psp, const union power_supply_propval *val);
	int (*property_is_writeable)(struct zte_power_supply *psy, enum zte_power_supply_property psp);
	void (*external_power_changed)(struct zte_power_supply *psy);
	void (*set_charged)(struct zte_power_supply *psy);
	bool no_thermal;
	int use_for_apm;
};

struct zte_power_supply {
	const struct zte_power_supply_desc *desc;
	char **supplied_to;
	size_t num_supplicants;
	char **supplied_from;
	size_t num_supplies;
	struct device_node *of_node;
	void *drv_data;
	struct device dev;
	struct work_struct changed_work;
	struct delayed_work deferred_register_work;
	spinlock_t changed_lock;
	bool changed;
	bool initialized;
	bool removing;
	atomic_t use_cnt;
#ifdef CONFIG_THERMAL
	struct thermal_zone_device *tzd;
	struct thermal_cooling_device *tcd;
#endif
#ifdef CONFIG_LEDS_TRIGGERS
	struct led_trigger *charging_full_trig;
	char *charging_full_trig_name;
	struct led_trigger *charging_trig;
	char *charging_trig_name;
	struct led_trigger *full_trig;
	char *full_trig_name;
	struct led_trigger *online_trig;
	char *online_trig_name;
	struct led_trigger *charging_blink_full_solid_trig;
	char *charging_blink_full_solid_trig_name;
#endif
};

struct zte_power_supply *zte_power_supply_get_by_name(const char *name);
void zte_power_supply_put(struct zte_power_supply *psy);
int zte_power_supply_get_property(struct zte_power_supply *psy,
				 enum zte_power_supply_property psp,
				 union power_supply_propval *val);
int zte_power_supply_set_property(struct zte_power_supply *psy,
				 enum zte_power_supply_property psp,
				 const union power_supply_propval *val);
#endif
