// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include "profile.h"

struct pwm_state { uint64_t period, duty_cycle; bool enabled; };
struct nx_fan { int gate, pwm, rail; unsigned int level; bool raw, powered; };
static int gate = 1, rail, fail_supply, fail_pwm;
static struct pwm_state last;
#define U32_MAX UINT32_MAX
#define gpio_to_desc(x) (x)
#define gpiod_get_raw_value_cansleep(desc) gate
static int gpio_direction_output(int pin, int value) { gate = value; return 0; }
#define regulator_enable(r) (fail_supply ? -EIO : (++rail, 0))
#define regulator_disable(r) (--rail, 0)
#define msleep(ms) assert((ms) == 10)
#define pwm_init_state(p,s) ((s)->period = 45000)
#define pwm_apply_might_sleep(p,s) (fail_pwm ? -EIO : (last = *(s), 0))
#include "handlers.h"

int main(void)
{
	struct nx_fan f = {0};
	struct fan_output out;
	unsigned int tries = 0;

	for (unsigned int i = 0; i <= 100; i++) {
		assert(!fan_profile(i, true, 45000, &out));
		assert(out.period_ns == 40000 && out.duty_ns == 400 * i && out.pwm_on);
	}
	assert(fan_profile(101, true, 45000, &out) == -EINVAL);
	assert(fan_profile(6, false, 45000, &out) == -EINVAL);
	assert(fan_profile(5, false, 0, &out) == -EINVAL);
	fail_supply = 1;
	assert(fan_level_set(&f, 1) == -EIO && !f.level && !rail);
	fail_supply = 0;
	fail_pwm = 1;
	assert(fan_level_set(&f, 5) == -EIO && gate == 1 && !rail && !f.powered);
	fail_pwm = 0;
	for (unsigned int i = 1; i <= 4; i++) {
		assert(!fan_level_set(&f, i) && f.level == i && rail == 1 && gate == 1);
		assert(last.period == 40000 && last.duty_cycle == i * FAN_STEP_NS && last.enabled);
	}
	assert(!fan_level_set(&f, 5) && gate == 0 && !last.enabled && last.period == 45000);
	fail_pwm = 1;
	assert(fan_level_set(&f, 3) == -EIO && !gate && rail == 1 && f.level == 5);
	fail_pwm = 0;
	assert(!fan_level_set(&f, 0) && gate && !last.enabled && !rail);
	for (unsigned int i = 1; i <= 5; i++) {
		assert(fan_reported_rpm(i, 100) == 4000);
		assert(fan_reported_rpm(i, 101) == (i < 3 ? 4040 : 13101 + (i - 3) * 3000));
		assert(fan_reported_rpm(i, 600) == 24000);
		for (int j = 0; j < 11; j++)
			assert(fan_needs_reset(i, i * 1000, &tries));
		assert(!fan_needs_reset(i, 0, &tries));
		assert(!fan_needs_reset(i, i * 1000 + 1, &tries) && !tries);
	}
	puts("Fan levels, 101 PWM inputs, RPM thresholds, recovery cap and rollback passed");
}
