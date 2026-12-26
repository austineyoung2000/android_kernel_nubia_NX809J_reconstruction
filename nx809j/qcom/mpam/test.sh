#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
stage=${1:?Pass the MPAM stage}
base=$stage/drivers/soc/qcom
src=$base/mpam
inc=$stage/include/soc/qcom
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
{
cat <<'C'
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define __packed __attribute__((packed))
#define pr_err(...) ((void)0)
#define dev_err(...) ((void)0)
#define unlikely(x) (x)
#define strscpy(d,s,n) snprintf(d,n,"%s",s)
#define kstrtouint(s,b,v) (sscanf(s,"%u",v)==1 ? 0 : -EINVAL)
static int kstrtobool(const char *s, bool *out)
{
    if (strcmp(s,"0") && strcmp(s,"1")) return -EINVAL;
    *out=*s=='1';
    return 0;
}
C
sed -n '/^#define PARTID_RESERVED/p; /^enum msc_id {/,/^};/p; /^enum mpam_config_mode {/,/^};/p; /^struct mpam_set_cache_partition {/,/^} __packed/p; /^struct platform_mpam_bw_monitor_cfg {/,/^} __packed/p' "$inc/mpam.h"
sed -n '/^enum msc_qcom_id {/,/^};/p; /^struct qcom_msc_id {/,/^} __packed/p; /^struct msc_query {/,/^} __packed/p; /^enum mpam_state {/,/^};/p' "$inc/mpam_msc.h"
cat <<'C'
struct vendor_ops { int (*set_param)(void *,void *,uint64_t,int,size_t); };
static struct vendor_ops *ops;
static void *ph;
struct config_item;
struct cpu_mpam_partition {
    struct { unsigned capacity,cpbm,dspri,slc_partition_id; } val[MSC_MAX];
};
static struct cpu_mpam_partition cpu;
#define get_part_id(i) 3
#define to_partition(i) (&cpu)
struct platform_mpam_item { unsigned msc_id,client_id; bool monitor_enabled; };
static struct platform_mpam_item platform={.msc_id=2,.client_id=1};
#define get_pm_item(i) (&platform)
struct device { void *priv; };
#define dev_get_drvdata(d) ((d)->priv)
struct monitor_ops { int (*mon_stats_read)(struct device *,void *,void *); };
struct qcom_mpam_msc {
    unsigned msc_id, mpam_available;
    struct qcom_msc_id qcom_msc_id;
    struct monitor_ops *ops;
    struct device *dev;
    void *msc_capability;
};
struct slc_client_capability { bool enabled; struct { int num_part_id; } client_info; };
struct qcom_slc_capability { int num_clients; struct slc_client_capability slc_client_cap[2]; };
struct slc_mpam_item { int client_id,part_id; };
static struct qcom_mpam_msc *active;
#define list_for_each_entry(p,h,n) for (p=active; p; p=NULL)
enum { CACHE_CAPACITY_CONFIG=0, APPS=0, GPU=1 };
union mon_values { struct { int slc_mon_function; } ref; };
struct cache_allocation { int client_input_ext[2]; };
static int calls, fail_at, send_rc, reads;
static struct mpam_set_cache_partition sent;
static int send_param(void *ctx,void *payload,uint64_t tag,int id,size_t size)
{
    assert(tag==0x4D50414D4558544EULL);
    calls++;
    if (id==1) {
        assert(size==32);
        memcpy(&sent,payload,size);
    } else {
        struct platform_mpam_bw_monitor_cfg *p=payload;
        assert(id==5 && size==24 && p->msc_id==2 && p->client_id==1);
        assert(p->config_ctrl==!platform.monitor_enabled);
    }
    return send_rc;
}
static int read_stats(struct device *dev,void *query,void *result)
{
    union mon_values *m=result;
    assert(m->ref.slc_mon_function==0);
    reads++;
    return -EAGAIN;
}
static int msc_system_get_partition(int id,struct msc_query *q,int *gear)
{
    assert(id==SLC && q->client_id==calls && q->part_id==0);
    if (++calls==fail_at) return -EIO;
    *gear=calls+4;
    return 0;
}
C
sed -n '/^#define MPAM_ALGO_STR/p; /^enum mpam_set_param_ids {/,/^};/p; /^int qcom_mpam_set_cache_partition(/,/^}/p; /^int qcom_mpam_set_platform_bw_monitor(/,/^}/p' "$src/mpam.c"
sed -n '/^static void cpu_mpam_set_param(/,/^}/p' "$src/cpu_mpam.c"
sed -n '/^static ssize_t platform_mpam_enable_monitor_store(/,/^}/p' "$src/platform_mpam.c"
sed -n '/^struct qcom_mpam_msc \*qcom_msc_lookup(/,/^}/p; /^static struct qcom_mpam_msc \*msc_param_verification(/,/^}/p; /^int msc_system_mon_alloc_info(/,/^}/p' "$src/mpam_msc.c"
sed -n '/^static int qcom_mpam_msc_enabled(/,/^}/p; /^static struct qcom_mpam_msc \*slc_capability_check(/,/^}/p' "$src/mpam_msc_slc.c"
sed -n '/^static inline int set_msc_query(/,/^}/p' "$src/slc_mpam.c"
sed -n '/^static struct msc_query msc_queries\[\] = {/,/^};/p; /^static int save_gear_for_client(/,/^}/p' "$base/qcom_cache_allocation.c"
cat <<'C'
int main(void)
{
    assert(qcom_mpam_set_cache_partition(&sent)==-EPERM && !calls);
    struct vendor_ops vendor={send_param};
    ops=&vendor;
    cpu_mpam_set_param(NULL,MSC_1,"cpbm=7,cmax=15,prio=2,slc_partid=4");
    assert(calls==1 && sent.msc_id==1 && sent.part_id==19 && sent.mpam_config_ctrl==6);
    assert(sent.cache_capacity==15 && sent.cpbm_mask==7 && sent.dspri==2 && sent.slc_partition_id==4);
    send_rc=-EIO;
    cpu_mpam_set_param(NULL,MSC_1,"cpbm=3");
    assert(cpu.val[1].cpbm==7 && sent.cpbm_mask==3);
    send_rc=0;
    cpu_mpam_set_param(NULL,MSC_1,"cpbm=0");
    assert(!sent.cache_capacity && sent.cpbm_mask==1 && !cpu.val[1].cpbm);
    calls=0;
    assert(platform_mpam_enable_monitor_store(NULL,"bad",3)==3 && !calls);
    send_rc=-EIO;
    assert(platform_mpam_enable_monitor_store(NULL,"1",1)==1 && !platform.monitor_enabled);
    send_rc=0;
    platform_mpam_enable_monitor_store(NULL,"1",1);
    platform_mpam_enable_monitor_store(NULL,"1",1);
    assert(platform.monitor_enabled && calls==2);
    platform_mpam_enable_monitor_store(NULL,"0",1);
    assert(!platform.monitor_enabled && calls==3);
    struct monitor_ops mon={0};
    struct qcom_mpam_msc m={.msc_id=SLC,.ops=&mon,.qcom_msc_id={3,0,SLC}};
    struct device d={&m};
    struct msc_query q={0};
    union mon_values value={.ref={99}};
    struct slc_mpam_item item={1,2};
    assert(set_msc_query(&q,&item)==-ENODEV);
    assert(msc_system_mon_alloc_info(SLC,&q,&value)==-EINVAL);
    active=&m;
    assert(!set_msc_query(&q,&item) && q.client_id==1 && q.part_id==2);
    assert(q.qcom_msc_id.idx==3 && q.qcom_msc_id.qcom_msc_type==SLC);
    assert(msc_system_mon_alloc_info(SLC,&q,&value)==-EINVAL);
    m.mpam_available=MPAM_AVAILABLE;
    assert(msc_system_mon_alloc_info(SLC,NULL,&value)==-EINVAL);
    assert(msc_system_mon_alloc_info(SLC,&q,NULL)==-EINVAL);
    assert(msc_system_mon_alloc_info(9,&q,&value)==-EINVAL);
    q.qcom_msc_id.qcom_msc_type=L2;
    assert(msc_system_mon_alloc_info(SLC,&q,&value)==-EINVAL && value.ref.slc_mon_function==99);
    m.qcom_msc_id.qcom_msc_type=L2;
    assert(!msc_system_mon_alloc_info(SLC,&q,&value) && !value.ref.slc_mon_function);
    m.qcom_msc_id.qcom_msc_type=q.qcom_msc_id.qcom_msc_type=SLC;
    assert(!msc_system_mon_alloc_info(SLC,&q,&value));
    mon.mon_stats_read=read_stats;
    assert(msc_system_mon_alloc_info(SLC,&q,&value)==-EAGAIN && reads==1);
    assert(!slc_capability_check(&d,&q));
    struct qcom_slc_capability caps={.num_clients=2};
    m.msc_capability=&caps;
    caps.slc_client_cap[1].enabled=true;
    caps.slc_client_cap[1].client_info.num_part_id=3;
    for (int client=0;client<4;client++) for(int part=0;part<5;part++) {
        q.client_id=client;
        q.part_id=part;
        assert(slc_capability_check(&d,&q)==((client==1 && part<3)?&m:NULL));
    }
    for (fail_at=0;fail_at<=2;fail_at++) {
        struct cache_allocation cache={0};
        calls=0;
        assert(save_gear_for_client(&cache)==(fail_at?-EIO:0));
        assert(calls==(fail_at==1?1:2));
        assert(cache.client_input_ext[0]==(fail_at==1?0:5));
        assert(cache.client_input_ext[1]==(fail_at?0:6));
    }
    puts("Seven MPAM and cache allocation host checks passed");
}
C
} >"$tmp/test.c"
gcc -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all "$tmp/test.c" -o "$tmp/test"
"$tmp/test"
