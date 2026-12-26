#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
boot=${1:?Pass the flat stock module directory}
cool=${2:?Cooling stage}/drivers/thermal/qcom
bcl=${3:?Battery limits stage}/drivers/thermal/qcom
ctl=${4:?Thermal control stage}/drivers/thermal/qcom
qmi=${5:?QMI thermal stage}/drivers/thermal/qcom
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
{
cat <<'C'
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <errno.h>
#include <limits.h>
#include <string.h>
#define pr_debug(...)
#define pr_err(...)
#define dev_dbg(...)
#define dev_err(...)
#define READ_ONCE(x) (x)
#define THERMAL_NAME_LENGTH 32
struct thermal_cooling_device { void *devdata; };
struct freq_qos_request { bool active; };
struct dev_pm_qos_request { int dummy; };
struct list_head { void *node; };
struct work_struct { int dummy; };
struct cpu_hot_cdev { int cpu_id; bool cpu_hot_state; };
struct userspace_cdev { unsigned cur_level, max_level; };
struct qmi_cooling_device {
    unsigned mtgn_state, max_level;
    bool connection_active;
    char qmi_name[32];
    struct qmi_tmd_instance *tmd;
    struct qmi_cooling_device *qmi_node;
};
struct bcl_peripheral_data { int last_val; };
struct thermal_zone_device { int temperature; void *devdata; };
struct thermal_trip { int temperature, hysteresis; unsigned long priv; };
struct supply_desc { const char *name; };
struct power_supply { int capacity; struct supply_desc *desc; };
union power_supply_propval { int intval; };
static struct power_supply battery;
static int error, locked, calls;
static unsigned vote;
#define power_supply_get_by_name(name) (&battery)
#define power_supply_get_property(p,k,v) ((v)->intval=(p)->capacity,error)
#define mutex_lock(m) assert(++locked==1)
#define mutex_unlock(m) assert(--locked==0)
#define queue_work(q,w) do { assert(!locked); calls++; } while(0)
#define freq_qos_request_active(r) ((r)->active)
#define freq_qos_update_request(r,f) (calls++,vote=(f),error)
#define dev_pm_qos_update_request(r,f) freq_qos_update_request(r,f)
#define icc_set_bw(p,a,f) freq_qos_update_request(p,f)
struct tmd_set_mitigation_level_req_msg_v01 {
    struct { char mitigation_dev_id[33]; } mitigation_dev_id;
    uint8_t mitigation_level;
};
struct tmd_set_mitigation_level_resp_msg_v01 { struct { uint16_t result; } resp; };
struct qmi_txn { struct tmd_set_mitigation_level_resp_msg_v01 *reply; };
#define QMI_RESULT_SUCCESS_V01 0
#define QMI_TMD_MITIGATION_DEV_ID_LENGTH_MAX_V01 32
#define strscpy strncpy
#define qmi_txn_init(h,t,e,r) (calls|=1, (t)->reply=(r), error==1 ? -ENOMEM : 0)
#define qmi_send_request(h,d,t,id,l,e,r) (assert(locked && !strcmp((r)->mitigation_dev_id.mitigation_dev_id,"modem")), calls|=2, vote=(r)->mitigation_level, error==2 ? -EIO : 0)
#define qmi_txn_cancel(t) (calls|=4)
#define qmi_txn_wait(t,to) (calls|=8, (t)->reply->resp.result=(error==4), error==3 ? -ETIMEDOUT : 0)
#include <stdlib.h>
C
sed -n '/^enum thermal_trend {/p' "$here/test.sh"
sed -n '/^struct cpufreq_cdev_device {/,/^};/p; /^static unsigned int state_to_cpufreq(/,/^}/p; /^static int cpufreq_cdev_set_state(/,/^}/p' "$cool/qti_cpufreq_cdev.c"
sed -n '/^struct devfreq_cdev_device {/,/^};/p; /^static int devfreq_cdev_set_state(/,/^}/p' "$cool/qti_devfreq_cdev.c"
sed -n '/^struct ddr_cdev {/,/^};/p; /^static int ddr_set_cur_state(/,/^}/p' "$cool/ddr_cdev.c"
sed -n '/^static int bcl_soc_get_trend(/,/^}/p; /^static int bcl_read_soc(/,/^}/p' "$bcl/bcl_soc.c"
sed -n '/^static int bcl_get_trend(/,/^}/p' "$bcl/bcl_pmic5.c"
sed -n '/^#define CPU_HOTPLUG_LEVEL/p; /^static int cpu_hot_set_cur_state(/,/^}/p' "$ctl/cpu_hotplug.c"
sed -n '/^static void qti_thermal_pm_notify(/,/^}/p' "$ctl/qti_thermal_vendor_hooks.c"
sed -n '/^int buffer_overflow_check(/,/^}/p' "$ctl/thermal_config.c"
sed -n '/^static int userspace_set_cur_state(/,/^}/p' "$qmi/qti_userspace_cdev.c"
cat <<'C'
struct qmi_handle { void *sock; };
struct qmi_tmd_instance { struct qmi_handle handle; struct qmi_cooling_device *tmd_cdev_list; };
struct qmi_ts_instance { struct qmi_handle handle; struct qmi_sensor *ts_sensor_list; };
struct qmi_service { unsigned node, port; };
struct sockaddr_qrtr { unsigned short family; unsigned node, port; };
#define AF_QIPCRTR 42
#define container_of(p,t,m) ((t *)(p))
static struct sockaddr_qrtr address;
static int connect_mock(const void *addr, int len)
{
    assert(locked && len==12);
    memcpy(&address,addr,len);
    return error;
}
#define kernel_connect(s,a,l,f) connect_mock(a,l)
C
sed -n '/^static int qmi_tmd_send_state_request(/,/^}/p; /^static int qmi_set_cur_state(/,/^}/p' "$qmi/qmi_cooling.c"
for file in qmi_cooling qmi_sensors_v2; do
    sed -n '/^static int thermal_qmi_new_server(/,/^}/p' "$qmi/$file.c" | sed "s/thermal_qmi_new_server/${file}_server/"
done
cat <<'C'
struct soc_state { long trip_temp; bool irq_enabled; };
static struct soc_state *bcl_perph;
#define schedule_work(w) do { assert(locked); calls++; } while (0)
typedef int irqreturn_t;
#define IRQ_HANDLED 1
#define THERMAL_EVENT_UNSPECIFIED 0
struct qpnp_tm_chip { struct thermal_zone_device *tz_dev; int irq, subtype; unsigned ntrips; };
static struct thermal_zone_device *expected_zone;
#define thermal_zone_device_update(z,e) do { assert((z)==expected_zone && !(e)); calls++; } while (0)
struct qmi_sensor { int last_reading, high_thresh, low_thresh; bool connection_active; struct qmi_sensor *ts_node; };
static int in_suspend;
#define atomic_read(a) (*(a))
#define qmi_ts_request(s,read) (calls+=1+(read),error)
#define pr_err(...)
C
sed -n '/^static int bcl_set_soc(/,/^}/p' "$bcl/bcl_soc.c"
sed -n '/^static irqreturn_t qpnp_tm_isr(/,/^}/p' "$ctl/qcom-spmi-temp-alarm.c"
sed -n '/^static int qmi_sensor_read(/,/^}/p; /^static int qmi_sensor_set_trips(/,/^}/p' "$qmi/qmi_sensors_v2.c"
for file in "$cool"/{qti_cpufreq_cdev,qti_devfreq_cdev,ddr_cdev} "$ctl/cpu_hotplug" "$qmi"/{qti_userspace_cdev,qmi_cooling}; do
    sed -n '/^static int .*_get_.*state(/,/^}/p' "$file.c"
done
cat <<'C'
struct notifier_block;
#define NOTIFY_OK 1
#undef schedule_work
#define schedule_work(w) do { assert(!locked); calls++; } while (0)
#define PM_HIBERNATION_PREPARE 1
#define PM_POST_HIBERNATION 2
#define PM_SUSPEND_PREPARE 3
#define PM_POST_SUSPEND 4
#define PM_RESTORE_PREPARE 5
#define PM_POST_RESTORE 6
#define atomic_set(p,v) (*(p)=(v))
#define list_for_each_entry(x,h,m) for ((x)=*(h); (x); (x)=(x)->m)
struct device_node { const char *name; };
struct device { struct qpnp_tm_chip *chip; struct device_node *of_node; };
#define dev_get_drvdata(d) ((d)->chip)
#define IRQF_TRIGGER_RISING 1
#define IRQF_TRIGGER_FALLING 2
#define IRQF_ONESHOT 0x2000
#define PM_SUSPEND_MEM 3
static int pm_suspend_target_state;
#define devm_free_irq(d,i,p) do { assert((d)->chip==(p) && (i)==(p)->irq); calls++; } while (0)
#define devm_request_threaded_irq(d,i,h,t,f,n,p) (assert((d)->chip==(p) && (i)==(p)->irq && !(h) && (t)==qpnp_tm_isr && (n)==(d)->of_node->name), calls=10*calls+2, vote=(f), error==1?-16:0)
#define qpnp_tm_init(p) (calls=10*calls+3, error==2?-5:0)
#define THERMAL_INT_TO_TRIP_PRIV(i) ((unsigned long)(i))
static int set_threshold(struct qpnp_tm_chip *chip, int trip, int temp, int type)
{
    assert(locked && chip->ntrips==trip);
    calls=10*calls+type;
    vote=temp;
    return error;
}
#define qpnp_tm_set_temp_dac_thresh(p,i,t) set_threshold(p,i,t,1)
#define qpnp_tm_set_temp_lite_thresh(p,i,t) set_threshold(p,i,t,2)
C
sed -n '/^#define QPNP_TM_SUBTYPE_GEN2/p; /^static int qpnp_tm_.*_configure_trip_temp(/,/^}/p; /^static int qpnp_tm_restore(/,/^}/p; /^static int qpnp_tm_freeze(/,/^}/p; /^static int qpnp_tm_suspend(/,/^}/p; /^static int qpnp_tm_resume(/,/^}/p' "$ctl/qcom-spmi-temp-alarm.c"
sed -n '/^static int battery_supply_callback(/,/^}/p' "$bcl/bcl_soc.c"
sed -n '/^static int qmi_sensor_pm_notify(/,/^}/p' "$qmi/qmi_sensors_v2.c"
for file in qmi_cooling qmi_sensors_v2; do
    sed -n '/^static void thermal_qmi_del_server(/,/^}/p' "$qmi/$file.c" | sed "s/thermal_qmi_del_server/${file}_disconnect/"
done
cat <<'C'
void evaluate(int id, int a, int b, int c, int err, unsigned *out)
{
    struct thermal_cooling_device dev;
    unsigned int levels[]={2400000,1800000,1100000,500000};
    unsigned long wide[]={2400000,1800000,1100000,500000};
    struct cpufreq_cdev_device cpu={.freq_table=levels,.max_state=3,.cur_state=a};
    struct devfreq_cdev_device gpu={.freq_table=wide,.max_state=3,.cur_state=a};
    struct ddr_cdev ddr={.freq_table=levels,.max_state=3,.cur_state=a};
    struct userspace_cdev user={a,3};
    struct qmi_tmd_instance instance={0};
    struct qmi_cooling_device modem={a,7,c,"modem",&instance};
    struct cpu_hot_cdev hot={c,a};
    struct bcl_peripheral_data pmic={a};
    struct thermal_zone_device tz={a,&pmic};
    struct thermal_trip trip={b,c};
    enum thermal_trend trend=THERMAL_TREND_STABLE;
    struct qmi_service svc={a,b};
    struct qmi_handle h={0};
    char buf[128]={0};
    int ret=0, val=0;
    calls=vote=0;
    error=err;
    switch(id) {
    case 0: cpu.qos_max_freq_req.active=c; dev.devdata=&cpu;
        ret=cpufreq_cdev_set_state(&dev,b); val=cpu.cur_state; break;
    case 1: dev.devdata=&gpu; ret=devfreq_cdev_set_state(&dev,b); val=gpu.cur_state; break;
    case 2: dev.devdata=&ddr; ret=ddr_set_cur_state(&dev,b); val=ddr.cur_state; break;
    case 3: dev.devdata=&hot; ret=cpu_hot_set_cur_state(&dev,b); val=hot.cpu_hot_state; break;
    case 4: dev.devdata=&user; ret=userspace_set_cur_state(&dev,b); val=user.cur_level; break;
    case 5: dev.devdata=&modem; ret=qmi_set_cur_state(&dev,b); val=modem.mtgn_state; break;
    case 6: ret=bcl_soc_get_trend(&tz,&trip,&trend); val=trend; break;
    case 7: ret=bcl_get_trend(&tz,&trip,&trend); val=trend; break;
    case 8: battery.capacity=a; ret=bcl_read_soc(&tz,&val); break;
    case 9: val=a; qti_thermal_pm_notify(NULL,&tz,&val); break;
    case 10: memset(buf,'x',a); ret=buffer_overflow_check(buf,b,c); break;
    case 11: case 12:
        ret=id==11?qmi_cooling_server(&h,&svc):qmi_sensors_v2_server(&h,&svc);
        val=address.family; vote=address.node; out[4]=address.port; break;
    case 13: {
        struct soc_state soc={a,c};
        bcl_perph=&soc;
        ret=bcl_set_soc(&tz,err,b);
        val=soc.trip_temp; out[4]=(unsigned long)soc.trip_temp >> 32;
        vote=soc.irq_enabled;
        bcl_perph=NULL;
        break;
    }
    case 14: {
        struct qpnp_tm_chip chip={&tz};
        expected_zone=&tz;
        ret=qpnp_tm_isr(a,&chip);
        expected_zone=NULL;
        break;
    }
    case 15: case 16: {
        struct qmi_sensor sensor={a,70000,10000,id==15?b:c};
        tz.devdata=&sensor;
        in_suspend=c;
        if (id==15) {
            val=~a;
            ret=qmi_sensor_read(&tz,&val);
        } else {
            ret=qmi_sensor_set_trips(&tz,a,b);
            val=sensor.high_thresh; vote=sensor.low_thresh;
        }
        break;
    }
    case 29: case 30: case 31: case 32: {
        struct qpnp_tm_chip chip={.irq=a,.subtype=b};
        struct device_node node={"alarm"};
        struct device device={&chip,&node};
        pm_suspend_target_state=c;
        int (*pm[])(struct device *)={qpnp_tm_freeze,qpnp_tm_suspend,qpnp_tm_restore,qpnp_tm_resume};
        ret=pm[id-29](&device);
        break;
    }
    case 33: case 34: {
        struct qpnp_tm_chip chip={.ntrips=a};
        trip.priv=ULONG_MAX;
        ret=id==33 ? qpnp_tm_temp_dac_configure_trip_temp(&trip,&chip)
                   : qpnp_tm_temp_lite_configure_trip_temp(&trip,&chip);
        val=chip.ntrips;
        out[4]=trip.priv;
        break;
    }
    case 35: {
        const char *names[]={"battery","Battery","usb","battery1","","batt"};
        struct supply_desc desc={names[a]};
        struct power_supply supply={.desc=&desc};
        struct soc_state soc={0};
        bcl_perph=&soc;
        ret=battery_supply_callback(NULL,b,&supply);
        bcl_perph=NULL;
        break;
    }
    case 36:
        in_suspend=a;
        ret=qmi_sensor_pm_notify(NULL,b,NULL);
        val=in_suspend;
        break;
    case 37: case 38: {
        struct qmi_cooling_device cool[8]={0};
        struct qmi_sensor sensors[8]={0};
        struct qmi_ts_instance ts={0};
        assert(a>=0 && a<=8);
        for (int j=a-1;j>=0;j--) {
            cool[j].connection_active=sensors[j].connection_active=(b>>j)&1;
            cool[j].qmi_node=instance.tmd_cdev_list;
            sensors[j].ts_node=ts.ts_sensor_list;
            instance.tmd_cdev_list=&cool[j];
            ts.ts_sensor_list=&sensors[j];
        }
        if (id==37) qmi_cooling_disconnect(&instance.handle,&svc);
        else qmi_sensors_v2_disconnect(&ts.handle,&svc);
        for (int j=0;j<a;j++)
            val|=(id==37?cool[j].connection_active:sensors[j].connection_active)<<j;
        break;
    }
    default: {
        typedef int (*getter)(struct thermal_cooling_device *, unsigned long *);
        static const getter getters[]={
            cpufreq_cdev_get_state, cpufreq_cdev_get_max_state,
            devfreq_cdev_get_state, devfreq_cdev_get_max_state,
            ddr_get_cur_state, ddr_get_max_state,
            cpu_hot_get_cur_state, cpu_hot_get_max_state,
            userspace_get_cur_state, userspace_get_max_state,
            qmi_get_cur_state, qmi_get_max_state
        };
        void *devices[]={&cpu,&gpu,&ddr,&hot,&user,&modem};
        unsigned long state=ULONG_MAX;
        assert(id>=17 && id<29);
        cpu.max_state=gpu.max_state=ddr.max_state=user.max_level=modem.max_level=b;
        dev.devdata=c?NULL:devices[(id-17)/2];
        ret=getters[id-17](&dev,&state);
        val=state; out[4]=state >> 32;
        break;
    }
    }
    assert(!locked);
    out[0]=ret; out[1]=val; out[2]=calls; out[3]=vote;
}
C
} >"$tmp/callbacks.c"
gcc -shared -fPIC -Werror=implicit-function-declaration -fsanitize=undefined -fno-sanitize-recover=all "$tmp/callbacks.c" -o "$tmp/thermal.so"
python3 "$here/compare.py" "$boot" "$tmp/thermal.so"
