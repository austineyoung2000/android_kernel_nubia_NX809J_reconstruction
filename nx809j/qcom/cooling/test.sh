#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -eu
src=${1:?Pass the cooling stage}/drivers/thermal/qcom
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
{
cat <<'C'
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <limits.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#define pr_debug(...)
#define pr_err(...)
#define dev_dbg(...)
#define dev_err(...)
#define THERMAL_NAME_LENGTH 32
#define EPROBE_DEFER 517
struct thermal_cooling_device { void *devdata; };
struct freq_qos_request { bool active; };
struct dev_pm_qos_request { int dummy; };
struct list_head { void *node; };
struct work_struct { int dummy; };
struct device_node { int count, width; };
struct device { struct device_node *of_node; void *data; };
struct platform_device { struct device dev; };
static unsigned long last;
static int calls, error;
static int vote(unsigned long freq)
{
	last = freq;
	calls++;
	return error;
}
#define freq_qos_request_active(req) ((req)->active)
#define freq_qos_update_request(req,freq) vote(freq)
#define dev_pm_qos_update_request(req,freq) vote(freq)
#define icc_set_bw(path,avg,peak) vote(peak)
C
sed -n '/^struct cpufreq_cdev_device {/,/^};/p; /^static unsigned int state_to_cpufreq(/,/^}/p; /^static int cpufreq_cdev_.*state(/,/^}/p' "$src/qti_cpufreq_cdev.c"
sed -n '/^struct devfreq_cdev_device {/,/^};/p; /^static int devfreq_cdev_.*state(/,/^}/p' "$src/qti_devfreq_cdev.c"
sed -n '/^#define DDR_CDEV_NAME/p; /^struct ddr_cdev {/,/^};/p; /^static int ddr_.*state(/,/^}/p' "$src/ddr_cdev.c"
cat <<'C'
static struct ddr_cdev ddr;
static uint32_t table[258];
static int released;
#define devm_kzalloc(...) (&ddr)
#define devm_kcalloc(dev,n,sz,gfp) (assert((n)<=258),table)
#define of_icc_get(...) ((struct icc_path *)1)
#define IS_ERR(p) false
#define PTR_ERR(p) (-EIO)
#define of_find_property(np,k,p) (*(p)=(np)->count*4,true)
#define of_property_read_u32(np,k,p) (*(p)=(np)->width,0)
static int fill(struct device_node *np,const char *name,uint32_t *out,int count)
{
	assert(count==np->count);
	for (int i=0;i<count;i++)
		out[i]=1000-i;
	return 0;
}
#define of_property_read_u32_array fill
#define devm_thermal_of_cooling_device_register(dev,np,name,data,ops) ((void)(name),(struct thermal_cooling_device *)1)
#define dev_set_drvdata(d,p) ((d)->data=(p))
#define dev_get_drvdata(d) ((d)->data)
#define icc_put(p) (++released)
C
sed -n '/^static int ddr_cdev_probe(/,/^}/p; /^static void ddr_cdev_remove(/,/^}/p' "$src/ddr_cdev.c"
cat <<'C'
typedef int (*callback)(struct thermal_cooling_device *, unsigned long);
typedef int (*getter)(struct thermal_cooling_device *, unsigned long *);
static void check(void *data, callback set, getter get, getter max,
		  unsigned long n, const unsigned long *expected)
{
	struct thermal_cooling_device c={data};
	unsigned long state;
	assert(!max(&c,&state) && state==n-1);
	for (unsigned long i=0;i<n;i++) {
		assert(!set(&c,i));
		assert(!get(&c,&state) && state==i);
		calls=0;
		assert(!set(&c,i) && !calls);
		assert(set(&c,n)==-EINVAL && set(&c,ULONG_MAX)==-EINVAL && !calls);
		unsigned long next=(i+1)%n;
		error=-EIO;
		assert(set(&c,next)==-EIO && calls==1 && last==expected[next]);
		assert(!get(&c,&state) && state==i);
		error=0;
		assert(!set(&c,next) && calls==2 && last==expected[next]);
		assert(!get(&c,&state) && state==next);
	}
}
int main(void)
{
	unsigned int cpu_freq[] = {2400000,1800000,1100000,500000};
	unsigned long cpu_expected[] = {2400000,1800000,1100000,500000};
	unsigned long gpu_freq[] = {980000,750000,480000,210000};
	struct cpufreq_cdev_device cpu={.freq_table=cpu_freq,.max_state=3};
	struct devfreq_cdev_device gpu={.freq_table=gpu_freq,.max_state=3};
	cpu.qos_max_freq_req.active=true;
	check(&cpu,cpufreq_cdev_set_state,cpufreq_cdev_get_state,
	      cpufreq_cdev_get_max_state,4,cpu_expected);
	cpu.qos_max_freq_req.active=false;
	calls=0;
	struct thermal_cooling_device c={&cpu};
	assert(!cpufreq_cdev_set_state(&c,1) && !calls && cpu.cur_state==1);
	check(&gpu,devfreq_cdev_set_state,devfreq_cdev_get_state,
	      devfreq_cdev_get_max_state,4,gpu_freq);
	struct device_node np={0};
	struct platform_device p={.dev.of_node=&np};
	assert(ddr_cdev_probe(&p)==-ENODEV && released==1);
	np.count=1;
	error=-EIO;
	assert(ddr_cdev_probe(&p)==-EIO && released==2);
	error=0;
	for (int size=1;size<=256;size++) {
		np.count=size;
		np.width=1<<(size%6);
		unsigned long expected[257]={0};
		assert(!ddr_cdev_probe(&p) && !last && !table[0]);
		for (int i=1;i<=size;i++) {
			expected[i]=(1001-i)*np.width;
			assert(table[i]==expected[i]);
		}
		check(&ddr,ddr_set_cur_state,ddr_get_cur_state,ddr_get_max_state,size+1,expected);
		ddr_cdev_remove(&p);
		assert(!last && !ddr.icc_path && released==size+2);
	}
	puts("PASS CPU, GPU and DDR state transitions, failed votes, 256 DDR tables and teardown");
}
C
} >"$tmp/test.c"
gcc -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all "$tmp/test.c" -o "$tmp/test"
"$tmp/test"

# Model the two pairs of ARM64 probe sequences checked in check-cooling.py.
python3 - <<'PY'
for bit in range(33):
    for upper in (0, 0xffffffff, 0xaaaaaaaa, 0x55555555):
        mask = ((upper << (bit+1)) | (1 << bit)) & 0xffffffff
        reverse = int(f"{mask:064b}"[::-1], 2)
        index = 64 - reverse.bit_length() if mask else 32
        stock = None if index > 31 else index
        trial = None if not mask else (mask & -mask).bit_length() - 1
        if stock != trial:
            raise ValueError("CPU enumeration differs")
for n in [*range(2, 65537), 0x1ffffffe, 0x1fffffff]:
    step = ((n+1) & 1) or 2
    stock = n+1-step
    trial = n & 0x3ffffffe
    if stock != trial or (~n + step) != -trial or trial % 2:
        raise ValueError("DDR loop differs")
print("PASS CPU mask positions and empty mask, DDR paired iteration counts")
PY
