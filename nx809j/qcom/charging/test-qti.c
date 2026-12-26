// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "ids.h"
#include "properties.h"

typedef uint32_t u32;
#define min(a,b) ((a) < (b) ? (a) : (b))
#include "thermal-banks.h"

enum { PSY_TYPE_BATTERY, PSY_TYPE_USB, PAGE_SIZE = 4096 };
struct work_struct { int unused; };
struct delayed_work { struct work_struct work; int delay; };
struct psy_state { u32 prop_count; u32 prop[BATT_PROP_MAX]; int psy; };
struct battery_chg_dev {
	int state, last_oem_type, fast_capacity, fast_lock;
	int64_t fast_started;
	bool fast_ready, discharge_held;
	int fake_soc;
	unsigned int status_retries;
	struct work_struct update_prop_work;
	struct delayed_work report_fast_capacity_work;
	int zte_lock, screen_lock, curr_thermal_level;
	bool screen_on, zte_stopped, charging_enabled, battery_charging_enabled;
	u32 last_capacity, poll_mask[2];
	struct psy_state psy_list[2];
	struct delayed_work screen_on_select_fcc_work, update_soc_work;
};
struct zte_power_supply { struct battery_chg_dev *bc; };
union power_supply_propval { int intval; };
#define zte_power_supply_get_drvdata(p) ((p)->bc)
#define mutex_lock(p) ((void)(p))
#define mutex_unlock(p) ((void)(p))
#define WRITE_ONCE(x,v) ((x) = (v))
#define guard(t) (void)
#define scoped_guard(t,l) if ((l) != NULL)
#define container_of(p,t,m) ((t *)((char *)(p) - offsetof(t,m)))
#define to_delayed_work(p) container_of(p, struct delayed_work, work)
#define scnprintf snprintf
#define msecs_to_jiffies(x) (((x) + 3) / 4)
#define cancel_delayed_work(w) ((w)->delay = 0)
#define cancel_delayed_work_sync(w) cancel_delayed_work(w)
#define queue_delayed_work(q,w,d) ((w)->delay = (d))
static int rc, id, notices, detached, applied, reads;
static u32 payload;
#define power_supply_changed(p) (++notices)
#define nx_zte_detach_callbacks(p) (++detached)
#define battery_psy_set_charge_current(b,l) (applied = (l))
static int kstrtobool(const char *s, bool *on)
{
	if (strcmp(s, "1") && strcmp(s, "0"))
		return -EINVAL;
	*on = *s == '1';
	return 0;
}
static int read_property_id(struct battery_chg_dev *b, struct psy_state *p, int prop)
{
	reads++;
	assert(p == &b->psy_list[(prop == BATT_CAPACITY || prop == BATT_STATUS || prop == BATT_CURR_NOW) ? PSY_TYPE_BATTERY : PSY_TYPE_USB]);
	id = prop;
	return rc;
}
static int write_property_id(struct battery_chg_dev *b, struct psy_state *p, int prop, u32 v)
{
	assert(p == &b->psy_list[PSY_TYPE_BATTERY]);
	id = prop;
	payload = v;
	return rc;
}
static int usb_psy_set_icl(struct battery_chg_dev *b, int prop, int v)
{
	id = prop;
	payload = v;
	return rc;
}
static void nx_poll_properties(struct battery_chg_dev *bc);
#include "handlers.h"
typedef int64_t s64;
typedef uint8_t u8;
struct timespec64 { s64 tv_sec; };
static int test_seconds, events, last_wake;
static char event[64];
#define ktime_get_boottime_ts64(t) ((t)->tv_sec = test_seconds)
#define clamp_t(t,x,l,h) ((x) < (l) ? (l) : min(x,h))
#define pm_wakeup_dev_event(d,t,f) (last_wake = (t))
#define get_random_bytes(ptr,n) (*(ptr) = 0xfd)
#define READ_ONCE(x) (x)
#define atomic_read(p) (*(p))
#define PMIC_GLINK_STATE_UP 1
#define POWER_SUPPLY_STATUS_CHARGING 1
#define POWER_SUPPLY_STATUS_DISCHARGING 2
#define POWER_SUPPLY_STATUS_NOT_CHARGING 3
#define POWER_SUPPLY_STATUS_FULL 4
#define DIV_ROUND_CLOSEST(a,b) (((a) + (b)/2)/(b))
#define down_write(p) ((void)0)
#define up_write(p) ((void)0)
#define cancel_work_sync(w) ((void)0)
#define KOBJ_CHANGE 2
#define kobject_uevent_env(k,kind,env) capture_event(kind,env)
static void capture_event(int kind, char **env)
{
	assert(kind == 2 && !env[1] && strlen(env[0]) < sizeof(event));
	strcpy(event, env[0]);
	events++;
}
#include "capacity-display.h"
#include "fast-capacity.h"
static void test_smoothing(void)
{
	struct battery_chg_dev b = { .fast_ready = true, .state = 1, .fast_capacity = 5134,
				     .battery_charging_enabled = true };
	struct delayed_work *report = &b.report_fast_capacity_work;
	u32 *bat = b.psy_list[0].prop, *usb = b.psy_list[1].prop;
	int gauge, shown, delay;

	for (gauge = 0; gauge <= 100; gauge++) {
		for (shown = 0; shown <= 100; shown++) {
			b.fake_soc = shown;
			assert(nx_display_capacity(&b, gauge * 100) == shown);
			b.fast_ready = false;
			assert(nx_display_capacity(&b, gauge * 100) == gauge);
			b.fast_ready = true;
			delay = nx_capacity_step(&b, gauge, POWER_SUPPLY_STATUS_NOT_CHARGING);
			assert(delay == (shown == gauge ? 0 : 60000));
			assert(b.fake_soc == (shown == gauge ? -EINVAL : shown));

			b.fake_soc = shown;
			b.discharge_held = false;
			delay = nx_capacity_step(&b, gauge, POWER_SUPPLY_STATUS_DISCHARGING);
			assert(delay == (shown == gauge ? 0 : 60000));
			if (shown > gauge) {
				assert(b.discharge_held && b.fake_soc == shown);
				delay = nx_capacity_step(&b, gauge, POWER_SUPPLY_STATUS_DISCHARGING);
				assert(delay == (shown == gauge + 1 ? 0 : 60000));
				assert(b.fake_soc == (delay ? shown - 1 : -EINVAL));
			}
			b.fake_soc = shown;
			delay = nx_capacity_step(&b, gauge, POWER_SUPPLY_STATUS_CHARGING);
			if (shown >= gauge) {
				assert(delay == 60000 && b.fake_soc == shown);
			} else if (shown + 1 == gauge) {
				assert(!delay && b.fake_soc == -EINVAL);
			} else {
				assert(delay == (gauge - shown > 3 ? 30000 : 60000));
				assert(b.fake_soc == shown + 1);
			}
		}
	}
	b.fake_soc = 101;
	assert(nx_display_capacity(&b, 5049) == 50);
	b.fake_soc = -EINVAL;
	assert(nx_display_capacity(&b, 5050) == 51);
	bat[BATT_CAPACITY] = 5300;
	bat[BATT_STATUS] = POWER_SUPPLY_STATUS_FULL;
	usb[USB_ONLINE] = 1;
	usb[NX_USB_OEM_TYPE] = 7;
	b.fast_capacity = 5199;
	test_seconds = 20;
	battery_chg_report_fast_capacity_work(&report->work);
	assert(b.fake_soc == 52 && b.fast_capacity == 5200 && report->delay == 50);
	assert(nx_display_capacity(&b, 5300) == 52);
	b.fast_capacity = 5299;
	report->delay = 0;
	battery_chg_report_fast_capacity_work(&report->work);
	assert(b.fake_soc == -EINVAL && b.fast_capacity == 5300 && !report->delay);
	b.fake_soc = 58;
	b.discharge_held = true;
	battery_chg_update_prop_work(&b.update_prop_work);
	assert(b.fast_capacity == 5813 && !b.discharge_held && b.status_retries == 0);
	bat[BATT_STATUS] = POWER_SUPPLY_STATUS_DISCHARGING;
	test_seconds = 100;
	battery_chg_report_fast_capacity_work(&report->work);
	assert(b.fake_soc == 58 && report->delay == 15000);
	battery_chg_report_fast_capacity_work(&report->work);
	assert(b.fake_soc == 57 && report->delay == 15000);
	assert(bat[BATT_CAPACITY] == 5300);
	bat[BATT_STATUS] = 0;
	battery_chg_report_fast_capacity_work(&report->work);
	assert(b.fake_soc == -EINVAL);
	b.fake_soc = 62;
	rc = -ETIMEDOUT;
	battery_chg_report_fast_capacity_work(&report->work);
	assert(b.fake_soc == -EINVAL && b.last_oem_type == -EINVAL);
	rc = 0;
	b.fake_soc = 64;
	b.state = 0;
	battery_chg_report_fast_capacity_work(&report->work);
	assert(nx_display_capacity(&b, 5300) == 53);
	puts("10,201 display/gauge pairs, transition timing, full, restart and gauge isolation passed");
}

