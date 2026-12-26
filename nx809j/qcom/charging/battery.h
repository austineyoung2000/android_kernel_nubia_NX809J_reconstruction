// SPDX-License-Identifier: GPL-2.0-only
/* Staged NX809J battery description. No writes to charger hardware. */
void zte_power_supply_put_battery_info(struct zte_power_supply *psy,
				       struct power_supply_battery_info *info)
{
	int i;

	if (!psy || !info)
		return;
	for (i = 0; i < POWER_SUPPLY_OCV_TEMP_MAX; i++) {
		if (info->ocv_table[i])
			devm_kfree(&psy->dev, info->ocv_table[i]);
		info->ocv_table[i] = NULL;
		info->ocv_table_size[i] = -EINVAL;
	}
	if (info->resist_table)
		devm_kfree(&psy->dev, info->resist_table);
	info->resist_table = NULL;
	info->resist_table_size = -EINVAL;
}
EXPORT_SYMBOL_GPL(zte_power_supply_put_battery_info);

static int nx_battery_tables(struct device *dev, struct device_node *np,
			     struct power_supply_battery_info *info)
{
	const __be32 *data;
	int i, j, count, bytes, n, ret;

	count = of_property_count_u32_elems(np, "ocv-capacity-celsius");
	if (count == -EINVAL && !of_find_property(np, "ocv-capacity-celsius", NULL))
		count = 0;
	if (count < 0)
		return count;
	if (count > POWER_SUPPLY_OCV_TEMP_MAX) {
		dev_err(dev, "Too many temperature values\n");
		return -EINVAL;
	}
	if (count) {
		ret = of_property_read_u32_array(np, "ocv-capacity-celsius",
						 (u32 *)info->ocv_temp, count);
		if (ret)
			return ret;
	}
	for (i = 0; i < count; i++) {
		struct power_supply_battery_ocv_table *table;
		char *key = kasprintf(GFP_KERNEL, "ocv-capacity-table-%d", i);

		if (!key)
			return -ENOMEM;
		data = of_get_property(np, key, &bytes);
		kfree(key);
		if (!data || bytes <= 0 || bytes % (2 * sizeof(*data)))
			return -EINVAL;
		n = bytes / (2 * sizeof(*data));
		table = devm_kmalloc_array(dev, n, sizeof(*table), GFP_KERNEL);
		if (!table)
			return -ENOMEM;
		info->ocv_table[i] = table;
		info->ocv_table_size[i] = n;
		for (j = 0; j < n; j++) {
			table[j].ocv = be32_to_cpu(*data++);
			table[j].capacity = be32_to_cpu(*data++);
		}
	}
	data = of_get_property(np, "resistance-temp-table", &bytes);
	if (!data || !bytes)
		return 0;
	if (bytes < 0 || bytes % (2 * sizeof(*data)))
		return -EINVAL;
	n = bytes / (2 * sizeof(*data));
	info->resist_table = devm_kmalloc_array(dev, n, sizeof(*info->resist_table), GFP_KERNEL);
	if (!info->resist_table)
		return -ENOMEM;
	info->resist_table_size = n;
	for (j = 0; j < n; j++) {
		info->resist_table[j].temp = be32_to_cpu(*data++);
		info->resist_table[j].resistance = be32_to_cpu(*data++);
	}
	return 0;
}

/* The caller supplies fresh storage and releases its tables before reuse. */
int zte_power_supply_get_battery_info(struct zte_power_supply *psy,
				       struct power_supply_battery_info *info)
{
	struct device_node *np;
	const char *compat;
	int i, ret;

	if (!psy || !info)
		return -EINVAL;
	*info = (struct power_supply_battery_info){ .resist_table_size = -EINVAL };
	for (i = 0; i < POWER_SUPPLY_OCV_TEMP_MAX; i++) {
		info->ocv_temp[i] = -EINVAL;
		info->ocv_table_size[i] = -EINVAL;
	}
	if (!psy->of_node) {
		dev_warn(&psy->dev, "%s currently only supports devicetree\n", __func__);
		return -ENXIO;
	}
	np = of_parse_phandle(psy->of_node, "monitored-battery", 0);
	if (!np)
		return -ENODEV;
	ret = of_property_read_string(np, "compatible", &compat);
	if (ret)
		goto out;
	if (strcmp(compat, "simple-battery")) {
		ret = -ENODEV;
		goto out;
	}
#define NX_READ(field, key) do { \
	u32 value; \
	info->field = of_property_read_u32(np, key, &value) ? -EINVAL : (int)value; \
} while (0)
	NX_READ(energy_full_design_uwh, "energy-full-design-microwatt-hours");
	NX_READ(charge_full_design_uah, "charge-full-design-microamp-hours");
	NX_READ(voltage_min_design_uv, "voltage-min-design-microvolt");
	NX_READ(voltage_max_design_uv, "voltage-max-design-microvolt");
	NX_READ(precharge_current_ua, "precharge-current-microamp");
	NX_READ(charge_term_current_ua, "charge-term-current-microamp");
	NX_READ(constant_charge_current_max_ua, "constant-charge-current-max-microamp");
	NX_READ(constant_charge_voltage_max_uv, "constant-charge-voltage-max-microvolt");
	NX_READ(factory_internal_resistance_uohm, "factory-internal-resistance-micro-ohms");
#undef NX_READ
	ret = nx_battery_tables(&psy->dev, np, info);
	if (ret)
		zte_power_supply_put_battery_info(psy, info);
out:
	of_node_put(np);
	return ret;
}
EXPORT_SYMBOL_GPL(zte_power_supply_get_battery_info);

struct power_supply_battery_ocv_table *
zte_power_supply_find_ocv2cap_table(struct power_supply_battery_info *info,
				    int temp, int *table_len)
{
	long long best = LLONG_MAX;
	int i, index = -1;

	if (!table_len)
		return NULL;
	*table_len = 0;
	if (!info || !info->ocv_table[0])
		return NULL;
	for (i = 0; i < POWER_SUPPLY_OCV_TEMP_MAX; i++) {
		long long delta = (long long)info->ocv_temp[i] - temp;

		if (!info->ocv_table[i] || info->ocv_table_size[i] <= 0)
			continue;
		if (delta < 0)
			delta = -delta;
		if (delta < best) {
			best = delta;
			index = i;
		}
	}
	if (index < 0)
		return NULL;
	*table_len = info->ocv_table_size[index];
	return info->ocv_table[index];
}
EXPORT_SYMBOL_GPL(zte_power_supply_find_ocv2cap_table);

int zte_power_supply_batinfo_ocv2cap(struct power_supply_battery_info *info,
				     int ocv, int temp)
{
	struct power_supply_battery_ocv_table *table;
	int table_len;

	table = zte_power_supply_find_ocv2cap_table(info, temp, &table_len);
	return table ? zte_power_supply_ocv2cap_simple(table, table_len, ocv) : -EINVAL;
}
EXPORT_SYMBOL_GPL(zte_power_supply_batinfo_ocv2cap);
