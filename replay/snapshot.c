/* SPDX-License-Identifier: GPL-2.0 */
/* Drive move_found independently at the new(), next() and move() boundaries.
 * No model of locks or elapsed time. The caller owns the next dispatch.
 */
#define main original_main
#include "cw-check.c"
#undef main

enum change {
	STILL, LOCAL, EMPTY, INIT_FAIL, REPLACED, REQUEUED, DISAPPEARED,
	REBOUND, MIGRATION_OFF, LATER, REFUSED, FROM_ELSEWHERE, LOST_AT_MOVE
};
static enum change event;
static int starts, steps, takes, ends;
static struct task_struct *first, *other, *picked, *iterated;
static int begin_it(struct bpf_iter_scx_dsq *it, u64 dsq, unsigned flags)
{
	CHECK(++starts == 1 && !flags);
	it->id = dsq;
	switch (event) {
	case INIT_FAIL: return -1;
	case REPLACED: first->sampled.first_task = iterated = other; break;
	case REQUEUED: first->scx.dsq_seq++; iterated = NULL; break;
	case DISAPPEARED: first->scx.dsq = NULL; iterated = NULL; break;
	case FROM_ELSEWHERE: first->sampled.id++; iterated = NULL; break;
	case REBOUND: first->mask.bits[0] = 2; break;
	case MIGRATION_OFF: first->migration_disabled = true; break;
	case LATER: first->scx.dsq_vtime++; break;
	default: break;
	}
	return 0;
}
static struct task_struct *step_it(struct bpf_iter_scx_dsq *it)
{
	CHECK(starts == 1 && !ends && ++steps == 1);
	return iterated;
}
static bool accept_it(struct bpf_iter_scx_dsq *it, struct task_struct *p, u64 target)
{
	CHECK(starts == 1 && !ends && ++takes == 1);
	CHECK(it->id == PREFERRED_DSQ(1) && target == SCX_DSQ_LOCAL_ON);
	picked = p;
	if (event == LOST_AT_MOVE) {
		p->scx.dsq = NULL;
		return false;
	}
	return event != REFUSED;
}
#undef scx_bpf_dsq_move
#define bpf_iter_scx_dsq_new begin_it
#define bpf_iter_scx_dsq_next step_it
#define bpf_iter_scx_dsq_destroy(it) (++ends)
#define scx_bpf_dsq_move(it,p,t,f) accept_it(it,p,t)
#define move_found observed_move
#include "snapshot.h"
static void one(enum change e, int slow, int target, int ok)
{
	u64 id = PREFERRED_DSQ(1);
	reset(4);
	host_this = 0;
	event = e;
	starts = steps = takes = ends = 0;
	first = make(0, 15, e == LOCAL ? 0 : 1, 100);
	other = make(1, 15, 1, 100);
	first->scx.dsq_seq = 70;
	other->scx.dsq_vtime = 41;
	if (e != EMPTY)
		host_insert(first, id, Q, 42);
	picked = NULL;
	iterated = e == EMPTY ? NULL : first;
	CHECK(observed_move(id, 0, 42) == ok);
	CHECK(starts == 1 && ends == 1 && steps == slow);
	CHECK(takes == !!target);
	CHECK(picked == (target == 2 ? other : target ? first : NULL));
}
int main(void)
{
	one(STILL, 0, 1, 1);
	one(LOCAL, 0, 1, 1);
	one(EMPTY, 1, 0, 0);
	one(INIT_FAIL, 0, 0, 0);
	one(REPLACED, 1, 2, 1);
	one(REQUEUED, 1, 0, 0);
	one(DISAPPEARED, 1, 0, 0);
	one(FROM_ELSEWHERE, 1, 0, 0);
	one(REBOUND, 0, 0, 0);
	one(MIGRATION_OFF, 0, 0, 0);
	one(LATER, 0, 0, 0);
	one(REFUSED, 0, 1, 0);
	one(LOST_AT_MOVE, 0, 1, 0);
	puts("snapshot: 13 transitions checked");
	return 0;
}
