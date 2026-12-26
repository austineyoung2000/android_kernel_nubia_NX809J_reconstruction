// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef unsigned int u32, __be32;
struct device { int unused; };
struct device_node { int refs; };
struct zte_power_supply { struct device dev; struct device_node *of_node; };
struct power_supply_battery_ocv_table { int ocv, capacity; };
struct power_supply_resistance_temp_table { int temp, resistance; };
#define POWER_SUPPLY_OCV_TEMP_MAX 20
struct power_supply_battery_info {
	int energy_full_design_uwh, charge_full_design_uah;
	int voltage_min_design_uv, voltage_max_design_uv;
	int precharge_current_ua, charge_term_current_ua;
	int constant_charge_current_max_ua, constant_charge_voltage_max_uv;
	int factory_internal_resistance_uohm, ocv_temp[20], ocv_table_size[20];
	struct power_supply_battery_ocv_table *ocv_table[20];
	struct power_supply_resistance_temp_table *resist_table;
	int resist_table_size;
};

static struct device_node node;
static int present, temp_count = -EINVAL, bad = -1, resistance, live, attempts, fail;
static const char *compatible;
static u32 pairs[4], resist[2];
#define EXPORT_SYMBOL_GPL(name)
#define dev_err(...)
#define dev_warn(...)
#define be32_to_cpu ntohl
#define of_parse_phandle(n,k,i) (present ? (node.refs++, &node) : NULL)
#define of_node_put(n) assert(--(n)->refs == 0)
#define of_property_read_string(n,k,p) ((*(p) = compatible) ? 0 : -EINVAL)
#define of_property_count_u32_elems(n,k) temp_count
#define of_find_property(n,k,p) NULL
#define kfree free
#define devm_kmalloc_array(d,n,s,g) allocate(n,s)
#define devm_kfree(d,p) do { free(p); assert(--live >= 0); } while (0)
static void *allocate(int n, size_t size)
{
	if (++attempts == fail)
		return NULL;
	live++;
	return calloc(n, size);
}
static char *kasprintf(int flags, const char *fmt, int i)
{
	char *key;
	assert(asprintf(&key, fmt, i) > 0);
	return key;
}
#define GFP_KERNEL 0
static int of_property_read_u32(struct device_node *n, const char *key, u32 *v)
{
	if (strcmp(key, "charge-full-design-microamp-hours"))
		return -EINVAL;
	*v = 1234567;
	return 0;
}
static int of_property_read_u32_array(struct device_node *n, const char *key, u32 *v, int len)
{
	for (int i = 0; i < len; i++)
		v[i] = i * 10 - 10;
	return 0;
}
static const u32 *of_get_property(struct device_node *n, const char *key, int *bytes)
{
	int i;
	if (!strcmp(key, "resistance-temp-table")) {
		*bytes = resistance;
		return resistance ? resist : NULL;
	}
	assert(sscanf(key, "ocv-capacity-table-%d", &i) == 1);
	*bytes = bad == i ? 12 : sizeof(pairs);
	return bad == -2 ? NULL : pairs;
}
#include "interpolate.h"
#include <battery.h>
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define PAGE_SIZE 4096
static int kstrtoint(const char *input, int base, int *out)
{
	char *end;
	long v = strtol(input, &end, base);
	if (input == end || *end || v < INT_MIN || v > INT_MAX)
		return -EINVAL;
	*out = v;
	return 0;
}
#include <pack.h>

int main(void)
{
	struct zte_power_supply psy = {};
	struct power_supply_battery_info info;
	char buf[PAGE_SIZE];
	int len;
#define read_info() zte_power_supply_get_battery_info(&psy, &info)
	assert(read_info() == -ENXIO);
	psy.of_node = &node;
	assert(read_info() == -ENODEV);
	present = 1;
	assert(read_info() == -EINVAL);
	compatible = "other";
	assert(read_info() == -ENODEV);
	compatible = "simple-battery";
	assert(!read_info());
	assert(info.charge_full_design_uah == 1234567);
	assert(info.constant_charge_voltage_max_uv == -EINVAL);
	assert(zte_power_supply_batinfo_ocv2cap(&info, 3700, 10) == -EINVAL);
	temp_count = 21;
	assert(read_info() == -EINVAL);
	temp_count = 20;
	bad = -2;
	assert(read_info() == -EINVAL);
	bad = 2;
	assert(read_info() == -EINVAL && !live);
	bad = -1;
	resistance = 4;
	assert(read_info() == -EINVAL && !live);
	resistance = 8;
	for (fail = 1; fail <= 21; fail++) {
		attempts = 0;
		assert(read_info() == -ENOMEM && !live && !node.refs);
	}
	fail = 0;
	pairs[0] = htonl(4200); pairs[1] = htonl(100);
	pairs[2] = htonl(3200); pairs[3] = 0;
	resist[0] = htonl(-10); resist[1] = htonl(125);
	assert(!read_info() && live == 21 && !node.refs);
	assert(info.resist_table[0].temp == -10 && info.resist_table[0].resistance == 125);
	assert(zte_power_supply_find_ocv2cap_table(&info, -5, &len) == info.ocv_table[0]);
	assert(len == 2);
	assert(zte_power_supply_find_ocv2cap_table(&info, INT_MAX, &len) == info.ocv_table[19]);
	assert(zte_power_supply_find_ocv2cap_table(&info, INT_MIN, &len) == info.ocv_table[0]);
	assert(zte_power_supply_batinfo_ocv2cap(&info, 3700, 0) == 50);
	zte_power_supply_put_battery_info(&psy, &info);
	zte_power_supply_put_battery_info(&psy, &info);
	assert(!live && !node.refs);
	assert(battery_module_pack_vendor_get(buf) == -1);
	assert(nx_pack_vendor(buf, "8000") == -1);
	assert(nx_pack_vendor(buf, "10000") == 2 && !strcmp(buf, " 0"));
	assert(nx_pack_vendor(buf, "33000") == 2 && !strcmp(buf, " 4"));
	assert(nx_pack_vendor(buf, "430000") == 2 && !strcmp(buf, "20"));
	assert(nx_pack_vendor(buf, "470000") == 2 && !strcmp(buf, " 0"));
	assert(nx_pack_vendor(buf, "513000") == -1);
	puts("Battery DT, lookup, allocation rollback and pack tests passed");
}
