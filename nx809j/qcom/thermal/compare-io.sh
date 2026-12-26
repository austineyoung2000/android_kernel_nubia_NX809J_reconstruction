#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
boot=${1:?Stock module directory}
bcl=${2:?Battery limits stage}/drivers/thermal/qcom/bcl_soc.c
alarm=${3:?Thermal control stage}/drivers/thermal/qcom/qcom-spmi-temp-alarm.c
sensor=${4:?QMI thermal stage}/drivers/thermal/qcom/qmi_sensors_v2.c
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
#include <stdlib.h>
typedef uint8_t u8;
typedef uint16_t u16;
static int locked, failure, original;
static unsigned *out;
#define mutex_lock(m) assert(++locked==1)
#define mutex_unlock(m) assert(--locked==0)
#define mutex_is_locked(m) locked
#define WARN_ON(x) assert(!(x))
#define pr_debug(...)
#define pr_err(...)
#define dev_err(...)
#define dev_warn(...)
#define BIT(x) (1U<<(x))
#define GENMASK(h,l) ((2U<<(h))-(1U<<(l)))
#define FIELD_PREP(m,x) (((x)<<__builtin_ctz(m))&(m))
#define THERMAL_TEMP_INVALID (-274000)
#define THERMAL_TRIP_CRITICAL 3
#define THERMAL_TRIP_PRIV_TO_INT(p) ((unsigned)(p))
struct thermal_trip { int type; unsigned priv; };
struct thermal_zone_device { void *devdata; };
#define thermal_zone_device_priv(z) ((z)->devdata)
struct qpnp_tm_chip {
    const long (*temp_map)[4][3];
    unsigned subtype, dig_revision, thresh;
    bool adc;
    long temp_dac_map[3];
};
static int qpnp_tm_read(struct qpnp_tm_chip *chip, int addr, u8 *v)
{
    assert(locked);
    out[2]=10*out[2]+1;
    out[3]=addr;
    *v=original;
    return failure==1?-EIO:0;
}
static int qpnp_tm_write(struct qpnp_tm_chip *chip, int addr, u8 v)
{
    assert(locked && (!out[2] || out[3]==addr));
    out[2]=10*out[2]+2;
    out[3]=addr;
    out[4]=v;
    return failure==2?-EIO:0;
}
C
sed -n '/^#define QPNP_TM_REG_DIG_MINOR/,/^static const long temp_map_lite_shutdown/p; /^static const long temp_map_lite_shutdown/,/^};/{ /^static const long temp_map_lite_shutdown/!p; }; /^static int qpnp_tm_set_temp_.*_thresh(/,/^}/p; /^static int qpnp_tm_update_critical_trip_temp(/,/^}/p; /^static int qpnp_tm_set_.*trip_temp(/,/^}/p' "$alarm"
cat <<'C'
struct work_struct { int unused; };
struct power_supply { int capacity; };
union power_supply_propval { int intval; };
static struct power_supply battery;
#define power_supply_get_by_name(n) (&battery)
#define power_supply_get_property(p,k,v) (out[2]++, (v)->intval=(p)->capacity, failure)
static struct {
    struct thermal_zone_device *tz_dev;
    int trip_val, trip_temp;
    bool irq_enabled;
} soc, *bcl_perph=&soc;
#define THERMAL_TRIP_VIOLATED 2
#define thermal_zone_device_update(z,e) do { assert(!locked && (z) && (e)==2); out[3]++; } while (0)
struct qmi_ts_instance { int unused; };
struct qmi_sensor {
    struct work_struct therm_notify_work;
    struct thermal_zone_device *tz_dev;
    struct qmi_ts_instance *ts;
    char qmi_name[33];
    int high_thresh, low_thresh;
};
#define container_of(p,t,m) ((t *)(p))
struct qmi_elem_info { int unused; };
struct qmi_response_type_v01 { u16 result; };
struct qmi_txn { struct qmi_response_type_v01 *reply; };
struct ts_register_notification_temp_resp_msg_v02 { struct qmi_response_type_v01 resp; };
struct ts_register_notification_temp_req_msg_v02 {
    struct { char sensor_id[33]; } sensor_id;
    u8 send_current_temp_report, temp_threshold_high_valid;
    int temp_threshold_high;
    u8 temp_threshold_low_valid;
    int temp_threshold_low;
    u8 seq_num_valid;
    unsigned seq_num;
};
#define QMI_TS_SENSOR_ID_LENGTH_MAX_V02 32
#define QMI_TS_REGISTER_NOTIFICATION_TEMP_REQ_V02 50
#define TS_REGISTER_NOTIFICATION_TEMP_REQ_MSG_V02_MAX_MSG_LEN 61
#define ts_register_notification_temp_req_msg_v02_ei NULL
#define ts_register_notification_temp_resp_msg_v02_ei NULL
#define QMI_RESULT_SUCCESS_V01 0
#define strscpy strncpy
#define qmi_txn_init(h,t,e,r) (assert(locked),out[2]=1,(t)->reply=(r),failure==1?-ENOMEM:0)
#define qmi_txn_cancel(t) (out[2]=10*out[2]+3)
#define qmi_txn_wait(t,to) (out[2]=10*out[2]+4,(t)->reply->result=(failure==4),failure==3?-ETIMEDOUT:0)
static int capture(int id, size_t len, struct ts_register_notification_temp_req_msg_v02 *r)
{
    assert(locked && id==50 && len==61 && !strcmp(r->sensor_id.sensor_id,"modem"));
    assert(!r->seq_num);
    out[1]=r->send_current_temp_report | r->temp_threshold_high_valid<<1 |
           r->temp_threshold_low_valid<<2 | r->seq_num_valid<<3;
    out[2]=10*out[2]+2;
    out[3]=r->temp_threshold_high;
    out[4]=r->temp_threshold_low;
    return failure==2?-EIO:0;
}
#define qmi_send_request(h,d,t,id,l,e,r) capture(id,l,r)
C
sed -n '/^static int bcl_read_soc(/,/^}/p; /^static void bcl_evaluate_soc(/,/^}/p' "$bcl"
sed -n '/^static void qmi_ts_thresh_notify(/,/^}/p; /^static int qmi_ts_send_request(/,/^}/p; /^static int qmi_ts_request(/,/^}/p' "$sensor"
cat <<'C'
void evaluate(int i, int a, int b, int c, int err, unsigned *result)
{
    struct qpnp_tm_chip chip={.temp_map=(a&1)?&temp_map_gen2_v1:&temp_map_gen1,
        .subtype=8+(a&1), .dig_revision=c, .adc=!!(a&2), .thresh=99};
    struct thermal_zone_device tz={&chip};
    struct thermal_trip trip={.type=a>>2,.priv=a};
    struct qmi_ts_instance ts={0};
    struct qmi_sensor sensor={.tz_dev=&tz,.ts=&ts,.qmi_name="modem",.high_thresh=a,.low_thresh=b};
    int rc=0;
    out=result;
    failure=err;
    original=c&255;
    if (a>=0 && a<3) chip.temp_dac_map[a]=c>>8;
    locked=i<3;
    switch(i) {
    case 0: rc=qpnp_tm_set_temp_dac_thresh(&chip,a,b); break;
    case 1: rc=qpnp_tm_set_temp_lite_thresh(&chip,a,b); break;
    case 2: rc=qpnp_tm_update_critical_trip_temp(&chip,b); break;
    case 3: rc=qpnp_tm_set_temp_dac_trip_temp(&tz,&trip,b); break;
    case 4: rc=qpnp_tm_set_temp_lite_trip_temp(&tz,&trip,b); break;
    case 5: rc=qpnp_tm_set_trip_temp(&tz,&trip,b); break;
    case 6:
        battery.capacity=a;
        soc.tz_dev=(c&1)?&tz:NULL;
        soc.trip_temp=b; soc.irq_enabled=c&2; soc.trip_val=-1;
        bcl_evaluate_soc(NULL);
        out[1]=soc.trip_val;
        break;
    case 7: qmi_ts_thresh_notify(&sensor.therm_notify_work); break;
    case 8: rc=qmi_ts_request(&sensor,c); break;
    case 9: {
        struct ts_register_notification_temp_req_msg_v02 req={.sensor_id={"modem"},
            .temp_threshold_high=a,.temp_threshold_low=b};
        struct qmi_response_type_v01 resp={0};
        rc=qmi_ts_send_request(&ts,50,61,NULL,NULL,&req,&resp,&resp);
        break;
    }
    default: abort();
    }
    assert(locked==(i<3));
    locked=0;
    out[0]=rc;
    if (i==2 || i==5) out[1]=chip.thresh;
    else if (i<6 && a>=0 && a<3) out[1]=chip.temp_dac_map[a];
}
C
} >"$tmp/io.c"
gcc -shared -fPIC -Werror=implicit-function-declaration -fsanitize=undefined -fno-sanitize-recover=all "$tmp/io.c" -o "$tmp/io.so"
python3 "$here/compare-io.py" "$boot" "$tmp/io.so"