static void test_fast(void)
{
	struct battery_chg_dev b = { .state = 1, .battery_charging_enabled = true,
				     .fast_capacity = -EINVAL, .fake_soc = -EINVAL };
	u32 *usb = b.psy_list[1].prop, *bat = b.psy_list[0].prop;
	struct delayed_work *report = &b.report_fast_capacity_work;

	assert(nx_fast_delay(5000000, 0) == 120);
	assert(nx_fast_delay(5000000, 6000000) == 300);
	assert(nx_fast_delay(5000000, 1000000) == 500);
	usb[USB_ONLINE] = 1;
	usb[NX_USB_OEM_TYPE] = 7;
	b.psy_list[0].prop_count = BATT_PROP_MAX;
	b.psy_list[1].prop_count = USB_PROP_MAX;
	b.poll_mask[0] = 1U << BATT_CAPACITY;
	b.poll_mask[1] = (1U << NX_USB_PRESENT) | (1U << 31);
	reads = 0;
	nx_poll_properties(&b);
	assert(reads == 2 && id == NX_USB_PRESENT);
	rc = -ETIMEDOUT;
	nx_poll_properties(&b);
	assert(reads == 3 && id == BATT_CAPACITY);
	rc = 0;
	b.poll_mask[0] = b.poll_mask[1] = 0;
	bat[BATT_CAPACITY] = 5050;
	bat[BATT_STATUS] = 1;
	bat[BATT_CHG_FULL_DESIGN] = 5000000;
	bat[BATT_CURR_NOW] = 6000000;
	battery_chg_update_prop_work(&b.update_prop_work);
	assert(!report->delay);
	b.fast_ready = true;
	rc = -ETIMEDOUT;
	battery_chg_update_prop_work(&b.update_prop_work);
	assert(!report->delay);
	rc = 0;
	battery_chg_update_prop_work(&b.update_prop_work);
	assert(b.fast_capacity == 5113 && report->delay == 250 && last_wake == 1100);
	battery_chg_report_fast_capacity_work(&report->work);
	assert(!strcmp(event, "capacity=5114") && report->delay == 75 && last_wake == 400);
	b.fast_capacity = 5199;
	battery_chg_report_fast_capacity_work(&report->work);
	assert(!strcmp(event, "capacity=5199") && report->delay == 375);
	bat[BATT_CAPACITY] = 5400;
	battery_chg_report_fast_capacity_work(&report->work);
	assert(!strcmp(event, "capacity=5400") && report->delay == 50);
	report->delay = 0;
	usb[USB_ONLINE] = 0;
	battery_chg_report_fast_capacity_work(&report->work);
	assert(events == 3 && !report->delay);
	battery_chg_update_prop_work(&b.update_prop_work);
	usb[USB_ONLINE] = 1;
	battery_chg_update_prop_work(&b.update_prop_work);
	assert(b.fast_capacity == 5413 && report->delay == 250);
	report->delay = 0;
	test_seconds = 16;
	battery_chg_report_fast_capacity_work(&report->work);
	assert(events == 4 && !report->delay);
	b.fast_capacity = 9999;
	bat[BATT_STATUS] = 4;
	bat[BATT_CAPACITY] = 10000;
	battery_chg_report_fast_capacity_work(&report->work);
	assert(events == 5 && !strcmp(event, "capacity=10000") && !report->delay);
	nx_stop_fast_capacity(&b);
	battery_chg_update_prop_work(&b.update_prop_work);
	battery_chg_report_fast_capacity_work(&report->work);
	assert(!b.fast_ready && events == 5 && !report->delay);
	puts("Fast capacity gate, timeout, delay bounds, rounding, disconnect, expiry and full passed");
}

