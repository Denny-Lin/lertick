/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _SCHED_ORIGIN_H
#define _SCHED_ORIGIN_H

#include <linux/compiler.h>
#include <linux/types.h>

enum origin_path {
	ORIGIN_SELECT,
	ORIGIN_WAKE_MOVE,
	ORIGIN_KFUNC,
	ORIGIN_DSQ,
	ORIGIN_CONSUME,
	ORIGIN_LOCAL,
	ORIGIN_ENQUEUE_WAKE,
	ORIGIN_ENQUEUE_OTHER,
	ORIGIN_DISPATCH,
	ORIGIN_RUNNING,
	ORIGIN_STOPPING,
	ORIGIN_KICK_WORK,
	ORIGIN_PEEK_CPU,
	ORIGIN_PEEK_PREFERRED,
	ORIGIN_PEEK_LIST,
	ORIGIN_PEEK_OTHER,
	ORIGIN_COUNT_CPU,
	ORIGIN_COUNT_PREFERRED,
	ORIGIN_COUNT_LIST,
	ORIGIN_COUNT_OTHER,
	ORIGIN_ITER_OPEN,
	ORIGIN_ITER_NEXT,
	ORIGIN_ITER_CLOSE,
	ORIGIN_PATHS,
};

struct origin_edge {
	u64 ns;
	u64 steal;
};

struct origin_stamp {
	struct origin_edge start;
	int cpu;
	int emitter;
};

extern u32 schedorigin_period;
extern u32 schedorigin_wake_period;
struct origin_stamp origin_begin_sample(enum origin_path path, u32 period);
void origin_finish_sample(enum origin_path path, struct origin_stamp stamp);
void origin_finish_queue(enum origin_path path, struct origin_stamp stamp, int result);

static inline struct origin_stamp origin_begin(enum origin_path path)
{
	u32 period = READ_ONCE(schedorigin_period);

	if (!period)
		return (struct origin_stamp){ .cpu = -1 };
	if (path == ORIGIN_WAKE_MOVE) {
		u32 wake_period = READ_ONCE(schedorigin_wake_period);

		if (wake_period)
			period = wake_period;
	}
	return origin_begin_sample(path, period);
}

static inline void origin_end(enum origin_path path, struct origin_stamp stamp)
{
	if (stamp.cpu >= 0)
		origin_finish_sample(path, stamp);
}

#endif
