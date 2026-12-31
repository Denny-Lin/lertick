/* SPDX-License-Identifier: GPL-2.0-only */
#include <stdint.h>
#include <stdio.h>

typedef uint32_t u32;
#undef __always_inline
#define __always_inline inline __attribute__((always_inline))
#define READ_ONCE(x) (x)

struct scx_dispatch_q { int id; };
struct rq { int cpu; };
struct task_struct {
	struct {
		const struct scx_dispatch_q *dsq;
		u32 dsq_seq;
		int holding_cpu;
	} scx;
	struct rq *rq;
};

static inline int u32_before(u32 a, u32 b)
{
	return (int32_t)(a - b) < 0;
}

#define task_rq(p) ((p)->rq)
#include "miss-reasons.h"
#include "miss-predicate.h"

int main(void)
{
	struct scx_dispatch_q old = { .id = 1 }, queue = { .id = 2 };
	struct rq same = { .cpu = 1 }, other = { .cpu = 2 };
	struct task_struct p = {
		.scx = { .dsq = &old, .dsq_seq = 0, .holding_cpu = 2 },
		.rq = &other,
	};
	u32 cutoff = UINT32_MAX;

	if (observe_move_validation(&p, &queue, &same, cutoff) != MISS_MEMBERSHIP)
		return 71;
	p.scx.dsq = &queue;
	if (observe_move_validation(&p, &queue, &same, cutoff) != MISS_SEQUENCE)
		return 72;
	p.scx.dsq_seq = cutoff;
	if (observe_move_validation(&p, &queue, &same, cutoff) != MISS_HOLDING)
		return 73;
	p.scx.holding_cpu = -1;
	if (observe_move_validation(&p, &queue, &same, cutoff) != MISS_TASK_RQ)
		return 74;
	p.rq = &same;
	if (observe_move_validation(&p, &queue, &same, cutoff) != MISS_COMPATIBLE)
		return 75;
	puts("move observation precedence passed");
	return 0;
}
