#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
boot=${1:?Stock modules}
bcl=${2:?Battery limits stage}/drivers/thermal/qcom/bcl_pmic5.c
ctl=${3:?Thermal control stage}/drivers/thermal/qcom/cpu_hotplug.c
cool=${4:?Cooling stage}/drivers/thermal/qcom/qti_cpufreq_cdev.c
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
{
cat <<'C'
#include <stdbool.h>
#include <stdint.h>
#include <assert.h>
#include <limits.h>
#include <errno.h>
#include <stdlib.h>
typedef unsigned u32;
typedef int irqreturn_t;
#define IRQ_HANDLED 1
#define NOTIFY_OK 1
#define NOTIFY_BAD 0x8002
#define THERMAL_TRIP_VIOLATED 2
#define pr_debug(...)
#define pr_err(...)
#define BCL_IPC(...)
#define div_s64(a,b) ((int64_t)(a)/(b))
static int locked, error, sample, active;
static unsigned *out;
#define mutex_lock(m) assert(++locked==1)
#define mutex_unlock(m) assert(--locked==0)
#define container_of(p,t,m) ((t *)(p))
struct notifier_block { int unused; };
struct work_struct { int unused; };
struct thermal_trip { int unused; };
struct thermal_zone_device { void *devdata; struct thermal_trip trips[3]; };
#define trip_to_trip_desc(t) (t)
struct bcl_peripheral_data {
    struct bcl_device *dev;
    struct thermal_zone_device *tz_dev;
    int type, last_val, def_vbat_min_thresh, irq_num, status_bit_idx;
    bool irq_enabled;
};
struct bcl_device {
    struct notifier_block nb;
    unsigned fg_bcl_addr, dig_major;
    bool no_bit_shift;
    const struct bcl_desc *desc;
    struct bcl_peripheral_data param[10];
};
static int read_mock(int addr, unsigned *data, int width)
{
    out[3]=addr; out[4]=width;
    if (!error) *data=sample;
    return error;
}
#define regmap_read(r,a,p) read_mock(a,p,1)
#define regmap_bulk_read(r,a,p,n) read_mock(a,p,n)
#define regmap_write(r,a,v) (assert(locked==(active==3)),out[3]=(a),out[4]=(v),error)
#define blocking_notifier_call_chain(n,i,t) do {assert(locked && *(int *)(t)==sample); out[2]=1+(i);} while (0)
#define thermal_zone_device_update(z,e) do { assert(!locked && (z) && (e)==2); out[2]++; } while (0)
#define bcl_read_ibat(t,v) abort()
static void irq_event(int irq, int code)
{
    assert(locked);
    out[3]=out[3]*10+code;
    out[4]=irq;
}
#define enable_irq(i) irq_event(i,1)
#define disable_irq_nosync(i) irq_event(i,2)
#define enable_irq_wake(i) irq_event(i,3)
#define disable_irq_wake(i) irq_event(i,4)
C
sed -n '/^#define BCL_\(VBAT_\|IRQ_\|GEN4_MAJOR_REV\)/p; /^enum bcl_dev_type {/,/^struct bcl_desc {/p; /^struct bcl_desc {/,/^};/{ /^struct bcl_desc {/!p; }; /^static const struct bcl_desc pmih010x_data/,/^};/p; /^static const struct bcl_desc pmh0101_data/,/^};/p; /^static int bcl_read_multi_register(/,/^static void convert_vcmp_idx_to_vbat_val(/{ /^static void convert_vcmp_idx_to_vbat_val(/!p; }; /^static int bcl_read_vbat_tz(/,/^static struct thermal_zone_device_ops vbat_tzd_ops/{ /^static struct thermal_zone_device_ops vbat_tzd_ops/!p; }; /^static int bcl_set_lbat(/,/^static irqreturn_t bcl_handle_irq(/{ /^static irqreturn_t bcl_handle_irq(/!p; }; /^static irqreturn_t bcl_handle_irq(/,/^}/p' "$bcl"
cat <<'C'
struct cpu_hot_cdev {
    struct work_struct exec_work, reg_work;
    int cpu_id;
    bool cpu_hot_state, cpu_cur_state, cdev;
    struct cpu_hot_cdev *node;
};
struct cpufreq_cdev_device {
    struct work_struct reg_work;
    int cpu;
    bool cdev;
    struct cpufreq_cdev_device *node;
};
static struct cpu_hot_cdev *cpu_hot_cdev_list;
static struct cpufreq_cdev_device *qti_cpufreq_cdev_list;
#define list_for_each_entry(x,h,m) for ((x)=*(h); (x); (x)=(x)->m)
#define queue_work(q,w) do { assert(locked); out[3]++; out[4]|=1U<<(w)->unused; } while (0)
#define remove_cpu(n) (assert(!locked),out[3]=1,out[4]=(n),error)
#define add_cpu(n) (assert(!locked),out[3]=2,out[4]=(n),error)
C
sed -n '/^#define CPU_HOTPLUG_LEVEL/p; /^static int cpu_hot_hp_online(/,/^}/p; /^static void cpu_hot_execute_cdev(/,/^}/p' "$ctl"
sed -n '/^static int cpufreq_cdev_hp_online(/,/^}/p' "$cool"
cat <<'C'
void evaluate(int i, int a, int b, int c, int err, unsigned *result)
{
    struct bcl_device dev={.fg_bcl_addr=256,.dig_major=a,.no_bit_shift=c&2,
        .desc=(c&1)?&pmh0101_data:&pmih010x_data};
    struct bcl_peripheral_data bat={.dev=&dev,.last_val=3750,.type=a,
        .def_vbat_min_thresh=(c&4)?3000:0,.irq_num=a,.irq_enabled=c&1,.status_bit_idx=a};
    struct thermal_zone_device tz={.devdata=&bat};
    struct cpu_hot_cdev hot[3]={0};
    struct cpufreq_cdev_device freq[3]={0};
    int val=0, rc=0;
    out=result; sample=b; active=i; error=err;
    if (c&1) bat.tz_dev=&tz;
    switch (i) {
    case 0: rc=bcl_read_vbat_tz(&tz,&val); out[2]=bat.last_val; break;
    case 1: rc=bcl_set_adc_value(&dev,a,b,&val); break;
    case 2: rc=bcl_config_vph_cb(&dev.nb,a,&b); break;
    case 3: rc=bcl_write_vbat_tz(&tz,&tz.trips[a],b); break;
    case 4: rc=bcl_set_lbat(&tz,0,b); val=bat.irq_enabled; break;
    case 5: rc=bcl_read_lbat(&tz,&val); out[2]=bat.last_val; break;
    case 6: rc=bcl_handle_irq(7,&bat); break;
    case 7:
        hot[0].cpu_id=a; hot[0].cpu_hot_state=b; hot[0].cpu_cur_state=c;
        cpu_hot_execute_cdev(&hot[0].exec_work);
        val=hot[0].cpu_cur_state;
        break;
    case 8: case 9:
        for (int j=0;j<3;j++) {
            hot[j].cpu_id=freq[j].cpu=(j==1?7:2);
            hot[j].reg_work.unused=freq[j].reg_work.unused=j;
            hot[j].cdev=freq[j].cdev=(b>>j)&1;
            hot[j].cpu_hot_state=(c>>j)&1;
            if(j<2) {hot[j].node=hot+j+1; freq[j].node=freq+j+1;}
        }
        cpu_hot_cdev_list=hot; qti_cpufreq_cdev_list=freq;
        rc=i==8?cpu_hot_hp_online(a):cpufreq_cdev_hp_online(a);
        cpu_hot_cdev_list=NULL; qti_cpufreq_cdev_list=NULL;
        break;
    default: abort();
    }
    assert(!locked);
    out[0]=rc; out[1]=val;
}
C
} >"$tmp/limits.c"
gcc -shared -fPIC -Werror=implicit-function-declaration -fsanitize=undefined -fno-sanitize-recover=all "$tmp/limits.c" -o "$tmp/limits.so"
python3 "$here/compare-limits.py" "$boot" "$tmp/limits.so"
