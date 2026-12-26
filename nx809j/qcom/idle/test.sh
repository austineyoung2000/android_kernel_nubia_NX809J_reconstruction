#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
stage=${1:?Pass the idle build directory}
src=$stage/drivers
soc=$src/soc/qcom
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
{
cat <<'C'
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <errno.h>
#include <string.h>
#include <assert.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
typedef int64_t s64;
#define pr_err(...) ((void)0)
#define pr_info(...) ((void)0)
#define min(a,b) ((a)<(b)?(a):(b))
#define max(a,b) ((a)>(b)?(a):(b))
struct bwmon_second_map {u32 src_freq,dst_freq;};
struct bw_hwmon {struct bwmon_second_map *second_map;};
struct kobject;
struct attribute;
struct memlat_group {u32 hw_min_freq,hw_max_freq,hw_type;};
struct memlat_mon {struct memlat_group *memlat_grp; u32 min_freq,max_freq,type,index; int sysfs_lock;};
static struct memlat_group grp0={100,900,3};
static struct memlat_mon mon0={&grp0,200,700,4,2,0};
struct qcom_scmi_vendor_ops {int (*set_param)(void *,void *,u64,int,size_t);};
static struct {void *ph; struct qcom_scmi_vendor_ops *ops;} firmware, *memlat_data=&firmware;
#define to_memlat_mon(k) (&mon0)
#define CPUCP_MON 4
#define kstrtouint(b,r,v) (sscanf(b,"%u",v)==1?0:-EINVAL)
#define mutex_lock(p) assert(++*(p)==1)
#define mutex_unlock(p) assert(--*(p)==0)
static bool suspend_in_progress, sleep_disabled, active, allowed;
struct lpm_cpu {int last_idx; u64 bias;};
static struct lpm_cpu gov;
#define IS_ENABLED(c) 1
#define per_cpu_ptr(p,c) (&gov)
#define check_cpu_isactive(c) active
#define sched_lpm_disallowed_time(c,b) (*(b)=77,allowed)
struct thermal_zone_device;
struct platform_device;
static void *base;
static int fail, hooks, pending, unmapped;
static int resources;
static int take(int bit)
{
    if (fail==bit) return -EBUSY;
    assert(!(resources&bit));
    resources|=bit;
    return 0;
}
static void drop(int bit)
{
    assert(resources&bit);
    assert(!pending && !hooks && resources<2*bit);
    resources&=~bit;
}
static void *dev,*unfreeze_eventqueue;
#define class_register(...) take(128)
#define device_create(...) (take(256)?NULL:&resources)
#define IS_ERR(x) (!(x))
#define PTR_ERR(x) (-EBUSY)
#define create_workqueue(...) (take(512)?NULL:&resources)
#define sysfs_create_group(...) take(1024)
#define sysfs_remove_group(...) drop(1024)
#define destroy_workqueue(x) do {assert(x);drop(512);} while(0)
#define device_destroy(...) drop(256)
#define class_unregister(...) drop(128)
#define register_trace_android_vh_do_send_sig_info(...) attach(16)
#define register_trace_android_vh_binder_proc_transaction_finish(...) attach(32)
#define register_trace_android_vh_binder_trans(...) attach(64)
#define unregister_trace_android_vh_do_send_sig_info(...) detach(16)
#define unregister_trace_android_vh_binder_proc_transaction_finish(...) detach(32)
#define unregister_trace_android_vh_binder_trans(...) detach(64)
static int attach(int bit)
{
    if (fail==bit) return -EBUSY;
    assert(!(hooks&bit));
    hooks|=bit;
    return 0;
}
static void detach(int bit)
{
    assert(hooks&bit);
    hooks&=~bit;
    pending=1;
}
#define of_iomap(n,i) (fail==0?NULL:&hooks)
#define register_trace_android_vh_thermal_pm_notify_suspend(...) attach(1)
#define register_trace_prio_android_vh_cpuidle_psci_enter(...) attach(2)
#define register_trace_prio_android_vh_cpuidle_psci_exit(...) attach(4)
#define register_syscore_ops(...) assert(!attach(8))
#define unregister_trace_android_vh_thermal_pm_notify_suspend(...) detach(1)
#define unregister_trace_android_vh_cpuidle_psci_enter(...) detach(2)
#define unregister_trace_android_vh_cpuidle_psci_exit(...) detach(4)
#define unregister_syscore_ops(...) detach(8)
#define tracepoint_synchronize_unregister() do {assert(!hooks);pending=0;} while(0)
#define iounmap(p) do {assert((p) && !pending && !hooks);unmapped++;} while(0)
#define sysfs_streq(a,b) (!strcmp(a,b))
struct qlpmm_ss_clks_info {
    char resource_name[41];
    int lpm_resource_count,num_clk_enabled;
    struct {char clock_name[41]; int count; u64 last_on_ts,last_off_ts;} data[2];
};
struct qlpmm_ss_info {struct qlpmm_ss_clks_info ci;};
C
sed -n '/^static u32 get_dst_from_map(.*)$/,/^}/p' "$soc/dcvs/bwmon.c"
sed -n '/^#define SCMI_VENDOR_MSG/p; /^#define MEMLAT_ALGO_STR/p; /^enum scmi_memlat_protocol_cmd {/,/^};/p; /^struct scalar_param_msg {/,/^};/p; /^static ssize_t store_min_freq(/,/^}/p; /^static ssize_t store_max_freq(/,/^}/p' "$soc/dcvs/memlat.c"
sed -n '/^static bool lpm_disallowed(/,/^}/p' "$src/cpuidle/governors/qcom-lpm.c"
sed -n '/^static u64 suspend_ns/,/^static int __init/{ /^static int __init/!p; }' "$soc/msm_show_epoch.c"
sed -n '/^static void zte_thermal_pm_notify_suspend/,/^}/p; /^static int msm_show_resume_probe/,/^}/p; /^static void  msm_show_resume_remove/,/^}/p' "$src/irqchip/msm_show_resume_irq.c"
sed -n '/^#define QLPMM_MAX_NAME_LEN/p' "$stage/include/soc/qcom/qcom_lpm_monitor.h"
sed -n '/^static void qlpmm_ss_data_ops/,/^}/p' "$soc/qcom_lpm_monitor.c"
sed -n '/^enum fltr_idx {/,/^};/p' "$stage/include/soc/qcom/slc_perfmon_scmi.h"
sed -n '/^static bool find_filter_index(/,/^}/p' "$soc/slc_perfmon.c"
cat <<'C'
static int send_rc, calls, last_cmd;
static u32 sent;
static int send_param(void *ph,void *msg,u64 algo,int cmd,size_t size)
{
    struct scalar_param_msg *m=msg;
    assert(mon0.sysfs_lock==1 && size==12 && algo==0x4D454D4C4154ULL);
    assert(m->hw_type==3 && m->mon_idx==2);
    sent=m->val;
    last_cmd=cmd;
    calls++;
    return send_rc;
}
int main(void)
{
    struct bw_hwmon hw={0};
    assert(!get_dst_from_map(&hw,500));
    struct bwmon_second_map table[]={{100,10},{200,30},{500,70},{0,0}};
    hw.second_map=table;
    for (unsigned i=0;i<1000;i++)
        assert(get_dst_from_map(&hw,i)==(i<=100?10:i<=200?30:70));
    struct qcom_scmi_vendor_ops ops={send_param};
    firmware.ops=&ops;
    assert(store_min_freq(NULL,NULL,"bad",3)==-EINVAL && !calls);
    assert(store_min_freq(NULL,NULL,"99",2)==2 && sent==100 && mon0.min_freq==100);
    assert(last_cmd==MEMLAT_SET_MIN_FREQ);
    assert(store_max_freq(NULL,NULL,"990",3)==3 && sent==900 && mon0.max_freq==900);
    assert(last_cmd==MEMLAT_SET_MAX_FREQ);
    send_rc=-EIO;
    assert(store_min_freq(NULL,NULL,"1000",4)==-EIO && sent==900 && mon0.min_freq==100);
    assert(store_max_freq(NULL,NULL,"50",2)==-EIO && sent==100 && mon0.max_freq==900);
    assert(!mon0.sysfs_lock && calls==4);
    for (int i=0;i<32;i++) {
        active=i&1; suspend_in_progress=i&2; sleep_disabled=i&4; allowed=i&8;
        int duration=(i&16)?-1:1;
        gov=(struct lpm_cpu){1,0};
        bool veto=active && !suspend_in_progress && !sleep_disabled && duration>=0 && !allowed;
        assert(lpm_disallowed(duration,0)==(suspend_in_progress ||
            (active && (sleep_disabled || duration<0 || !allowed))));
        assert(gov.bias==(veto?77:0) && gov.last_idx==!veto);
    }
    msm_show_suspend_epoch_val(NULL,1ULL<<40,123);
    msm_show_resume_epoch_val(NULL,456);
    assert(suspend_ns==(1ULL<<40) && suspend_cycles==123 && resume_cycles==456);
    int wake=0;
    zte_thermal_pm_notify_suspend(NULL,NULL,&wake);
    assert(wake==1);
    assert(msm_show_resume_probe(NULL)==-ENXIO && !unmapped);
    for (fail=1;fail<=1024;fail*=2) {
        if (fail==8) continue;
        unmapped=0;
        assert(msm_show_resume_probe(NULL)==(fail==512?-ENOMEM:-EBUSY) && !resources && unmapped==1 && !hooks && !pending);
    }
    fail=-1;
    unmapped=0;
    assert(!msm_show_resume_probe(NULL) && hooks==127 && resources==1920);
    msm_show_resume_remove(NULL);
    assert(!resources && unmapped==1 && !hooks && !pending);
    struct qlpmm_ss_info ss={.ci={"audio",1,2,{{"a",3,4,5},{"b",9,10,11}}}};
    struct qlpmm_ss_clks_info out={0};
    qlpmm_ss_data_ops(&out,&ss);
    assert(!strcmp(out.resource_name,"audio") && out.num_clk_enabled==2);
    assert(!strcmp(out.data[1].clock_name,"b") && out.data[1].count==9 &&
        out.data[1].last_on_ts==10 && out.data[1].last_off_ts==11);
    u8 idx=7;
    assert(find_filter_index("FILTER0",&idx) && idx==0);
    assert(find_filter_index("FILTER1",&idx) && idx==1);
    assert(!find_filter_index("FILTER2",&idx) && idx==1);
    puts("Seven idle, resume and performance host checks passed");
}
C
} >"$tmp/test.c"
gcc -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all "$tmp/test.c" -o "$tmp/test"
"$tmp/test"
