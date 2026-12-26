// SPDX-License-Identifier: GPL-2.0-only
#include <sys/types.h>
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdio.h>

typedef unsigned int u32;
struct device { int refs; struct device *parent; struct device_node *of_node; };
struct device_node { int refs; };
struct of_phandle_args { struct device_node *np; };
struct zte_power_supply { struct device dev; int use_cnt; };
struct power_supply { int refs; };
union power_supply_propval { int intval; };
struct power_supply_battery_ocv_table { int ocv, capacity; };
struct power_supply_resistance_temp_table { int temp, resistance; };

static struct power_supply policy;
static struct zte_power_supply zte;
static int value, error, missing, no_data;
#define POWER_SUPPLY_PROP_AUTHENTIC 5
#define pr_info(...) ((void)0)
#define atomic_inc(p) (++*(p))
#define atomic_dec(p) (--*(p))
#define class_find_device(cls, start, key, match) \
	(missing ? NULL : (zte.dev.refs++, &zte.dev))
#define dev_get_drvdata(dev) (no_data ? NULL : &zte)
#define put_device(d) assert(--(d)->refs >= 0)
static int missing_node;
#define of_parse_phandle(node, prop, i) (missing_node ? NULL : ((node)->refs++, (node)))
#define get_device(d) ((d)->refs++)
static struct device parent;
static int visit_supplies(void *data, int (*visit)(struct device *, void *))
{
	struct device unrelated = {};
	struct device other = { .parent = &unrelated };
	int ret;

	assert(!visit(&unrelated, data));
	assert(!visit(&other, data));
	for (int i = 0; i < 3; ++i) {
		ret = visit(&zte.dev, data);
		if (ret)
			return ret;
	}
	return 0;
}
#define class_for_each_device(cls, start, data, fn) visit_supplies(data, fn)
#define of_node_put(node) assert(--(node)->refs >= 0)
#define of_parse_phandle_with_args(node, prop, cells, i, args) \
	((i) < 2 ? ((args)->np = of_parse_phandle(node, prop, i), 0) : -EINVAL)
#define power_supply_get_by_name(n) (missing ? NULL : (policy.refs++, &policy))
#define power_supply_put(p) assert(--(p)->refs >= 0)
#define power_supply_get_property(p, prop, v) ((v)->intval = value, error)
#define zte_power_supply_get_property power_supply_get_property
#include "helpers.h"

int main(void)
{
	struct device_node node = {};
	struct zte_power_supply *pair[2], *psy;
	u32 result = 0;
	struct power_supply_battery_ocv_table ocv[] = {{4200, 100}, {3200, 0}};
	struct power_supply_resistance_temp_table temp[] = {{30, 80}, {10, 120}};

	zte.dev.parent = &parent;
	assert(!zte_power_supply_get_by_phandle_array(&node, "supply", pair, 2));
	parent.of_node = &node;
	assert(zte_power_supply_get_by_phandle_array(&node, "supply", pair, 0) == -EINVAL);
	assert(zte_power_supply_get_by_phandle_array(&node, "supply", NULL, 2) == -EINVAL);
	missing_node = 1;
	assert(zte_power_supply_get_by_phandle_array(&node, "supply", pair, 2) == -ENODEV);
	missing_node = 0;
	missing = 1;
	assert(charger_policy_get_prop_by_name("policy", 5, &result) == -ENODEV);
	assert(!charger_policy_get_status());
	assert(!zte_power_supply_get_by_name("battery"));
	missing = 0;
	no_data = 1;
	assert(!zte_power_supply_get_by_name("battery"));
	assert(!zte_power_supply_get_by_phandle(&node, "supply"));
	assert(!zte_power_supply_get_by_phandle_array(&node, "supply", pair, 2));
	assert(!node.refs && !zte.dev.refs);
	no_data = 0;
	psy = zte_power_supply_get_by_phandle(&node, "supply");
	assert(psy == &zte && zte.dev.refs == 1 && !node.refs);
	zte_power_supply_put(psy);
	for (int n = 1; n <= 2; ++n) {
		assert(zte_power_supply_get_by_phandle_array(&node, "supply", pair, n) == n);
		assert(!node.refs && zte.dev.refs == n && zte.use_cnt == n);
		while (zte.use_cnt)
			zte_power_supply_put(pair[zte.use_cnt - 1]);
	}
	error = -EIO;
	value = 1;
	assert(!charger_policy_get_status());
	assert(zte_charger_policy_get_prop_by_name("battery", 5, &result) == -EIO);
	assert(!result && !policy.refs && !zte.dev.refs && !zte.use_cnt);
	error = 0;
	assert(charger_policy_get_status());
	value = 0;
	assert(!charger_policy_get_status());
	assert(!zte_charger_policy_get_prop_by_name("battery", 5, &result));
	assert(!policy.refs && !zte.dev.refs && !zte.use_cnt);
	assert(zte_power_supply_ocv2cap_simple(NULL, 1, 3700) == -EINVAL);
	assert(zte_power_supply_temp2resist_simple(temp, 0, 20) == -EINVAL);
	assert(zte_power_supply_ocv2cap_simple(ocv, 2, 3700) == 50);
	assert(zte_power_supply_temp2resist_simple(temp, 2, 20) == 100);
	puts("Supply lookup ownership, property failures, status and table tests passed");
}
