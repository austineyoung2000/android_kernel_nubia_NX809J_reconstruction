#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
src=${1:?Pass the PMIC I/O stage}/drivers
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
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
#define BIT(n) (1U<<(n))
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define dev_err(...) ((void)0)
#define pr_err(...) ((void)0)
#define pr_debug(...) ((void)0)
#define pr_err_ratelimited(...) ((void)0)
#define ipc_log_string(...) ((void)0)
struct gpio_chip { int of_gpio_n_cells; };
struct of_phandle_args { u32 args[2]; };
struct pmic_mpp_state { int regs[256]; };
struct pmic_mpp_pad;
#define pmic_mpp_read(s,p,r) ((s)->regs[r])
struct u32_fract { u32 numerator, denominator; };
typedef int irqreturn_t;
enum { IRQ_NONE, IRQ_HANDLED };
struct adc5_chip {
    int num_sdams, complete, tm_err_handler_work, tm_handler_work;
    struct { int irq; } base[2];
    u8 conv_err[2], regs[256];
};
#define adc5_read(a,i,r,d,n) (memcpy(d,(a)->regs+(r),n),0)
#define complete(p) (++*(p))
#define schedule_work(p) (++*(p))
#define spin_lock(...) ((void)0)
#define spin_unlock(...) ((void)0)
#define adc5_gen3_dump_regs_debug(...) ((void)0)
#define adc5_gen3_clear_conv_fault(...) 0
struct ocp_notifier_dev;
struct nvmem_log_info { unsigned entry_count; size_t length; u8 *nvmem_cell; };
struct ocp_log_entry { u16 ppid; u8 mode_at_ocp; };
#define nvmem_cell_read(c,n) (*(n)=log_info->length,(c))
#define IS_ERR(p) (!(p))
#define PTR_ERR(p) (-EIO)
static int releases;
#define kfree(p) (++releases)
struct spmi_pmic_arb_debug { unsigned status, polls; };
struct spmi_pmic_arb_debug_bus { struct spmi_pmic_arb_debug *pmic_arb; };
struct spmi_controller { struct spmi_pmic_arb_debug_bus bus; };
#define spmi_controller_get_drvdata(c) (&(c)->bus)
#define pmic_arb_debug_read(p,r) ((p)->polls++,(p)->status)
#define udelay(n) ((void)0)
struct qptm;
struct qops { u64 (*get_qptm_energy_uj)(struct qptm *); u64 (*get_qptm_power_uw)(struct qptm *); };
struct qptm { struct qops *ops; struct qptm *children,*next; u64 energy,power; };
#define list_for_each_entry(p,h,n) for (p=*(h); p; p=p->next)
static u64 energy(struct qptm *p) { return p->energy; }
static u64 power(struct qptm *p) { return p->power; }
C
sed -n '/^#define PMIC_GPIO_PHYSICAL_OFFSET/p; /^static int pmic_gpio_of_xlate/,/^}/p; /^static unsigned int pmic_gpio_child_offset_to_irq/,/^}/p' "$src/pinctrl/qcom/pinctrl-spmi-gpio.c"
sed -n '/^#define PMIC_MPP_/p; /^struct pmic_mpp_pad {/,/^};/p; /^static int pmic_mpp_populate(/,/^}/p' "$src/pinctrl/qcom/pinctrl-spmi-mpp.c"
sed -n '/^static const struct u32_fract adc5_prescale_ratios/,/^};/p; /^int qcom_adc5_prescaling_from_dt/,/^}/p' "$src/iio/adc/qcom-vadc-common.c"
sed -n -E '/^#define ADC5_GEN3_(EOC_|TM_HIGH_STS|STATUS1|CONV_ERROR_STS)/p; /^static int get_sdam_from_irq/,/^}/p; /^static irqreturn_t adc5_gen3_isr/,/^}/p' "$src/iio/adc/qcom-spmi-adc5-gen3.c"
sed -n '/^#define OCP_LOG_ENTRY_SIZE/p; /^static int ocp_notifier_read_entry/,/^}/p' "$src/regulator/qti-ocp-notifier.c"
sed -n '/^#define PMIC_ARB_TIMEOUT_US/p; /^enum pmic_arb_chnl_status/,/^};/p; /^static int pmic_arb_debug_wait_for_done/,/^}/p' "$src/spmi/spmi-pmic-arb-debug.c"
sed -n '/^static int __get_energy_uj/,/^}/p; /^static int __get_power_uw/,/^}/p' "$src/powercap/qcom/qptf.c"
cat <<'C'
int main(void)
{
    struct gpio_chip chip={2};
    struct of_phandle_args args={{1,42}};
    u32 flags=0;
    for (int pin=1;pin<=32;pin++) {
        args.args[0]=pin;
        int offset=pmic_gpio_of_xlate(&chip,&args,&flags);
        assert(offset==pin-1 && flags==42 && pmic_gpio_child_offset_to_irq(&chip,offset)==pin);
    }
    chip.of_gpio_n_cells=1;
    assert(pmic_gpio_of_xlate(&chip,&args,NULL)==-EINVAL);
    struct pmic_mpp_state m={.regs={[4]=0x11,[5]=15}};
    for (int i=0;i<256;i++) {
        m.regs[0x40]=i;
        struct pmic_mpp_pad pad={0};
        int dir=(i>>4)&7;
        int rc=pmic_mpp_populate(&m,&pad);
        if (dir==7) { assert(rc==-ENODEV); continue; }
        assert(!rc && pad.num_sources==8 && pad.function==dir/3);
        assert(pad.input_enabled==!!(0x1d & BIT(dir)));
        assert(pad.output_enabled==!!(0x6e & BIT(dir)));
        assert(pad.out_value==(i&1));
    }
    assert(ARRAY_SIZE(adc5_prescale_ratios)==19);
    for (int i=0;i<19;i++) {
        struct u32_fract r=adc5_prescale_ratios[i];
        assert(qcom_adc5_prescaling_from_dt(r.numerator,r.denominator)==i);
        assert(qcom_adc5_prescaling_from_dt(r.numerator,0)==-EINVAL);
    }
    struct adc5_chip adc={.num_sdams=2,.base={{13},{14}}};
    assert(adc5_gen3_isr(12,&adc)==IRQ_NONE);
    for (unsigned i=0;i<65536;i++) {
        adc.regs[0x48]=i>>8;
        adc.regs[0x49]=i;
        adc.tm_handler_work=0;
        assert(adc5_gen3_isr(13,&adc)==IRQ_HANDLED);
        assert(adc.tm_handler_work==(i!=0));
    }
    adc.regs[0x46]=1;
    adc.regs[0x4a]=1;
    assert(adc5_gen3_isr(13,&adc)==IRQ_HANDLED && adc.complete==1);
    adc.regs[0x46]=128;
    adc.regs[0x6e]=2;
    assert(adc5_gen3_isr(14,&adc)==IRQ_HANDLED && adc.conv_err[1]==2 && adc.tm_err_handler_work==1);
    u8 bytes[2];
    struct nvmem_log_info log={1,2,bytes};
    struct ocp_log_entry entry;
    for (unsigned i=0;i<65536;i++) {
        bytes[0]=i>>8;
        bytes[1]=i;
        assert(!ocp_notifier_read_entry(NULL,&log,0,&entry));
        assert(entry.ppid==((i>>12)*256+(i&255)) && entry.mode_at_ocp==((i>>8)&7));
    }
    assert(ocp_notifier_read_entry(NULL,&log,1,&entry)==-EINVAL);
    log.length=1;
    assert(ocp_notifier_read_entry(NULL,&log,0,&entry)==-EINVAL && releases==65537);
    log.nvmem_cell=NULL;
    assert(ocp_notifier_read_entry(NULL,&log,0,&entry)==-EIO);
    struct spmi_pmic_arb_debug arb;
    struct spmi_controller ctrl={{&arb}};
    for (int i=0;i<16;i++) {
        arb=(struct spmi_pmic_arb_debug){i,0};
        int result=!(i&1)?-ETIMEDOUT:(i&4)?-EPERM:(i&10)?-EIO:0;
        assert(pmic_arb_debug_wait_for_done(&ctrl)==result && arb.polls==((i&1)?1:100));
    }
    struct qops ops={energy,power};
    struct qptm a={.ops=&ops,.energy=1ULL<<34,.power=301};
    struct qptm b={.ops=&ops,.energy=42,.power=15};
    struct qptm group={.children=&a,.next=&b}, root={.children=&group};
    u64 out;
    assert(!__get_energy_uj(&root,&out) && out==(1ULL<<34)+42);
    assert(!__get_power_uw(&root,&out) && out==316);
    root.children=NULL;
    assert(!__get_power_uw(&root,&out) && !out);
    puts("Seven PMIC I/O and telemetry callback checks passed");
}
C
} >"$tmp/test.c"
gcc -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all "$tmp/test.c" -o "$tmp/test"
"$tmp/test"
