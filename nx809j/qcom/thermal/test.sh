#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Exercise staged source with mocked services, without loading modules.
set -eu
src=${1:?Pass the thermal build directory}/drivers/thermal/qcom
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
{
cat <<'C'
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define READ_ONCE(x) (x)
#define pr_err(...)
#define pr_debug(...)
#define dev_dbg(...)
enum thermal_trend { THERMAL_TREND_STABLE, THERMAL_TREND_RAISING, THERMAL_TREND_DROPPING };
struct thermal_zone_device { int temperature; };
struct thermal_trip { int temperature, hysteresis; };
struct power_supply { int capacity; };
union power_supply_propval { int intval; };
static struct power_supply battery, *available;
static int error;
#define power_supply_get_by_name(name) available
#define power_supply_get_property(p,k,v) ((v)->intval=(p)->capacity,error)
C
sed -n '/^static int bcl_soc_get_trend(/,/^}/p; /^static int bcl_read_soc(/,/^}/p' "$src/bcl_soc.c"
grep -E '^#define BCL_IBAT_CCM_(LANDO_)?(OFFSET|LSB|MAX_VAL)[[:space:]]' "$src/bcl_pmic5.c"
sed -n '/^static int8_t convert_ibat_to_ccm_val(/,/^}/p' "$src/bcl_pmic5.c"
cat <<'C'
static void test_bcl(void)
{
	int val;
	assert(!bcl_read_soc(NULL,&val) && !val);
	available = &battery;
	for (int i=0; i<=100; ++i) {
		battery.capacity = i;
		assert(!bcl_read_soc(NULL,&val) && val == 100-i);
		struct thermal_zone_device tz = {val};
		for (int threshold=0; threshold<=100; threshold++)
			for (int h=0; h<=threshold; h++) {
				struct thermal_trip trip = {threshold,h};
				enum thermal_trend result;
				assert(!bcl_soc_get_trend(&tz,&trip,&result));
				assert(result == (val >= threshold ? THERMAL_TREND_RAISING :
					val <= threshold-h ? THERMAL_TREND_DROPPING : THERMAL_TREND_STABLE));
			}
	}
	error = -EIO;
	assert(bcl_read_soc(NULL,&val) == -EIO && !val);
	for (int i=-128; i<128; ++i) {
		int a = BCL_IBAT_CCM_OFFSET + i * BCL_IBAT_CCM_LSB;
		int b = BCL_IBAT_CCM_LANDO_OFFSET + i * BCL_IBAT_CCM_LANDO_LSB;
		assert(convert_ibat_to_ccm_val(a, BCL_IBAT_CCM_MAX_VAL,
			BCL_IBAT_CCM_OFFSET, BCL_IBAT_CCM_LSB) == (i>14 ? 14 : i));
		assert(convert_ibat_to_ccm_val(b, BCL_IBAT_CCM_LANDO_MAX_VAL,
			BCL_IBAT_CCM_LANDO_OFFSET, BCL_IBAT_CCM_LANDO_LSB) == (i>16 ? 16 : i));
	}
	puts("PASS 101 capacities, 520251 trip combinations, missing battery, read failure and 512 CCM codes");
}
typedef uint32_t u32;
typedef uint64_t u64;
#define BIT(n) (1U << (n))
#define div_u64(n,d) ((n)/(d))
#define clamp_val(x,l,h) ((x)>(h)?(h):(x))
enum tsens_ver { VER_0, VER_2_X };
struct tsens_features {
	enum tsens_ver ver_major;
	int crit_int, combo_int, adc, srot_split, max_sensors;
	int trip_min_temp, trip_max_temp, valid_bit;
	u32 last_temp_mask, last_temp_resolution;
};
struct tsens_sensor { struct tsens_priv *priv; int offset, slope; };
struct tsens_priv { struct tsens_features *feat; int num_sensors; struct tsens_sensor sensor[16]; };
static u32 reads[3];
static int next, fail;
static int sample(u32 *status)
{
	assert(next < 3);
	*status = reads[next++];
	return next == fail ? -EIO : 0;
}
#define regmap_field_read(field,status) sample(status)
static int sign_extend32(u32 val, unsigned bit)
{
	return (int)(val ^ BIT(bit)) - (int)BIT(bit);
}
C
grep -E '^#define (SLOPE_|THRESHOLD_.*_ADC_CODE|CAL_DEGC_|TWO_PT_CALIB)' "$src/tsens.h"
sed -n '/^static struct tsens_features tsens_v2_feat = {/,/^};/p' "$src/tsens-v2.c"
sed -n '/^void compute_intercept_slope(/,/^}/p; /^static inline u32 degc_to_code(/,/^}/p; /^static inline int code_to_degc(/,/^}/p; /^static inline enum tsens_ver tsens_version(/,/^}/p; /^static int tsens_hw_to_mC(/,/^}/p; /^static int tsens_mC_to_hw(/,/^}/p' "$src/tsens.c"
cat <<'C'
int main(void)
{
	test_bcl();
	struct tsens_priv priv = {.feat=&tsens_v2_feat,.num_sensors=16};
	struct tsens_sensor *s=priv.sensor;
	u32 p1[16],p2[16];
	for (int i=0;i<16;i++) {
		s[i].priv=&priv;
		p1[i]=300+i;
		p2[i]=570+i;
	}
	compute_intercept_slope(&priv,p1,p2,TWO_PT_CALIB);
	for (int i=0;i<16;i++) {
		assert(s[i].slope==3000);
		assert(code_to_degc(p1[i],&s[i])==30 && code_to_degc(p2[i],&s[i])==120);
	}
	for (int raw=0;raw<4096;raw++) {
		int expected=(raw>=2048 ? raw-4096 : raw)*100;
		for (int pos=0;pos<3;pos++) {
			next=0;
			memset(reads,0,sizeof(reads));
			reads[pos]=BIT(21)|raw;
			assert(tsens_hw_to_mC(s,0)==expected && next==pos+1);
			assert(tsens_mC_to_hw(s,expected)==expected/100);
		}
	}
	reads[0]=12; reads[1]=12; reads[2]=24;
	next=0; assert(tsens_hw_to_mC(s,0)==1200 && next==3);
	next=0; reads[1]=24; assert(tsens_hw_to_mC(s,0)==2400);
	next=0; reads[1]=36; assert(tsens_hw_to_mC(s,0)==0);
	for (fail=1;fail<=3;fail++) {
		next=0;
		assert(tsens_hw_to_mC(s,0)==-EIO && next==fail);
	}
	puts("PASS 16 calibration pairs, 12288 valid reads, fallback samples and three read failures");
}
C
} >"$tmp/test.c"
gcc -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all "$tmp/test.c" -o "$tmp/test"
"$tmp/test"
