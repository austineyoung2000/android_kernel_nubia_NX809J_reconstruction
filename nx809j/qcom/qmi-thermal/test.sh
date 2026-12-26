#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
src=${1:?Pass the thermal stage}/drivers/thermal/qcom
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
{
cat <<'C'
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <strings.h>
#define pr_debug(...) ((void)0)
#define pr_err(...) ((void)0)
struct thermal_cooling_device { void *devdata; };
struct userspace_cdev { unsigned cur_level, max_level; };
struct qmi_handle { int dummy; };
struct qmi_txn { struct tmd_set_mitigation_level_resp_msg_v01 *reply; };
struct sockaddr_qrtr;
struct qmi_tmd_instance { struct qmi_handle handle; int mutex; };
struct qmi_cooling_device {
    struct qmi_tmd_instance *tmd;
    char qmi_name[32];
    unsigned max_level, mtgn_state;
    bool connection_active;
};
struct tmd_set_mitigation_level_req_msg_v01 {
    struct { char mitigation_dev_id[33]; } mitigation_dev_id;
    uint8_t mitigation_level;
};
struct tmd_set_mitigation_level_resp_msg_v01 { struct { int result; } resp; };
#define QMI_RESULT_SUCCESS_V01 0
#define QMI_TMD_MITIGATION_DEV_ID_LENGTH_MAX_V01 32
#define strscpy strncpy
#define mutex_lock(m) assert(++*(m) == 1)
#define mutex_unlock(m) assert(--*(m) == 0)
static int fail, starts, sends, waits, cancels;
static int send_req(struct tmd_set_mitigation_level_req_msg_v01 *r)
{
    assert(!strcmp(r->mitigation_dev_id.mitigation_dev_id, "modem"));
    assert(r->mitigation_level == 3);
    sends++;
    return fail == 2 ? -EIO : 0;
}
#define qmi_txn_init(h,t,e,r) (starts++, (t)->reply=(r), fail == 1 ? -ENOMEM : 0)
#define qmi_send_request(h,d,t,id,l,e,r) send_req(r)
#define qmi_txn_cancel(t) cancels++
#define qmi_txn_wait(t,to) (waits++, (t)->reply->resp.result=(fail==4), fail==3 ? -ETIMEDOUT : 0)
struct qmi_sensor {
    const char *qmi_name;
    int last_reading, high_thresh, low_thresh, tz_dev, therm_notify_work;
};
struct qmi_ts_instance { struct qmi_handle handle; struct qmi_sensor sensor; };
struct ts_temp_report_ind_msg_v02 {
    struct { const char *sensor_id; } sensor_id;
    int temp, report_type, seq_num_valid, temp_valid;
};
static int queued;
#define QMI_TS_SENSOR_ID_LENGTH_MAX_V02 32
#define QMI_TS_TEMP_REPORT_CURRENT_TEMP_V02 0
#define container_of(p,type,field) ((type *)(p))
#define list_for_each_entry(p,h,n) for (p=&ts->sensor; p; p=NULL)
#define queue_work(q,w) queued++
C
sed -n '/^static int userspace_get_max_state/,/^static struct thermal_cooling_device_ops/{ /^static struct/!p; }' "$src/qti_userspace_cdev.c"
sed -n '/^static int qmi_tmd_send_state_request/,/^static struct thermal_cooling_device_ops/{ /^static struct/!p; }' "$src/qmi_cooling.c"
sed -n '/^static void qmi_ts_update_temperature/,/^static int qmi_ts_send_request/{ /^static int/!p; }' "$src/qmi_sensors_v2.c"
cat <<'C'
int main(void)
{
    struct userspace_cdev user = {0, 10};
    struct thermal_cooling_device dev = {&user};
    unsigned long state;
    assert(!userspace_get_max_state(&dev,&state) && state==10);
    for (int i=0; i<=10; ++i) {
        assert(!userspace_set_cur_state(&dev,i));
        assert(!userspace_set_cur_state(&dev,i));
        assert(!userspace_get_cur_state(&dev,&state) && state==i);
    }
    assert(userspace_set_cur_state(&dev,11)==-EINVAL && user.cur_level==10);
    struct qmi_tmd_instance svc = {0};
    struct qmi_cooling_device modem = {&svc,"modem",3,0,false};
    dev.devdata=&modem;
    assert(qmi_set_cur_state(&dev,4)==-EINVAL);
    assert(!qmi_set_cur_state(&dev,2) && modem.mtgn_state==2 && !starts);
    modem.connection_active=true;
    int expected[] = {0,-ENOMEM,-EIO,-ETIMEDOUT,1};
    for (fail=0; fail<5; ++fail) {
        modem.mtgn_state=0;
        assert(qmi_set_cur_state(&dev,3)==expected[fail]);
        assert(!svc.mutex && modem.mtgn_state==3);
        assert(!qmi_set_cur_state(&dev,3));
    }
    assert(starts==5 && sends==4 && waits==3 && cancels==1);
    struct qmi_ts_instance ts = {.sensor={"pa",0,80000,10000,1,0}};
    struct qmi_txn txn={0};
    struct ts_temp_report_ind_msg_v02 msg={{"PA"},80000,0,0,1};
#define report() qmi_ts_ind_cb_v02(&ts.handle,NULL,&txn,&msg)
    report();
    assert(ts.sensor.last_reading==80000 && !queued);
    msg.seq_num_valid=1;
    report();
    assert(queued==1);
    msg.seq_num_valid=0;
    msg.report_type=1;
    msg.temp=10000;
    report();
    assert(queued==2);
    msg.temp=10001;
    report();
    assert(queued==2 && ts.sensor.last_reading==10001);
    msg.temp=-2000;
    msg.temp_valid=0;
    report();
    msg.temp_valid=1;
    qmi_ts_ind_cb_v02(&ts.handle,NULL,NULL,&msg);
    msg.sensor_id.sensor_id="other";
    report();
    assert(queued==2 && ts.sensor.last_reading==10001);
    msg.sensor_id.sensor_id="pa";
    ts.sensor.tz_dev=0;
    report();
    assert(queued==2 && ts.sensor.last_reading==-2000);
    return 0;
}
C
} >"$tmp/test.c"
gcc -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all "$tmp/test.c" -o "$tmp/test"
"$tmp/test"
echo "Passed userspace cooling, QMI mitigation and temperature reports"
