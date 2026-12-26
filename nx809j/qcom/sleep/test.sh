#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Extract the staged driver functions. No target modules are loaded.
set -eu
src=${1:?Pass the sleep comparison directory}/drivers/soc/qcom
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
{
cat <<'C'
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned int u32;
typedef unsigned long long u64;
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define IS_ERR_OR_NULL(p) (!(p))
#define memcpy_fromio memcpy
#define arch_timer_read_counter() 500ULL
static int enabled, disabled, calls, printed, short_item;
static u64 duration_seen;
static void debug_suspend_disable(void) { disabled++; }
static void debug_suspend_enabled(void) { enabled++; }
#define pr_info(fmt,...) record(fmt,__VA_ARGS__)
#include <stdarg.h>
static void record(const char *fmt, ...)
{
	if (!strstr(fmt, "Count ="))
		return;
	va_list args;
	va_start(args, fmt);
	assert(!strcmp(va_arg(args,const char *),"adsp"));
	assert(va_arg(args,u32) == 7);
	(void)va_arg(args,u64);
	(void)va_arg(args,u64);
	duration_seen = va_arg(args,u64);
	va_end(args);
	printed++;
}
C
sed -n '/^struct sleep_stats {/,/^};/p; /^struct subsystem_data {/,/^};/p' "$src/qcom_stats.c"
cat <<'C'
static struct sleep_stats shared = {0,7,450,300,100};
struct stats_drvdata {
	struct sleep_stats *aosd;
	u64 vmin_count;
	const struct subsystem_data *masters[20];
};
static struct sleep_stats *qcom_smem_get(u32 pid,u32 id,size_t *len)
{
	calls++;
	assert(pid == 2 && id == 606);
	*len = sizeof(shared) - (short_item == 1);
	return short_item == 2 ? NULL : &shared;
}
C
sed -n '/^static void pm_show_rpmh_master_stats(/,/^}/p; /^static void pm_show_rpm_stats(/,/^}/p; /^static void debug_suspend_trace_probe(/,/^}/p' "$src/qcom_stats.c"
cat <<'C'
static int check_suspend(void)
{
	struct sleep_stats sample = {.count=1};
	struct subsystem_data entry = {"adsp",606,2,false};
	struct stats_drvdata ctx = {.aosd=&sample, .masters={[19]=&entry}};
	debug_suspend_trace_probe(&ctx,"machine_suspend",1,false);
	debug_suspend_trace_probe(&ctx,"machine_suspend",0,true);
	debug_suspend_trace_probe(&ctx,"other",1,true);
	assert(!enabled && !disabled && !calls);
	debug_suspend_trace_probe(&ctx,"machine_suspend",1,true);
	assert(disabled == 1 && !calls && ctx.vmin_count == 1);
	debug_suspend_trace_probe(&ctx,"machine_suspend",1,true);
	assert(enabled == 1 && printed == 1 && duration_seen == 150);
	shared.last_exited_at = 490;
	debug_suspend_trace_probe(&ctx,"machine_suspend",1,true);
	assert(printed == 2 && duration_seen == 100);
	for (short_item=1;short_item<=2;short_item++)
		debug_suspend_trace_probe(&ctx,"machine_suspend",1,true);
	assert(calls == 4 && printed == 2 && enabled == 4);
	sample.count = 0;
	debug_suspend_trace_probe(&ctx,"machine_suspend",1,true);
	assert(ctx.vmin_count == 0 && disabled == 2);
	return 0;
}
static struct {
	bool b_config_adsp_panic_lpm, b_config_adsp_panic_lpi;
	bool b_config_adsp_panic_lpm_overall, b_config_adsp_ssr_enable;
	bool rpmsgdev;
	int adsp_version;
} g_adspsleepmon;
struct seq_file { int lines, flags; };
static void seq_puts(struct seq_file *s,const char *msg)
{
	if (strstr(msg,"enabled"))
		s->flags |= 1 << s->lines;
	s->lines++;
}
C
sed -n '/^static int read_adsp_panic_state_show(/,/^}/p' "$src/adsp_sleepmon.c"
cat <<'C'
int main(void)
{
	check_suspend();
	for (int connected=0; connected<2; connected++)
		for (int version=1; version<=2; version++)
			for (int mask=0; mask<16; mask++) {
				struct seq_file s = {0};
				g_adspsleepmon.rpmsgdev = connected;
				g_adspsleepmon.adsp_version = version;
				g_adspsleepmon.b_config_adsp_panic_lpm = mask & 1;
				g_adspsleepmon.b_config_adsp_panic_lpi = mask & 2;
				g_adspsleepmon.b_config_adsp_panic_lpm_overall = mask & 4;
				g_adspsleepmon.b_config_adsp_ssr_enable = mask & 8;
				assert(!read_adsp_panic_state_show(&s,NULL));
				if (connected && version > 1)
					assert(s.lines == 4 && s.flags == mask);
				else
					assert(s.lines == 1 && !s.flags);
			}
	puts("PASS suspend filters, counter changes, SMEM bounds and 64 ADSP status cases");
}
C
} >"$tmp/test.c"
gcc -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all "$tmp/test.c" -o "$tmp/test"
"$tmp/test"
{
cat <<'C'
#include <stdbool.h>
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
typedef unsigned int __le32;
typedef unsigned long long __le64;
#define __packed __attribute__((packed))
#define BIT(i) (1U << (i))
#define QCOM_SMEM_HOST_ANY -1
#define PM_SUSPEND_PREPARE 1
#define PM_POST_SUSPEND 2
#define NOTIFY_DONE 0
#define EPROBE_DEFER 517
struct notifier_block;
struct device { struct device_node *of_node; };
struct platform_device { struct device dev; };
#define __arch_counter_get_cntvct() 123ULL
#define mb() (++barriers)
#define pr_err(...)
#define pr_info(...)
#define dev_err(...)
#define dev_dbg(...)
#define IS_ERR(x) ((x) == (void *)-1)
#define PTR_ERR(x) (-EIO)
static int fault, registered, ws, awake, barriers;
#define qcom_smem_state_get(dev,id,bit) ((struct qcom_smem_state *)1)
#define qcom_smem_state_update_bits(state,mask,value) (awake = (value))
#define qcom_smem_alloc(host,id,size) (fault == 5 ? -ENOMEM : 0)
#define qcom_smem_get(host,id,size) (fault == 6 ? (void *)-1 : &shared)
#define register_pm_notifier(nb) (fault == 1 ? -EBUSY : (registered=1,0))
#define unregister_pm_notifier(nb) assert(registered-- == 1 && !ws)
#define wakeup_source_register(dev,name) (fault == 2 ? NULL : (ws=1,(void *)1))
#define wakeup_source_unregister(p) assert(ws-- == 1)
#define of_irq_get_byname(node,name) ((void)(node),fault == 3 ? -1 : 7)
#define devm_request_threaded_irq(...) (fault == 4 ? -EINVAL : 0)
C
sed -n '/^#define PROC_AWAKE_ID/,/^static struct qcom_states state;/p; /^static int sleepstate_pm_notifier(/,/^}/p' "$src/smp2p_sleepstate.c"
echo 'static struct qcom_power_state shared;'
sed -n '/^static int smp2p_sleepstate_probe(/,/^}/p' "$src/smp2p_sleepstate.c"
cat <<'C'
int main(void)
{
	struct platform_device p = {0};
	int errors[] = {0,-EBUSY,-ENOMEM,-EPROBE_DEFER,-EINVAL,0,0};
	for (fault=0; fault<7; fault++) {
		state.power_state = NULL;
		ws = registered = barriers = 0;
		assert(smp2p_sleepstate_probe(&p) == errors[fault]);
		if (errors[fault]) {
			assert(!ws && !registered);
			continue;
		}
		assert(ws && registered && awake == 4096);
		sleepstate_pm_notifier(NULL, PM_SUSPEND_PREPARE, NULL);
		assert(!awake);
		if (!fault)
			assert(shared.state == 2 && shared.suspend_time == 123);
		sleepstate_pm_notifier(NULL, PM_POST_SUSPEND, NULL);
		assert(awake == 4096);
		if (!fault)
			assert(shared.state == 1 && shared.resume_time == 123 && barriers == 3);
		else
			assert(!state.power_state && barriers == 0);
	}
	puts("PASS SMP2P suspend/resume, notifier and wakeup cleanup, IRQ errors and absent SMEM");
}
C
} >"$tmp/state.c"
gcc -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all "$tmp/state.c" -o "$tmp/state"
"$tmp/state"
