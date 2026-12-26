#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
header=${1:?Pass the idle build directory}/drivers/irqchip/freezer.h
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
{
cat <<'C'
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <signal.h>
#include <string.h>
#define noinline __attribute__((noinline))
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x)=(v))
#define min(a,b) ({int n=(a); n<(b)?n:(b);})
#define pr_err(...) ((void)0)
#define pr_warn(...) ((void)0)
#define pr_info(...) ((void)0)
#define kfree free
#define kzalloc(n,g) (oom?NULL:calloc(1,n))
#define INIT_WORK(w,f) ((w)->fn=(f))
#define TF_ONE_WAY 1
#define KOBJ_CHANGE 2
struct device {int kobj;};
struct device_attribute;
struct binder_thread;
struct binder_transaction;
struct work_struct {void (*fn)(struct work_struct *);};
struct cgroup {struct {bool freeze;} freezer;};
struct nx_freezer {int css; unsigned state;};
struct task_struct {struct nx_freezer f; struct cgroup *cg; struct {unsigned val;} uid; int pid;};
struct binder_proc {struct task_struct *tsk; struct {size_t free_async_space;} alloc;};
struct binder_transaction_data {unsigned flags;};
static int depth,oom,n;
#define rcu_read_lock() (++depth)
#define rcu_read_unlock() assert(--depth>=0)
#define task_css(t,id) (assert(depth), &(t)->f.css)
#define task_dfl_cgroup(t) (assert(depth), (t)->cg)
#define task_uid(t) ((t)->uid)
static struct work_struct *jobs[4];
#define queue_work(q,w) do {assert((q) && n<4);jobs[n++]=(w);} while(0)
static char msg[100];
static void kobject_uevent_env(int *obj,int action,char **env)
{
    assert(*obj==42 && action==2 && !env[1] && !msg[0]);
    strcpy(msg,env[0]);
}
static int kstrtoint(const char *s,int base,int *v)
{
    assert(base==10);
    return sscanf(s,"%d",v)==1?0:-1;
}
C
sed -n '/^struct unfreeze_event {/,/^static DEVICE_ATTR/{ /^static DEVICE_ATTR/!p; }' "$header"
cat <<'C'
static void expect(const char *s)
{
    assert(!depth && n==(s!=NULL));
    if (n) {
        struct work_struct *w=jobs[--n];
        w->fn(w);
        assert(!strcmp(msg,s));
        msg[0]=0;
    }
}
int main(void)
{
    struct device d={42};
    dev=&d;
    unfreeze_eventqueue=(void *)&d;
    struct cgroup cg={0};
    struct task_struct t={.uid={10001},.pid=74};
    struct binder_proc p={.tsk=&t};
    struct binder_transaction_data tr;
    char buf[16];
    assert(unfreeze_show_state(dev,NULL,buf)==2 && !strcmp(buf,"1\n"));
    for (int i=0;i<48;i++) {
        t.f.state=i%16;
        t.cg=i<16?NULL:&cg;
        cg.freezer.freeze=i>=32;
        bool v1=i&14, frozen=v1||i>=32;
        t.uid.val=10001;
        for (int sig=0;sig<=64;sig++) {
            signal_catch_for_freeze(NULL,sig,NULL,&t);
            bool hit=sig==3||sig==6||sig==9||sig==11;
            expect(hit&&frozen?(v1?"KILLUID=10001:74":"KILLUID=10001"):NULL);
        }
        for (int j=0;j<24;j++) {
            t.uid.val=10000+(j&1);
            tr.flags=(j>>1)&3;
            p.alloc.free_async_space=51199+j/8;
            bool app=frozen&&(j&1);
            binder_catch_for_freeze_notify(NULL,&p,NULL,NULL,j&4,j&2);
            expect(app&&(j&2)?"BINDERUID=10001":NULL);
            binder_trans_for_freeze_notify(NULL,&p,NULL,NULL,&tr);
            expect(app&&(j&2)&&j<16?"BINDERUID=10001":NULL);
        }
    }
    /* Null and partially constructed Binder targets must be ignored. */
    struct binder_proc empty={0};
    binder_catch_for_freeze_notify(NULL,NULL,NULL,NULL,false,true);
    binder_catch_for_freeze_notify(NULL,&empty,NULL,NULL,false,true);
    binder_trans_for_freeze_notify(NULL,&empty,NULL,NULL,&tr);
    binder_trans_for_freeze_notify(NULL,&p,NULL,NULL,NULL);
    signal_catch_for_freeze(NULL,9,NULL,NULL);
    expect(NULL);
    /* Legacy UID-only fallback when PID is zero. */
    t.pid=0;
    signal_catch_for_freeze(NULL,9,NULL,&t);
    expect("KILLUID=10001");
    t.pid=74;
    /* Keep both payloads alive across a state change, then drain in reverse. */
    signal_catch_for_freeze(NULL,6,NULL,&t);
    t.uid.val=10002;
    binder_catch_for_freeze_notify(NULL,&p,NULL,NULL,false,true);
    assert(n==2 && jobs[0]!=jobs[1]);
    assert(unfreeze_set_state(dev,NULL,"0",1)==1);
    struct work_struct *last=jobs[--n];
    last->fn(last);
    assert(!strcmp(msg,"BINDERUID=10002"));
    msg[0]=0;
    expect("KILLUID=10001:74");
    assert(unfreeze_set_state(dev,NULL,"-1",2)==2);
    assert(unfreeze_show_state(dev,NULL,buf)==3 && !strcmp(buf,"-1\n"));
    binder_catch_for_freeze_notify(NULL,&p,NULL,NULL,false,true);
    expect("BINDERUID=10002");
    assert(unfreeze_set_state(dev,NULL,"2147483647",10)==10);
    memset(buf,0,sizeof(buf));
    assert(unfreeze_show_state(dev,NULL,buf)==11 && !memcmp(buf,"214748364\0\0",11));
    oom=1;
    binder_catch_for_freeze_notify(NULL,&p,NULL,NULL,false,true);
    signal_catch_for_freeze(NULL,9,NULL,&t);
    expect(NULL);
    oom=0;
    assert(unfreeze_set_state(dev,NULL,"0",1)==1);
    assert(unfreeze_set_state(dev,NULL,"bad",3)==3 && !state);
    assert(send(dev,NULL,"13",2)==2 && !msg[0]);
    signal_catch_for_freeze(NULL,9,NULL,&t);
    expect(NULL);
    assert(unfreeze_set_state(dev,NULL,"1",1)==1);
    assert(send(dev,NULL,"13\n",3)==3 && !strcmp(msg,"UID=13\n"));
    msg[0]=0;
    expect("KILLUID=1000");
    char long_input[130];
    memset(long_input,'7',129);
    long_input[129]=0;
    assert(send(dev,NULL,long_input,129)==129);
    assert(strlen(msg)==99 && !strncmp(msg,"UID=",4));
    msg[0]=0;
    expect("KILLUID=1000");
    puts("Freezer signal, Binder, state, allocation and event checks passed");
}
C
} >"$tmp/test.c"
gcc -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all "$tmp/test.c" -o "$tmp/test"
"$tmp/test"
