#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
src=${1:?Pass the thermal-control stage}/drivers/thermal/qcom
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
{
cat <<'C'
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <stdbool.h>
#include <errno.h>
#include <string.h>
#include <assert.h>
struct thermal_cooling_device { void *devdata; };
struct cpu_hot_cdev { int cpu_id; bool cpu_hot_state; };
static int locked, queued;
#define mutex_lock(x) assert(++locked == 1)
#define mutex_unlock(x) assert(--locked == 0)
#define queue_work(q,w) do { assert(!locked); queued++; } while (0)
struct thermal_zone_device {
    int num_trips;
    struct { struct { int temperature, hysteresis; } trip; } trips[2];
};
#define PAGE_SIZE 4096
#define kzalloc(n,f) calloc(1,n)
#define kfree free
#define scnprintf snprintf /* fitting outputs only */
struct notifier_block { int dummy; };
struct lmh_cpufreq_thermal_domain {
    struct notifier_block limit_notify_nb;
    unsigned freq_limit[3], freq_limit_cnt[3], freq_cnt, index, max_state;
    unsigned long long last_time, freq_limit_time[3];
};
struct scmi_perf_limits_report { unsigned long range_max_freq; };
#define container_of(p,t,m) ((t *)(p))
#define cpumask_first(p) 0
#define trace_thermal_hw_freq_limit(c,f) assert((c)==0 && (f)>0)
static int now;
#define local_clock() now
typedef uint8_t u8;
struct qpnp_tm_chip {
    const long (*temp_map)[4][3];
    unsigned subtype, dig_revision, thresh;
    bool adc;
};
#define BIT(n) (1U<<(n))
#define THERMAL_TEMP_INVALID (-274000)
#define WARN_ON(x) ((void)0)
#define dev_warn(...) ((void)0)
static int writes, value;
static int qpnp_tm_write(struct qpnp_tm_chip *chip, int addr, u8 reg)
{
    assert(addr==0x40);
    writes++;
    value=reg;
    return -EIO;
}
C
sed -n '/^#define CPU_HOTPLUG_LEVEL/p; /^static int cpu_hot_set_cur_state/,/^}/p' "$src/cpu_hotplug.c"
sed -n '/^static void qti_thermal_pm_notify/,/^}/p' "$src/qti_thermal_vendor_hooks.c"
sed -n '/^#define UINT_MAX_CHARACTER/p; /^int buffer_overflow_check/,/^static int fetch_and_populate_cdevs/{ /^static int fetch_and_populate_cdevs/!p; }' "$src/thermal_config.c"
sed -n '/^#define HZ_TO_KHZ/p; /^static int lmh_get_cpufreq_index/,/^}/p; /^static int lmh_scmi_limit_notify_cb/,/^}/p' "$src/lmh_stats.c"
sed -n '/^#define QPNP_TM_REG_SHUTDOWN_CTRL1/p; /^#define QPNP_TM_SUBTYPE_GEN2/p; /^#define SHUTDOWN_CTRL1_/p; /^#define THRESH_COUNT/,/^#define THRESH_MAX/p; /^static int qpnp_tm_update_critical_trip_temp/,/^}/p' "$src/qcom-spmi-temp-alarm.c"
cat <<'C'
static void check_alarm(int gen, int adc, unsigned rev, int temp)
{
    struct qpnp_tm_chip chip = {.temp_map=gen ? &temp_map_gen2_v1 : &temp_map_gen1,
        .subtype=8+gen, .dig_revision=rev, .adc=adc};
    int min=gen ? 110000 : 125000;
    int prev=writes;
    assert(qpnp_tm_update_critical_trip_temp(&chip,temp)==-EIO);
    // Stock checks two unsigned revision intervals before setting bit 6.
    bool keep=gen && ((rev-256U)<2 || (rev-1U)<=1);
    int level=(temp>min)+(temp>min+5000)+(temp>min+10000);
    bool override=temp>=min && (temp<=min+15000 || adc) && !keep;
    assert(writes==prev+1 && chip.thresh==level && value==(8|level|(override<<6)));
}
int main(void)
{
    struct cpu_hot_cdev cpu={-1,false};
    struct thermal_cooling_device dev={&cpu};
    assert(cpu_hot_set_cur_state(&dev,1)==-ENODEV);
    cpu.cpu_id=3;
    assert(cpu_hot_set_cur_state(&dev,2)==-EINVAL);
    assert(!cpu_hot_set_cur_state(&dev,1) && cpu.cpu_hot_state);
    assert(!cpu_hot_set_cur_state(&dev,1) && queued==1);
    assert(!cpu_hot_set_cur_state(&dev,0) && queued==2 && !cpu.cpu_hot_state);

    struct thermal_zone_device tz={.num_trips=2};
    int wake=0;
    qti_thermal_pm_notify(NULL,&tz,&wake);
    assert(wake==1);
    tz.trips[0].trip.temperature=-500;
    tz.trips[1].trip.temperature=80000;
    tz.trips[1].trip.hysteresis=1500;
    char buf[PAGE_SIZE]={0};
    int n=fetch_and_populate_trips(buf,&tz,0);
    assert(n==strlen(buf) && !strcmp(buf,"set_temp       -500 80000 \nclr_temp       0 1500 \n"));
    assert(buffer_overflow_check(buf,10,10)==-EINVAL);
    assert(buffer_overflow_check(buf,0,n)==-EINVAL);

    struct lmh_cpufreq_thermal_domain d={.max_state=3};
    struct scmi_perf_limits_report report={0};
    for (now=10; now<=30; now+=10) {
        report.range_max_freq=now==20 ? 800000000 : 1000000000;
        assert(!lmh_scmi_limit_notify_cb(&d.limit_notify_nb,0,&report));
    }
    assert(d.freq_cnt==2 && d.index==0 && d.freq_limit[1]==800000);
    assert(d.freq_limit_cnt[0]==2 && d.freq_limit_cnt[1]==1);
    assert(d.freq_limit_time[0]==10 && d.freq_limit_time[1]==10);

    for (int gen=0; gen<2; gen++) for (int adc=0; adc<2; adc++) {
        for (unsigned r=0; r<65536; r++) {
            check_alarm(gen,adc,r,130000);
            check_alarm(gen,adc,r,150000);
        }
        for (int r=0; r<2; r++) {
            check_alarm(gen,adc,r,THERMAL_TEMP_INVALID);
            for (int t=109999; t<=140001; t++) check_alarm(gen,adc,r,t);
        }
    }
    printf("Five host checks passed, %d simulated PMIC writes\n",writes);
}
C
} >"$tmp/test.c"
gcc -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all "$tmp/test.c" -o "$tmp/test"
"$tmp/test"
