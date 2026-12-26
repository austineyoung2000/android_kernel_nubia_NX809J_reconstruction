/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef NX809J_SAFG_H
#define NX809J_SAFG_H
#include <asm/sysreg.h>
#include "safg_math.h"

static int safg_enable;
static int safg_policy = 4;
static int safg_reduce_pct = 90;
static int safg_reduce_maxutil_pct = 100;
module_param(safg_enable, int, 0644);
module_param(safg_policy, int, 0644);
module_param(safg_reduce_pct, int, 0644);
module_param(safg_reduce_maxutil_pct, int, 0644);
MODULE_PARM_DESC(safg_enable, "safg_enable");
MODULE_PARM_DESC(safg_policy, "safg_policy");
MODULE_PARM_DESC(safg_reduce_pct, "safg_reduce_pct");
MODULE_PARM_DESC(safg_reduce_maxutil_pct, "safg_reduce_maxutil_pct");

struct safg_sample {
	unsigned long stamp, cycles, stalls, normal_util, stall_util;
};
static DEFINE_PER_CPU(struct safg_sample, safg_samples);

static void safg_tick(void *unused, struct rq *rq)
{
	struct safg_sample *s;
	struct walt_rq *wrq;
	struct walt_sched_cluster *cluster;
	unsigned long now, elapsed, cycles, stalls, capacity, scale, limit;
	int cpu;

	if (!READ_ONCE(safg_enable) || READ_ONCE(walt_disabled))
		return;
	cpu = raw_smp_processor_id();
	s = &per_cpu(safg_samples, cpu);
	now = ktime_get_ns();
	elapsed = now - READ_ONCE(s->stamp);
	if (elapsed <= 8000000UL)
		return;
	wrq = &per_cpu(walt_rq, cpu);
	cluster = READ_ONCE(wrq->cluster);
	capacity = READ_ONCE(wrq->cpu_capacity_orig);
	scale = arch_scale_cpu_capacity(cpu);
	if (!cluster || !scale || !capacity)
		return;
	limit = (unsigned long)READ_ONCE(cluster->max_possible_freq) * capacity / scale;
	if (!limit || !IS_ENABLED(CONFIG_ARM64_AMU_EXTN) ||
	    !(read_sysreg(id_aa64pfr0_el1) & ID_AA64PFR0_EL1_AMU_MASK))
		return;
	/* Only core cycles and memory stalls feed the vendor calculation. */
	cycles = read_sysreg_s(SYS_AMEVCNTR0_CORE_EL0);
	stalls = read_sysreg_s(SYS_AMEVCNTR0_MEM_STALL);
	WRITE_ONCE(s->normal_util, safg_util(cycles - s->cycles, elapsed, capacity, limit, true));
	WRITE_ONCE(s->stall_util, safg_util(stalls - s->stalls, elapsed, capacity, limit, false));
	s->cycles = cycles;
	s->stalls = stalls;
	WRITE_ONCE(s->stamp, now);
}

unsigned long safg_adjust_util(int cpu, unsigned long util)
{
	struct safg_sample *s;

	if (!READ_ONCE(safg_enable) || (unsigned int)cpu >= nr_cpu_ids)
		return util;
	s = &per_cpu(safg_samples, cpu);
	if (!READ_ONCE(s->stamp))
		return util;
	return safg_policy_util(util, READ_ONCE(s->normal_util), READ_ONCE(s->stall_util),
				READ_ONCE(safg_policy), READ_ONCE(safg_reduce_pct),
				READ_ONCE(safg_reduce_maxutil_pct));
}
#endif
