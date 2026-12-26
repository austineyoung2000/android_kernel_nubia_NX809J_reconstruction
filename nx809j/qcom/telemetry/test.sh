#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
stage=${1:?Pass the telemetry build directory}
src=$stage/drivers
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
{
cat <<'C'
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <errno.h>
#include <assert.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t ktime_t;
#define BIT(i) (1U<<(i))
#define GENMASK(h,l) ((BIT((h)+1)-1)&~(BIT(l)-1))
#define dev_err(...) ((void)0)
#define pr_err(...) ((void)0)
#define dev_warn_ratelimited(...) ((void)0)
#define dev_err_ratelimited(...) ((void)0)
#define PDT_DBG_EVENT(p,...) ((void)(p))
struct qptm { int id; const char *name; };
struct pdt_priv { int stub; };
static u8 *smem_buffer;
#define qptm_get_node_id(q) ((q)->id)
#define qptm_get_node_name(q) ((q)->name)
struct amoled_ecm_data { int mode, avg_current, num_m_samples; };
struct amoled_ecm { struct amoled_ecm_data data; bool abort; };
static int queued, disabled;
#define schedule_delayed_work(w,t) (++queued)
#define amoled_ecm_disable(e) (disabled++,0)
struct batt_temp_log { bool updated_th_time; };
static int step, fail;
static int next(int expected) {
    assert(++step==expected);
    return step==fail ? -EIO : 0;
}
#define btl_disable_logging(b) next(1)
#define btl_reset_temp_counts(b) next(2)
#define btl_write_temp_thresholds(b,t) next(3)
#define nvmem_device_write(d,r,n,p) (*(p)==1 ? next(4) : -EINVAL)
#define btl_enable_logging(b) next(5)
struct hwmon_channel_info { int type; unsigned config[1]; };
struct hwops { int (*write)(void *,int,int,int,int); };
struct hwmon_chip_info { struct hwops *ops; const struct hwmon_channel_info **info; };
struct hwmon_device { struct hwmon_chip_info *chip; };
struct hwmon_thermal_data { struct hwmon_device *dev; int index; };
struct thermal_zone_device { struct hwmon_thermal_data *priv; };
#define thermal_zone_device_priv(z) ((z)->priv)
#define to_hwmon_device(d) (d)
enum { hwmon_temp, hwmon_temp_min, hwmon_temp_max };
#define HWMON_T_MIN 1
#define HWMON_T_MAX 2
static int writes, errors[3];
static int write_trip(void *dev,int type,int attr,int index,int val)
{
    assert(index==0 && type==hwmon_temp && val==(attr==1?10000:90000));
    writes|=attr;
    return errors[attr];
}
static int locked, reading, read_err;
#define mutex_lock(l) assert(!locked++)
#define mutex_unlock(l) assert(!--locked)
#define regmap_read(m,r,v) (read_err ? -EIO : (*(v)=reading,0))
struct mutex { int dummy; };
struct device_attribute;
struct device { void *priv; };
#define dev_get_drvdata(d) ((d)->priv)
#define USEC_PER_MSEC 1000
#define scnprintf snprintf
#define kstrtou32(b,base,p) (sscanf(b,"%u",p)!=1)
static ktime_t clock_us;
#define ktime_get() clock_us
#define ktime_us_delta(a,b) ((a)-(b))
static int sends, send_rc;
#define qmp_send(q,b,n) (sends++,send_rc)
C
sed -n '/^static int hwmon_thermal_set_trips/,/^}/p' "$src/hwmon/hwmon.c"
sed -n '/#define BATT_TEMP_\(MIN\|MAX\)_TEMP[[:space:]]/p; /^#define BTL_TEMP_RANGE_COUNT/p; /^static int validate_thresholds/,/^}/p; /^static int btl_set_temp_thresholds/,/^}/p' "$src/hwmon/qti_btl.c"
sed -n '/^#define ECM_MIN_M_SAMPLES/p; /^enum amoled_ecm_mode {/,/^};/p; /^static int handle_ecm_abort/,/^}/p' "$src/hwmon/qti_amoled_ecm.c"
sed -n '/^#define GLOBAL_VALID_MASK/,/^static struct qvadj_platform_data \*pd;/p' "$stage/include/soc/qcom/qcom_voltage_adj.h"
sed -n '/^int qvadj_get_cur_voltage_overrides/,/^}/p' "$src/soc/qcom/qcom_voltage_adj.c"
sed -n '/^#define MAX_/p; /^struct fdcvs_platform_data {/,/^};/p; /^static ssize_t profile_index_store/,/^}/p' "$src/soc/qcom/qcom_fdcvs.c"
sed -n '/^#define QPT_ADC_SF_MASK/p; /^#define QPT_DEFAULT_SF/p; /^#define QPT_DATA_SF_BASE/p; /^static u32 get_.*_from_config(/,/^}/p' "$src/powercap/qcom/qti_power_telemetry.c"
sed -n '/^int qptm_share_node_info_cb/,/^}/p' "$src/powercap/qcom/qti_ptd_share.c"
cat <<'C'
int main(void)
{
    struct hwmon_channel_info chan={hwmon_temp,{3}};
    const struct hwmon_channel_info *channels[]={&chan,NULL};
    struct hwops ops={write_trip};
    struct hwmon_chip_info chip={&ops,channels};
    struct hwmon_device dev={&chip};
    struct hwmon_thermal_data zone={&dev,0};
    struct thermal_zone_device tz={&zone};
    int codes[]={0,-EOPNOTSUPP,-EIO};
    for (int mask=0;mask<4;mask++) for(int a=0;a<3;a++) for(int b=0;b<3;b++) {
        writes=0;
        chan.config[0]=mask;
        errors[1]=codes[a]; errors[2]=codes[b];
        bool stop=(mask&1) && a==2;
        int expected=stop || ((mask&2) && b==2) ? -EIO : 0;
        assert(hwmon_thermal_set_trips(&tz,10000,90000)==expected);
        assert(writes==(stop?1:mask));
    }
    struct batt_temp_log log={0};
    int t[]={-40000,-10000,0,10000,20000,30000,40000,98000};
    for (fail=5;fail>=0;fail--) {
        log.updated_th_time=false;
        step=0;
        assert(btl_set_temp_thresholds(&log,t)==(fail?-EIO:0));
        assert(step==(fail?fail:5) && log.updated_th_time==(fail==0||fail==5));
    }
    step=0;
    t[7]=98001;
    assert(btl_set_temp_thresholds(&log,t)==-EINVAL && !step);
    t[7]=40000;
    assert(btl_set_temp_thresholds(&log,t)==-EINVAL && !step);
    for (int mode=0;mode<=2;mode++) for (int count=9;count<=11;count++) {
        struct amoled_ecm e={.data={mode,12,count}};
        queued=disabled=0;
        assert(handle_ecm_abort(&e)==(mode==2?-EINVAL:0));
        assert(disabled==(mode<2) && queued==(!mode && count>=10));
        assert(e.abort==queued && e.data.avg_current==(queued?12:0));
    }
    struct qvadj_platform_data mock={0};
    pd=&mock;
    u8 g,c;
    for (reading=0;reading<256;reading++) {
        assert(!qvadj_get_cur_voltage_overrides(&g,&c));
        assert(g==((reading&8)?reading%8:0) && c==((reading&128)?reading/16%8:0));
    }
    read_err=1;
    assert(qvadj_get_cur_voltage_overrides(&g,&c)==-EIO && !g && !c && !locked);
    struct fdcvs_platform_data f={.profile_interval=10};
    struct device d={&f};
#define profile(s) profile_index_store(&d,NULL,s,strlen(s))
    assert(profile("11")==-EINVAL && profile("1")==-EBUSY);
    clock_us=10000;
    assert(profile("1")==1 && f.pre_profile_index==1);
    assert(profile("2")==-EBUSY);
    clock_us=20000;
    assert(profile("1")==-EBUSY);
    send_rc=-EIO;
    assert(profile("2")==1 && f.pre_profile_index==1 && f.profile_index==2);
    send_rc=0;
    assert(profile("0")==1 && sends==3 && !locked);
    for (u32 timer=0;timer<65536;timer++) for(int rate=0;rate<=8;rate+=8) {
        u32 want=(uint64_t)timer*4000/(rate?10:32000);
        assert(get_data_update_rate_from_config(timer,timer>>8,rate,4)==want);
        assert(get_tperiod_from_config(timer,timer>>8,rate,2)==want);
    }
    for(int i=0;i<256;i++) {
        assert(get_scaling_factor_from_config(i,0)==(400U<<(i%8)));
        assert(get_scaling_factor_from_config(i,1)==6400);
    }
    _Alignas(2) u8 buf[264];
    struct pdt_priv p={0};
    char name[256];
    struct qptm node={0x1234,name};
    for (int i=0;i<256;i++) {
        memset(name,'A',i); name[i]=0;
        smem_buffer=buf;
        memset(buf,0xcc,sizeof(buf));
        assert(!qptm_share_node_info_cb(&node,&p));
        assert(buf[0]==0x34 && buf[1]==0x12 && !memcmp(buf+2,name,i+1));
        assert(smem_buffer==buf+3+i && *smem_buffer==0xcc);
    }
    smem_buffer=buf;
    node.id=-EIO;
    assert(qptm_share_node_info_cb(&node,&p)==-EIO && smem_buffer==buf);
    node.id=1; node.name=NULL;
    assert(!qptm_share_node_info_cb(&node,&p) && smem_buffer==buf+3 && !buf[2]);
    puts("Seven telemetry and hardware monitoring host checks passed");
}
C
} >"$tmp/test.c"
gcc -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all "$tmp/test.c" -o "$tmp/test"
"$tmp/test"
