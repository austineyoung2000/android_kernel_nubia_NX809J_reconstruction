// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <callbacks.h>
struct zte_power_supply;
struct desc {
	const char *name;
	void (*external_power_changed)(struct zte_power_supply *);
};
struct zte_power_supply {
	bool removing;
	struct desc *desc;
	const char **supplied_from, **supplied_to;
	size_t num_supplies, num_supplicants;
};
struct device { struct zte_power_supply *supply; };
#define dev_get_drvdata(d) ((d)->supply)
static int notices;
static void notify(struct zte_power_supply *psy) { notices++; }

struct charger_policy {
	int ready, status, policy_disabled, demo_sts, expired_sts, running_discharging;
};
struct power_supply { struct charger_policy *policy; };
enum power_supply_property {
	UNKNOWN, POWER_SUPPLY_PROP_PRESENT = 3,
	POWER_SUPPLY_PROP_ONLINE, POWER_SUPPLY_PROP_AUTHENTIC
};
union power_supply_propval { int intval; };
static int usb, queued;
#define power_supply_get_drvdata(psy) ((psy)->policy)
#define charger_policy_check_usb_present(policy) usb
#define queue_delayed_work(q,w,d) do { assert((d) == 100); queued++; } while (0)
#define msecs_to_jiffies(ms) (ms)
#define pr_info(...)
static struct zte_misc_ops node_ops_list[] = { { .node_name = "policy_enable" } };
#define NODE_OPS_COUNT 1
#include "mock-registry.h"
#define guard(t) (void)
#define policy_readers node_readers
#define supply_readers node_readers
#define READ_ONCE(x) (x)
#define policy_data power_supply_get_drvdata
#define smp_load_acquire(p) (*(p))
#include "policy.h"

static int read_policy(char *buf, const void *arg)
{
	const struct charger_policy *p = arg;

	buf[0] = p->policy_disabled ? '0' : '1';
	buf[1] = 0;
	return 1;
}

static int write_policy(const char *val, const void *arg)
{
	struct charger_policy *p = (struct charger_policy *)arg;

	if (strcmp(val, "1"))
		return -EINVAL;
	p->policy_disabled = 0;
	return 0;
}

static void release_policy(void *arg)
{
	assert(arg != NULL);
}

int main(void)
{
	struct charger_policy p = {};
	struct power_supply psy = {};
	union power_supply_propval v = {};
	char buf[2];
	struct zte_misc_ops cb = {
		.node_name = "policy_enable", .arg = &p,
		.get = read_policy, .set = write_policy, .free = release_policy,
	};
	const char *to[] = { NULL, "battery", "battery" };
	const char *from[] = { "usb" };
	struct desc battery = { "battery", notify }, usb_desc = { "usb", NULL };
	struct zte_power_supply sink = { .desc = &battery };
	struct zte_power_supply source = { .desc = &usb_desc, .supplied_to = to,
					   .num_supplicants = 3 };
	struct device dev = { &sink };

	_zte_power_supply_changed_work(&dev, &source);
	assert(notices == 1);
	sink.supplied_from = from;
	sink.num_supplies = 1;
	from[0] = "wireless";
	_zte_power_supply_changed_work(&dev, &source);
	assert(notices == 1);
	from[0] = "usb";
	_zte_power_supply_changed_work(&dev, &source);
	assert(notices == 2);
	sink.removing = true;
	_zte_power_supply_changed_work(&dev, &source);
	sink.removing = false;
	source.removing = true;
	_zte_power_supply_changed_work(&dev, &source);
	assert(notices == 2);

	assert(policy_psy_get_property(&psy, POWER_SUPPLY_PROP_ONLINE, &v) == -ENODATA);
	assert(policy_psy_set_property(&psy, POWER_SUPPLY_PROP_ONLINE, &v) == -ENODATA);
	assert(!queued);
	psy.policy = &p;
	assert(policy_psy_set_property(&psy, POWER_SUPPLY_PROP_PRESENT, &v) == -ENODATA);
	assert(!queued);
	p.ready = 1;
	for (int i = 0; i < 54; i++) {
		usb = i % 2;
		p.demo_sts = i / 2 % 3;
		p.expired_sts = i / 6 % 3;
		p.running_discharging = i / 18;
		assert(!policy_psy_get_property(&psy, POWER_SUPPLY_PROP_AUTHENTIC, &v));
		assert(v.intval == ((usb && p.demo_sts == 1) ||
				    (p.expired_sts == 1 && p.running_discharging == 1)));
	}
	assert(policy_property_is_writeable(&psy, POWER_SUPPLY_PROP_AUTHENTIC));
	assert(policy_psy_set_property(&psy, POWER_SUPPLY_PROP_AUTHENTIC, &v) == -EINVAL);
	assert(queued == 1 && !p.status && !p.policy_disabled);
	v.intval = 0;
	assert(!policy_psy_set_property(&psy, POWER_SUPPLY_PROP_PRESENT, &v));
	assert(p.policy_disabled == 1);
	assert(!policy_psy_get_property(&psy, POWER_SUPPLY_PROP_PRESENT, &v) && !v.intval);
	v.intval = 2;
	assert(!policy_psy_set_property(&psy, POWER_SUPPLY_PROP_ONLINE, &v));
	assert(p.status == 2 && queued == 3);
	assert(!policy_property_is_writeable(&psy, UNKNOWN));
	assert(policy_psy_get_property(&psy, UNKNOWN, &v) == -EINVAL);
	assert(zte_misc_register_callback(NULL, NULL) == -EINVAL);
	cb.node_name = "policy_en";
	assert(zte_misc_register_callback(&cb, NULL) == -EINVAL);
	cb.node_name = "policy_enable";
	assert(!zte_misc_register_callback(&cb, NULL));
	assert(node_ops_list[0].free == release_policy);
	assert(node_call("policy_enable", NULL, buf) == 1 && !strcmp(buf, "0"));
	assert(node_call("policy_enable", "bad", NULL) == -EINVAL);
	assert(!node_call("policy_enable", "1", NULL));
	assert(node_call("policy_enable", NULL, buf) == 1 && !strcmp(buf, "1"));
	assert(node_ops_list[0].arg == &p);
	assert(zte_misc_register_callback(&cb, &psy) == -EFAULT);
	assert(node_ops_list[0].arg == &p);
	node_ops_list[0] = (struct zte_misc_ops){ .node_name = "policy_enable", .arg = &p };
	assert(zte_misc_register_callback(&cb, &psy) == -EFAULT);
	node_ops_list[0].arg = NULL;
	assert(!zte_misc_register_callback(&cb, &psy));
	assert(node_ops_list[0].arg == &psy);
	puts("Supply notifications, policy status matrix, setter scheduling and callback registration tests passed");
}
