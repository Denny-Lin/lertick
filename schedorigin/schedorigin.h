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
	ORIGIN_PATHS,
};

/* The source lock route is recorded even if the task fails validation. */
enum origin_route {
	MOVE_REJECT_EARLY,
	MOVE_LOCAL_FAIL,
	MOVE_REMOTE_FAIL,
	MOVE_EXTERNAL_FAIL,
	MOVE_LOCAL_DONE,
	MOVE_REMOTE_TRANSFER,
	MOVE_REMOTE_SAME,
	MOVE_EXTERNAL_TRANSFER,
	MOVE_EXTERNAL_SAME,
	MOVE_ROUTES,
};

struct origin_edge {
	u64 ns;
	u64 steal;
};

struct origin_stamp {
	struct origin_edge start;
	int cpu;
	int emitter;
	u32 period;
	bool selected;
};

enum origin_lock {
	WAIT_SOURCE_RQ, WAIT_SOURCE_DSQ, WAIT_DEST_RQ, WAIT_DISPATCH_RQ, WAIT_LOCKS,
};

struct origin_lock_part {
	struct origin_edge start;
	u64 wall, steal;
	bool seen, opened, valid;
};

struct origin_lock_trace {
	struct origin_lock_part parts[WAIT_LOCKS];
	bool sample;
	int emitter;
};

extern u32 schedorigin_period;
extern u32 schedorigin_wake_period;
struct origin_stamp origin_begin_sample(enum origin_path path, u32 period);
void origin_finish_sample(enum origin_path path, struct origin_stamp stamp);
void origin_finish_move(enum origin_route route, struct origin_stamp stamp);
void origin_lock_open(struct origin_lock_trace *trace, enum origin_lock part);
void origin_lock_close(struct origin_lock_trace *trace, enum origin_lock part);
void origin_finish_locks(enum origin_route route, struct origin_stamp stamp,
			 const struct origin_lock_trace *trace);

static inline struct origin_stamp origin_begin_period(enum origin_path path, u32 period)
{
	if (!period)
		return (struct origin_stamp){ .cpu = -1, .emitter = -1 };
	return origin_begin_sample(path, period);
}

static inline struct origin_stamp origin_begin(enum origin_path path)
{
	u32 period = READ_ONCE(schedorigin_period);

	if (!period)
		return (struct origin_stamp){ .cpu = -1, .emitter = -1 };
	if (path == ORIGIN_WAKE_MOVE) {
		u32 wake_period = READ_ONCE(schedorigin_wake_period);

		if (wake_period)
			period = wake_period;
	}
	return origin_begin_period(path, period);
}

static inline void origin_end(enum origin_path path, struct origin_stamp stamp)
{
	if (stamp.cpu >= 0)
		origin_finish_sample(path, stamp);
}

#endif
