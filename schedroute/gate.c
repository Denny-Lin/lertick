// SPDX-License-Identifier: GPL-2.0-only
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

typedef uint32_t u32;
typedef uint64_t u64;

#define READ_ONCE(value) (value)
#include "gate-header.h"

u32 schedorigin_period;
u32 schedorigin_wake_period;

struct origin_stamp origin_begin_sample(enum origin_path path, u32 period)
{
	return (struct origin_stamp){ .cpu = path, .emitter = 0, .period = period };
}

static u32 nested(u32 period)
{
	struct origin_stamp stamp =
#include "gate-expression.h"
	;

	return stamp.period;
}

int main(void)
{
	struct origin_stamp call;
	int error = 0;

	schedorigin_period = 127;
	call = origin_begin(ORIGIN_KFUNC);
	schedorigin_period = 0;
	if (nested(call.period) != 127) {
		puts("lost nested move after disabling observer");
		error = 51;
	}

	call = origin_begin(ORIGIN_KFUNC);
	schedorigin_period = 131;
	if (nested(call.period)) {
		puts("counted a nested move from before observer start");
		return error ? error : 52;
	}
	if (error)
		return error;
	puts("nested move follows both window edges");
	return 0;
}
