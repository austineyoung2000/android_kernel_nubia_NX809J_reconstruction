#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
boot=${1:?Stock modules}
bat=${2:?Battery limits stage}/drivers/thermal/qcom
ctl=${3:?Thermal control stage}/drivers/thermal/qcom
qmi=${4:?QMI thermal stage}/drivers/thermal/qcom
cmp "$bat/thermal_zone_internal.h" "$qmi/thermal_zone_internal.h"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
{
cat <<'C'
#include <stdint.h>
#include <stdbool.h>
#include <limits.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
static unsigned *out;
static int sample, error, locked;
#define pr_debug(...)
#define pr_err(...)
#define BCL_IPC(...)
#define BIT(x) (1U<<(x))
#define div_s64(a,b) ((int64_t)(a)/(b))
#define sign_extend32(v,n) ((int32_t)((v)<<(31-(n)))>>(31-(n)))
#define mutex_lock(m) assert(++locked==1)
#define mutex_unlock(m) assert(--locked==0)
#define regmap_read(r,a,p) (out[3]=(a),out[4]=1,*(p)=sample,error)
#define regmap_bulk_read(r,a,p,n) (out[3]=(a),out[4]=(n),*(p)=sample,error)
#define regmap_write(r,a,v) (assert(locked),out[3]=(a),out[4]=(v),error)
#define enable_irq(n) do { assert(locked); out[5]=10*out[5]+1; } while (0)
#define disable_irq_nosync(n) do { assert(locked); out[5]=10*out[5]+2; } while (0)
#define container_of(p,t,m) ((t *)(p))
#define list_for_each_entry(x,h,m) for ((x)=*(h); (x); (x)=(x)->m)
#define READ_ONCE(x) (x)
#define __maybe_unused
#define THERMAL_TEMP_INVALID (-274000)
#define THERMAL_NO_TARGET ULONG_MAX
enum thermal_device_mode { THERMAL_DEVICE_DISABLED, THERMAL_DEVICE_ENABLED };
enum thermal_trend { THERMAL_TREND_STABLE, THERMAL_TREND_RAISING, THERMAL_TREND_DROPPING };
struct thermal_trip { int temperature,hysteresis; };
struct thermal_cooling_device { bool updated; int id; };
struct thermal_instance {
    struct thermal_instance *trip_node;
    struct thermal_cooling_device *cdev;
    struct thermal_trip *trip;
    bool initialized;
    unsigned long target,lower,upper;
};
struct thermal_trip_desc { struct thermal_trip trip; struct thermal_instance *thermal_instances; };
struct thermal_zone_device {
    void *devdata;
    int passive,temperature,prev_low_trip,prev_high_trip,num_trips;
    struct thermal_trip_desc trips[3];
};
#define trip_to_trip_desc(t) ((const struct thermal_trip_desc *)(t))
#define for_each_trip_desc(z,d) for ((d)=(z)->trips; (d)<(z)->trips+(z)->num_trips; ++(d))
#define thermal_cdev_update(p) do { assert(!(p)->updated); out[5]=10*out[5]+(p)->id; } while (0)
struct bcl_device {
    unsigned fg_bcl_addr, dig_major, bcl_param_1;
    int ibat_ext_range_factor;
    bool no_bit_shift,ibat_use_qg_adc,ibat_ccm_enabled,ibat_ccm_lando_enabled;
};
struct bcl_peripheral_data {
    struct bcl_device *dev;
    int type,last_val,irq_num;
    long trip_thresh;
    bool irq_enabled;
};
C
sed -n '/^\/\* Generic helpers/,/^#endif/{ /^#endif/!p; }' "$bat/thermal_zone_internal.h"
sed -n '/^#define BCL_\(IBAT_\|ADC_IBAT_\|PARAM_HAS_IBAT_ADC\|GEN[34]_MAJOR_REV\)/p; /^enum bcl_dev_type {/,/^};/p; /^enum bcl_ibat_ext_range_type {/,/^};/p; /^static uint32_t bcl_ibat_ext_ranges/,/^};/p; /^static int bcl_read_multi_register(/,/^static void convert_vbat_thresh_val_to_adc(/{ /^static void convert_vbat_thresh_val_to_adc(/!p; }; /^static void convert_adc_nu_to_mu_val(/,/^}/p; /^static void convert_ibat_to_adc_val(/,/^static int bcl_read_vbat_tz(/{ /^static int bcl_read_vbat_tz(/!p; }' "$bat/bcl_pmic5.c"
cat <<'C'
struct qmi_handle { int unused; };
struct qmi_sensor { struct qmi_sensor *ts_node; bool connection_active; int id; };
struct qmi_cooling_device { struct qmi_cooling_device *qmi_node; bool connection_active; int mtgn_state,id; };
struct qmi_tmd_instance { struct qmi_handle handle; struct qmi_cooling_device *tmd_cdev_list; };
struct qmi_ts_instance { struct qmi_handle handle; struct qmi_sensor *ts_sensor_list; };
static int request(int id, int arg)
{
    out[1+out[0]++]=id*16+arg;
    return error;
}
#define qmi_ts_request(s,v) request((s)->id,v)
#define qmi_tmd_send_state_request(s,v) request((s)->id,v)
struct kobject { int unused; };
struct kobj_attribute;
struct lmh_cpufreq_thermal_domain {
    struct kobject lmh_kobj;
    unsigned freq_limit[4],freq_limit_cnt[4],index,freq_cnt;
    unsigned long long freq_limit_time[4],last_time;
};
#define PAGE_SIZE 4096
#define scnprintf snprintf
#define local_clock() (100000000ULL+sample)
#define nsec_to_clock_t(t) ((t)/10000000ULL)
C
for file in qmi_cooling qmi_sensors_v2; do
    sed -n '/^static void thermal_qmi_net_reset(/,/^}/p' "$qmi/$file.c" | sed "s/thermal_qmi_net_reset/${file}_reset/"
done
sed -n '/^static ssize_t dcvsh_freq_limit.*show(/,/^}/p' "$ctl/lmh_stats.c"
cat <<'C'
void evaluate(int i,int a,int b,int c,int err,unsigned *result,char *buf)
{
    out=result; error=err; sample=b;
    struct thermal_zone_device tz={0};
    if (i<2) {
        struct bcl_device dev={.fg_bcl_addr=256,.dig_major=a,.bcl_param_1=(c&16)?4:0,
            .ibat_ext_range_factor=10,.no_bit_shift=c&8,.ibat_use_qg_adc=c&4,
            .ibat_ccm_enabled=c&1,.ibat_ccm_lando_enabled=c&2};
        struct bcl_peripheral_data bat={.dev=&dev,.last_val=-123,.trip_thresh=2000,
            .type=c>>6,.irq_num=7,.irq_enabled=c&32};
        tz.devdata=&bat;
        int val=0;
        out[0]=i?bcl_set_ibat(&tz,0,b):bcl_read_ibat(&tz,&val);
        out[1]=i?bat.trip_thresh:val;
        out[2]=i?bat.irq_enabled:bat.last_val;
        assert(!locked);
    } else if(i<6) {
        struct thermal_instance inst[3]={0};
        struct thermal_cooling_device dev[3]={0};
        tz.num_trips=1;
        tz.temperature=a; tz.passive=1;
        tz.trips[0].trip=(struct thermal_trip){70000,b};
        for(int j=2;j>=0;j--) {
            if(!(c&(1<<j))) continue;
            dev[j]=(struct thermal_cooling_device){true,j+1};
            inst[j]=(struct thermal_instance){tz.trips[0].thermal_instances,&dev[j],
                &tz.trips[(c>>(6+j))&1].trip,true,7,0,(c>>(3+j))&1};
            tz.trips[0].thermal_instances=&inst[j];
        }
        if(i==5) {
            enum thermal_trend trend=THERMAL_TREND_DROPPING;
            out[0]=qti_tz_get_trend(&tz,&tz.trips[0].trip,&trend);
            out[1]=trend;
        } else {
            out[0]=qti_tz_change_mode(&tz,b);
            out[1]=tz.temperature; out[2]=tz.passive;
            out[3]=tz.prev_low_trip; out[4]=tz.prev_high_trip;
            for(int j=0;j<3;j++) {
                out[6+j]=inst[j].initialized; out[9+j]=dev[j].updated;
                out[12+j]=inst[j].target;
            }
        }
    } else if(i<8) {
        struct qmi_tmd_instance t={0};
        struct qmi_ts_instance s={0};
        struct qmi_sensor sensors[5]={0};
        struct qmi_cooling_device cool[5]={0};
        for(int j=a-1;j>=0;j--) {
            sensors[j]=(struct qmi_sensor){s.ts_sensor_list,(b>>j)&1,j};
            cool[j]=(struct qmi_cooling_device){t.tmd_cdev_list,(b>>j)&1,(j+c)%8,j};
            s.ts_sensor_list=&sensors[j]; t.tmd_cdev_list=&cool[j];
        }
        if(i==6) qmi_cooling_reset(&t.handle);
        else qmi_sensors_v2_reset(&s.handle);
    } else {
        struct lmh_cpufreq_thermal_domain dom={.index=a,.freq_cnt=c,.last_time=100000000};
        for(int j=0;j<4;j++) {
            dom.freq_limit[j]=500000+700000*j;
            dom.freq_limit_cnt[j]=100+j;
            dom.freq_limit_time[j]=30000000ULL*j;
        }
        out[0]=i==8?dcvsh_freq_limit_show(&dom.lmh_kobj,NULL,buf):
            dcvsh_freq_limit_residency_show(&dom.lmh_kobj,NULL,buf);
    }
}
C
} >"$tmp/state.c"
gcc -shared -fPIC -Werror=implicit-function-declaration -fsanitize=undefined -fno-sanitize-recover=all "$tmp/state.c" -o "$tmp/state.so"
python3 "$here/compare-state.py" "$boot" "$tmp/state.so"