int main(void)
{
	struct battery_chg_dev b = { .curr_thermal_level = 3 };
	struct zte_power_supply p = { &b };
	union power_supply_propval v = { 1 };
	char buf[PAGE_SIZE];

	assert(USB_PROP_MAX == 16 && BATT_PROP_MAX == 51 && BATT_CAPACITY == 4);
	assert(zte_battery_psy_prop_is_writeable(&p, 3));
	assert(zte_battery_psy_prop_is_writeable(&p, 4));
	assert(!zte_battery_psy_set_prop(&p, 3, &v) && id == 5 && payload == UINT_MAX);
	assert(!zte_battery_psy_set_prop(&p, 4, &v) && id == 31 && payload == UINT_MAX);
	v.intval = 0;
	rc = -ETIMEDOUT;
	assert(zte_battery_psy_set_prop(&p, 4, &v) == rc);
	assert(!zte_battery_psy_get_prop(&p, 4, &v) && v.intval == 1);
	assert(zte_usb_psy_get_prop(&p, 17, &v) == rc && v.intval == 1);
	rc = 0;
	v.intval = 0;
	assert(!zte_battery_psy_set_prop(&p, 3, &v) && payload == 49000);
	assert(!zte_battery_psy_set_prop(&p, 4, &v) && payload == 0);
	v.intval = 2;
	assert(zte_battery_psy_set_prop(&p, 3, &v) == -EINVAL);
	assert(zte_usb_psy_prop_is_writeable(&p, 17) && !zte_usb_psy_prop_is_writeable(&p, 18));
	assert(zte_usb_psy_set_prop(&p, 17, &v) == -EINVAL);
	b.psy_list[1].prop[15] = 7;
	assert(!zte_usb_psy_get_prop(&p, 17, &v) && id == 14 && !v.intval);
	assert(!zte_usb_psy_get_prop(&p, 18, &v) && id == 15 && v.intval == 1);
	b.psy_list[1].prop[13] = 8;
	assert(battery_chg_get_oem_charger_type(buf, &b) == 2 && !strcmp(buf, "8\n"));
	assert(battery_chg_set_screen_on("bad", &b) == -EINVAL);
	assert(!battery_chg_set_screen_on("1", &b) && id == 38 && payload == 1);
	assert(battery_chg_get_screen_on(buf, &b) == 2 && !strcmp(buf, "1\n"));
	assert(b.screen_on_select_fcc_work.delay == 17500 && b.update_soc_work.delay == 13);
	battery_chg_screen_on_select_fcc_work(&b.screen_on_select_fcc_work.work);
	assert(applied == 3);
	b.psy_list[0].prop[4] = 5010;
	battery_chg_update_soc_work(&b.update_soc_work.work);
	assert(!notices && b.update_soc_work.delay == 2500);
	assert(!battery_chg_set_screen_on("0", &b) && b.screen_on_select_fcc_work.delay == 250);
	b.psy_list[0].prop[4]++;
	rc = -ETIMEDOUT;
	battery_chg_update_soc_work(&b.update_soc_work.work);
	assert(!notices && b.last_capacity == 5010);
	rc = 0;
	battery_chg_update_soc_work(&b.update_soc_work.work);
	assert(notices == 1 && b.update_soc_work.delay == 150000);
	nx_stop_supplies(&b);
	battery_chg_update_soc_work(&b.update_soc_work.work);
	assert(detached == 1 && !b.update_soc_work.delay && !b.screen_on_select_fcc_work.delay);
	assert(battery_chg_set_screen_on("1", &b) == -ENODEV);
	assert(zte_battery_psy_get_prop(&p, 4, &v) == -ENODEV);
	for (int n = 20; n <= 40; n += 20)
		for (int i = 0; i < n; i++) {
			u32 expect = n == 40 ? array_100w[i] : array_80w[i];
			assert(nx_bank_limit(n, i % 10 + 1, (i / 10) % 2, i >= 20, UINT_MAX) == expect);
			assert(nx_bank_limit(n, i % 10 + 1, (i / 10) % 2, i >= 20, 500000) == 500000);
		}
	assert(nx_bank_limit(40, 0, true, true, 123) == 123);
	assert(nx_bank_limit(40, 40, true, true, UINT_MAX) == array_100w[39]);
	assert(nx_bank_limit(19, 1, true, true, 123) == 123);
	test_fast();
	test_smoothing();
	puts("QTI properties, error paths, screen and SOC work, shutdown and 60 thermal entries passed");
}
