/* SPDX-License-Identifier: GPL-2.0 */
#define main original_main
#include "cw-check.c"
#undef main

enum outcome {
	EMPTY, SAME, KEY_LATE, AFFINITY, MIGRATION, LEFT, OTHER,
	REQUEUED, LOSES_DURING_MOVE, KERNEL_REFUSES,
};

static struct task_struct *held;
static enum outcome event;
static unsigned calls;

static struct task_struct *first(u64 dsq)
{
	CHECK(dsq == PREFERRED_DSQ(1));
	if (event == EMPTY)
		return NULL;
	if (event == LEFT)
		held->scx.dsq = NULL;
	if (event == OTHER)
		held->sampled.id = PREFERRED_DSQ(2);
	if (event == REQUEUED)
		held->scx.dsq_seq++;
	return held;
}

static bool kernel_move(struct task_struct *p, u64 target, u64 flags)
{
	calls++;
	CHECK(p == held && target == SCX_DSQ_LOCAL_ON && !flags);
	if (event == LOSES_DURING_MOVE)
		p->scx.dsq = NULL;
	return p->scx.dsq && p->scx.dsq->id == PREFERRED_DSQ(1) &&
	       p->scx.dsq_seq == 70 && event != KERNEL_REFUSES;
}

#undef bpf_for_each
#define bpf_for_each(type, p, dsq, flags) \
	for ((p) = first(dsq); (p); (p) = NULL)
#undef scx_bpf_dsq_move
#define scx_bpf_dsq_move(it, p, target, flags) kernel_move(p, target, flags)
#define move_found tested_move
#include "move.h"

static void one(enum outcome test, bool ok, unsigned expected)
{
	reset(4);
	event = test;
	calls = 0;
	held = make(0, event == AFFINITY ? 2 : 15, 1, 100);
	held->scx.dsq_seq = 70;
	held->migration_disabled = event == MIGRATION;
	host_insert(held, PREFERRED_DSQ(1), Q, event == KEY_LATE ? 43 : 42);
	CHECK(tested_move(PREFERRED_DSQ(1), 0, 42) == ok);
	CHECK(calls == expected);
}

int main(void)
{
	one(EMPTY, false, 0);
	one(SAME, true, 1);
	one(KEY_LATE, false, 0);
	one(AFFINITY, false, 0);
	one(MIGRATION, false, 0);
	one(LEFT, false, !DEPARTED);
	one(OTHER, false, !DEPARTED);
	one(REQUEUED, false, 1);
	one(LOSES_DURING_MOVE, false, 1);
	one(KERNEL_REFUSES, false, 1);
	puts("10 move outcomes checked");
	return 0;
}
