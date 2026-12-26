// SPDX-License-Identifier: GPL-2.0-only
#include "selected.h"
/* Pure NX809J fan decisions. No GPIO or regulator operations in this file. */
#define FAN_PERIOD_NS 40000U
#define FAN_LEVEL_MAX 5U
#define FAN_SETTLE_MS 10U
#define FAN_RESET_MS 50U
#define FAN_WINDOW_MS 500U

struct fan_output {
	unsigned int period_ns, duty_ns;
	bool pwm_on, gpio_high;
};

static inline int fan_profile(unsigned int value, bool raw, unsigned int dt_period,
			      struct fan_output *out)
{
	if (value > (raw ? 100U : FAN_LEVEL_MAX))
		return -EINVAL;
	if (!raw && value == FAN_LEVEL_MAX) {
		if (!dt_period)
			return -EINVAL;
		*out = (struct fan_output){ .period_ns = dt_period };
	} else {
		*out = (struct fan_output){
			.period_ns = FAN_PERIOD_NS,
			.duty_ns = value * (raw ? 400U : FAN_STEP_NS),
			.pwm_on = raw || value != 0,
			.gpio_high = true,
		};
	}
	return 0;
}

static inline unsigned int fan_reported_rpm(unsigned int level, unsigned int count)
{
	unsigned int rpm = count * 40U;

	if (rpm > 4000 && level >= 3 && level <= 5) {
		unsigned int adjusted = count + 13000U + (level - 3) * 3000U;

		if (adjusted > rpm)
			return adjusted;
	}
	return rpm;
}

static inline bool fan_needs_reset(unsigned int level, unsigned int rpm, unsigned int *tries)
{
	if (!level || rpm > level * 1000U) {
		*tries = 0;
		return false;
	}
	/* The reference tests > 10 before incrementing, starting at zero. */
	if (*tries > 10)
		return false;
	(*tries)++;
	return true;
}
