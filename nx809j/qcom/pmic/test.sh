#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
src=${1:?Pass the PMIC stage}/drivers
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
{
cat <<'C'
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdint.h>
#include <errno.h>
#include <string.h>
#include <endian.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef unsigned long long u64;
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define pr_err(...) ((void)0)
#define dev_err(d,...) ((void)(d))
#define dev_dbg(...) ((void)0)
struct device { const char *compatible; };
struct regmap { unsigned regs[512], fail, reads; };
static int regmap_read(struct regmap *m, unsigned addr, unsigned *out)
{
    m->reads++;
    if (m->fail==addr) return -EIO;
    *out=m->regs[addr];
    return 0;
}
struct qcom_spmi_pmic { unsigned type, subtype, rev2, minor, major, fab_id; const char *name; };
#define of_match_device(table,dev) (dev)
enum { PM8941_SUBTYPE=1, PM8226_SUBTYPE=4, PM8110_SUBTYPE=5,
       PMI8998_SUBTYPE=0x15, PM660_SUBTYPE=0x1b };
enum { IRQ_SET_TYPE, IRQ_POL_HIGH, IRQ_POL_LOW };
enum { IRQ_TYPE_EDGE_RISING=1, IRQ_TYPE_EDGE_FALLING=2, IRQ_TYPE_EDGE_BOTH=3,
       IRQ_TYPE_LEVEL_HIGH=4, IRQ_TYPE_LEVEL_LOW=8 };
struct i2c_pmic_periph { u8 cached[3]; };
struct irq_data { unsigned hwirq; struct i2c_pmic_periph *chip; };
#define irq_data_get_irq_chip_data(d) ((d)->chip)
struct sdam_chip { struct {struct device *dev;} sdam_config; unsigned base,size; };
static int calls;
#define regmap_bulk_write(m,a,v,n) (calls++,0)
#define regmap_bulk_read(m,a,v,n) (calls++,0)
#define scnprintf snprintf
#define cpu_to_be64(v) ((u64)htobe64(v))
#define cpu_to_be32(v) htobe32(v)
struct notifier_block { int dummy; };
struct mode_info { const char *mode; unsigned magic; struct mode_info *next; };
struct reboot_mode_driver {
    struct notifier_block reboot_notifier;
    struct mode_info *head;
    int (*write)(struct reboot_mode_driver *,unsigned);
};
#define list_for_each_entry(p,h,m) for (p=*(h); p; p=p->next)
#define NOTIFY_DONE 0
#define NOTIFY_OK 1
#define GENMASK(h,l) ((0xffU<<(l)) & 255U)
static unsigned bits, address;
static int regmap_update_bits(struct regmap *m,unsigned addr,unsigned mask,unsigned val)
{
    if (m->fail) return -EIO;
    address=addr;
    bits=(bits & ~mask)|(val & mask);
    calls++;
    return 0;
}
static u8 reason;
static void nvmem_cell_write(void *cell, u8 *p, size_t n)
{
    assert(n==1);
    calls++;
    reason=*p;
}
C
sed -n '/^static int i2c_pmic_irq_set_type/,/^}/p' "$src/mfd/qcom-i2c-pmic.c"
sed -n '/^#define PMIC_/p; /^static int pmic_spmi_load_revid/,/^}/p' "$src/mfd/qcom-spmi-pmic.c"
sed -n '/^#define /p; /^static const u8 sdam_ro_map/,/^};/p; /^static bool sdam_/,/^}/p; /^static int sdam_read/,/^}/p; /^static int sdam_write/,/^}/p' "$src/nvmem/qcom-spmi-sdam.c"
sed -n '/^#define MAX_CHAR_SIZE/p; /^struct pmic_ecid {/,/^};/p; /^static int store_ecid_info/,/^}/p' "$src/soc/qcom/qcom-pmic-ecid.c"
sed -n '/^static unsigned int get_reboot_mode_magic/,/^}/p; /^static int reboot_mode_notify/,/^}/p' "$src/power/reset/reboot-mode.c"
sed -n '/^#define PON_SOFT_RB_SPARE/,/^};/p; /^static int pm8916_reboot_mode_write/,/^}/p' "$src/power/reset/qcom-pon.c"
sed -n '/^struct qcom_reboot_reason {/,/^static int qcom_reboot_reason_probe/{ /^static int qcom_reboot_reason_probe/!p; }' "$src/power/reset/qcom-reboot-reason.c"
cat <<'C'
int main(void)
{
    unsigned modes[]={1,2,3,4,8}, masks[]={6,5,7,2,1};
    for (int i=0;i<5;i++) for (int bit=1;bit<=128;bit*=2)
    for (int old=0;old<256;old++) {
        struct i2c_pmic_periph p={{old,old,old}};
        struct irq_data irq={0x1200|bit,&p};
        assert(!i2c_pmic_irq_set_type(&irq,modes[i]));
        for (int j=0;j<3;j++)
            assert(p.cached[j]==((old&~bit)|((masks[i]&(4>>j))?bit:0)));
        assert(i2c_pmic_irq_set_type(&irq,0)==-EINVAL);
    }
    struct regmap map={0};
    struct device dev={"synthetic"};
    struct qcom_spmi_pmic pm={0};
    assert(!pmic_spmi_load_revid(&map,&dev,&pm) && map.reads==1);
    map.regs[0x104]=0x51;
    map.regs[0x101]=7;
    map.regs[0x102]=9;
    map.regs[0x1f2]=3;
    for (unsigned sub=0;sub<32;sub++) for (unsigned rev=0;rev<4;rev++) {
        map.regs[0x105]=sub;
        map.regs[0x103]=rev;
        pm=(struct qcom_spmi_pmic){0};
        assert(!pmic_spmi_load_revid(&map,&dev,&pm));
        assert(pm.major==rev+((sub==1||sub==4)&&rev<2));
        assert(pm.minor==(sub==5?7:9));
        assert(pm.fab_id==((sub==21||sub==27)?3:0));
    }
    map.fail=0x103;
    assert(pmic_spmi_load_revid(&map,&dev,&pm)==-EIO);
    map.fail=0;
    struct sdam_chip ram={.size=64};
    for (unsigned i=0;i<256;i++) for (unsigned n=0;n<=65;n++) {
        bool valid=(n && i>=64 && i+n<=128) || (n==1 && (i==229||i==230));
        bool ro=(i<66 && i+n>64)||(i<=68 && i+n>68);
        calls=0;
        assert(sdam_read(&ram,i,NULL,n)==(valid?0:-EINVAL));
        assert(sdam_write(&ram,i,NULL,n)==(valid&&!ro?0:-EINVAL));
        assert(calls==valid+(valid&&!ro));
    }
    struct pmic_ecid ec={0};
    _Alignas(8) u8 id[12]={0,1,2,3,4,5,6,7,8,9,10,11};
    assert(store_ecid_info(NULL,id)==-EINVAL);
    assert(store_ecid_info(&ec,id)==26 && !strcmp(ec.ecid_str,"0x000102030405060708090a0b"));
    struct mode_info alt={"test",13,NULL}, normal={"normal",1,&alt};
    struct pm8916_pon pon={.baseaddr=0x100,.regmap=&map,
        .reboot_mode={.head=&normal,.write=pm8916_reboot_mode_write}};
    for (int shift=0;shift<=2;shift++) {
        pon.reason_shift=shift;
        bits=255;
        calls=0;
        reboot_mode_notify(&pon.reboot_mode.reboot_notifier,0,"unknown");
        assert(!calls);
        reboot_mode_notify(&pon.reboot_mode.reboot_notifier,0,NULL);
        assert(calls==1 && address==0x18f && bits==((2U<<shift)-1));
        reboot_mode_notify(&pon.reboot_mode.reboot_notifier,0,"test");
        assert(calls==2 && bits==((14U<<shift)-1));
    }
    map.fail=1;
    assert(pm8916_reboot_mode_write(&pon.reboot_mode,1)==-EIO);
    struct qcom_reboot_reason r={0};
    char *cmd[]={"recovery","bootloader","rtc","dm-verity device corrupted",
        "dm-verity enforcing","keys clear","ftmmode","LONGPRESS",NULL,"longpress","unknown"};
    for (int i=0;i<11;i++) {
        calls=0;
        assert(qcom_reboot_reason_reboot(&r.reboot_nb,0,cmd[i])==NOTIFY_OK);
        assert(calls==(i<8));
        if (calls) assert(reason==(i<6?i+1:i+27));
    }
    puts("Seven PMIC and reboot callback checks passed");
}
C
} >"$tmp/test.c"
gcc -Wall -Werror -fno-strict-aliasing -fsanitize=undefined -fno-sanitize-recover=all "$tmp/test.c" -o "$tmp/test"
"$tmp/test"
