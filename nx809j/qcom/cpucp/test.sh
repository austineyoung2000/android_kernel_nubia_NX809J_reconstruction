#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
src=${1:?Pass the CPUCP stage}/drivers
soc=$src/soc/qcom
thermal=$src/thermal/qcom
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
{
cat <<'C'
#include <stdint.h>
#include <stdbool.h>
#include <errno.h>
#include <stdio.h>
#include <assert.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
#define BIT(n) (1U<<(n))
#define container_of(p,t,m) ((t *)(p)) /* mock fields at offset zero */
#define pr_debug(...) ((void)0)
#define dev_dbg(...) ((void)0)
#define dev_err(...) ((void)0)
struct work_struct { int stub; };
struct thermal_pause_cdev {
    struct work_struct work;
    int thermal_pause_req, thermal_pause_level;
};
static int locked, attempts, resumes, failures, flip;
#define mutex_lock(m) assert(++locked==1)
#define mutex_unlock(m) assert(--locked==0)
static int thermal_pause_work(struct thermal_pause_cdev *dev)
{
    assert(locked);
    if (flip) dev->thermal_pause_req=0;
    return ++attempts<=failures ? -EBUSY : 0;
}
static int thermal_resume_work(struct thermal_pause_cdev *dev)
{
    assert(locked);
    resumes++;
    return 0;
}
struct thermal_trip;
struct thermal_zone_device { void *priv; };
#define thermal_zone_device_priv(z) ((z)->priv)
#define sched_clock() 42
#define QDHTT_DBG_DATA(...) ((void)0)
#define __packed __attribute__((packed))
#define strscpy strncpy
struct ops { int (*set_param)(void *,void *,u64,int,size_t); };
struct dyn_hw_trip {
    struct ops *ops;
    void *ph;
    u32 cluster_id;
    int last_thresh_req;
    u64 last_req_ts;
};
struct mbox_client;
struct qcom_cpucp_fast { uint8_t last_cpu; unsigned fast_cpus; };
#define cpumask_weight(p) __builtin_popcount(*(p))
#define cpumask_test_cpu(cpu,p) ((cpu)<8 && (*(p)&BIT(cpu)))
#define nr_cpu_ids 8
static int last=-1;
#define sched_walt_oscillate(cpu) (last=(cpu))
struct qcom_cpucp_mbox_desc {
    u32 send_reg, chan_stride, rx_reg, status_reg, clear_reg, map_reg, enable_reg, num_chans;
    bool v2_mbox;
};
struct qcom_cpucp_ipc { const struct qcom_cpucp_mbox_desc *desc; u32 tx_irq_base; };
struct mbox_chan { struct qcom_cpucp_ipc *mbox; void *con_priv; };
static u32 addr, payload;
#define writel(v,a) do { addr=(a); payload=(v); } while (0)
struct cpucp_buf { char buf[4096]; int cpy_idx, size; };
struct cpucp_log_info { struct work_struct work; int rem_len; char rem_buf[1024]; };
static struct cpucp_buf block;
static int ready, recycled, emitted;
static char output[4][1025];
#define spin_lock_irqsave(l,f) ((f)=1)
#define spin_unlock_irqrestore(l,f) assert(f)
#define list_empty(l) (!ready)
#define list_first_entry(l,t,n) (&block)
#define list_del(n) (ready=0)
#define list_add_tail(n,l) (recycled++)
#define print_to_trace(t,s) do { assert(emitted<4 && strlen(s)<=1024); strcpy(output[emitted++],s); } while (0)
C
sed -n '/^enum thermal_pause_levels {/,/^};/p; /^#define THERMAL_PAUSE_RETRY_COUNT/p; /^static void thermal_pause_update_work/,/^}/p' "$thermal/thermal_pause.c"
sed -n '/^#define DYN_TJ_SCMI_ALGO_STR/p; /^#define OL_TJ_THRESHOLD/p; /^struct dyn_hw_set_param_payload {/,/^} __packed/p; /^static int qcom_scmi_vp_set_trip_temp/,/^}/p; /^static int qcom_dynamic_hw_set_trip_temp/,/^}/p' "$thermal/qti_dynamic_hw_trip.c"
sed -n '/^#define FAST_MBOX_CPUMASK/p; /^static struct qcom_cpucp_fast qcom_cpucp_fast;/p; /^static void qcom_cpucp_fast_rx/,/^}/p' "$soc/cpucp_fast.c"
sed -n '/^#define CPUCP_SEND_IRQ_VAL/p; /^static int qcom_cpucp_mbox_send_data/,/^}/p; /^static const struct qcom_cpucp_mbox_desc .* = {/,/^};/p' "$soc/qcom_cpucp.c"
sed -n '/^#define MAX_PRINT_SIZE/p; /^static inline bool get_last_newline/,/^}/p; /^static void cpucp_log_work/,/^}/p' "$soc/cpucp_log.c"
sed -n '/^#define PMIC_PON_EVENT_PMIC_FAULT(/,/^};/p; /^static bool pmic_pon_event_is_secondary_fault/,/^}/p' "$soc/pmic-pon-log.c"
cat <<'C'
static int rc;
static int send_trip(void *ph, void *p, u64 tag, int id, size_t len)
{
    struct dyn_hw_set_param_payload *req=p;
    assert(id==1 && len==8 && !memcmp(&tag,"dyntj\0\0",8));
    assert(req->cluster_id==2 && req->trip_temp==83000);
    return rc;
}
static void feed(struct cpucp_log_info *info, const char *s)
{
    block.cpy_idx=1024;
    block.size=strlen(s);
    strcpy(block.buf+1024,s);
    ready=1;
    cpucp_log_work(&info->work);
    assert(!ready);
}
int main(void)
{
    struct thermal_pause_cdev dev={.thermal_pause_req=1};
    failures=6;
    thermal_pause_update_work(&dev.work);
    assert(attempts==6 && !dev.thermal_pause_level && !locked);
    flip=1;
    thermal_pause_update_work(&dev.work);
    assert(attempts==7 && resumes==1 && !dev.thermal_pause_level && !locked);
    struct dyn_hw_trip trip={.cluster_id=2};
    struct thermal_zone_device zone={&trip};
    struct ops ops={send_trip};
    assert(qcom_dynamic_hw_set_trip_temp(&zone,NULL,83000)==-EPERM);
    trip.ops=&ops;
    rc=-EIO;
    assert(qcom_dynamic_hw_set_trip_temp(&zone,NULL,83000)==-EIO);
    assert(!trip.last_req_ts && !trip.last_thresh_req);
    rc=0;
    assert(!qcom_dynamic_hw_set_trip_temp(&zone,NULL,83000));
    assert(trip.last_req_ts==42 && trip.last_thresh_req==83000);
    // Compare paired lock initialization bounds from the two ARM64 probes.
    for (unsigned n=1; n<=256; n++) {
        unsigned stock=n<3 ? 0 : n-((n&1) ? 1 : 2);
        unsigned trial=n<3 ? 0 : (n-1)&~1U;
        assert(stock==trial && stock<n && n-stock<=2 && !(stock&1));
    }
    struct qcom_cpucp_ipc ipc={.desc=&cpucp_mbox_desc};
    struct mbox_chan ch={.mbox=&ipc};
    assert(!qcom_cpucp_mbox_send_data(&ch,NULL) && addr==12 && payload==BIT(28));
    ipc.desc=&cpucp_v2_mbox_desc;
    assert(!qcom_cpucp_mbox_send_data(&ch,NULL) && addr==12);
    for (uintptr_t i=0;i<8;i++) {
        ch.con_priv=(void *)i;
        u32 val=100+i;
        assert(!qcom_cpucp_mbox_send_data(&ch,&val));
        assert(addr==0x104+8*i && payload==val);
    }
    u64 msg=0x103;
    qcom_cpucp_fast_rx(NULL,&msg);
    assert(last==-1);
    qcom_cpucp_fast.fast_cpus=BIT(3);
    qcom_cpucp_fast_rx(NULL,&msg);
    assert(last==3);
    msg=4;
    qcom_cpucp_fast_rx(NULL,&msg);
    assert(last==3);
    msg=255;
    qcom_cpucp_fast_rx(NULL,&msg);
    assert(last==255);
    struct cpucp_log_info info={0};
    feed(&info,"one\ntw");
    assert(info.rem_len==2 && emitted==1 && !strcmp(output[0],"one"));
    feed(&info,"o\n");
    assert(!info.rem_len && emitted==2 && !strcmp(output[1],"two"));
    char full[1025];
    memset(full,'a',1024);
    full[1024]=0;
    feed(&info,full);
    assert(emitted==3 && recycled==3 && !strcmp(output[2],full));
    for (int i=0;i<256;i++)
        assert(pmic_pon_event_is_secondary_fault(i)==(i>=16 && i<=142));
    puts("Passed pause, trip, mailbox, FAST, log worker and PMIC event checks");
}
C
} >"$tmp/test.c"
gcc -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all "$tmp/test.c" -o "$tmp/test"
"$tmp/test"
