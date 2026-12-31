/* SPDX-License-Identifier: GPL-2.0-only */
#define main original_main
#include "cw-check.c"
#undef main

static void expect_flags(struct task_struct *p, s32 hint, u64 flags,
			 bool strip, int id)
{
	u32 calls = host_dfl_calls;
	u64 wanted = strip ? flags & ~(u64)SCX_WAKE_SYNC : flags;

	if (lertick_select_cpu(p, hint, flags) != hint ||
	    host_dfl_calls != calls + 1 || host_dfl_flags != wanted) {
		fprintf(stderr, "default wake flags check %d failed\n", id);
		exit(id);
	}
}

int main(void)
{
	const u64 sync = SCX_WAKE_TTWU | SCX_WAKE_SYNC | (1ULL << 39);
	struct task_struct *p;
	u32 list;
	u64 usage, key, pos;

	reset(8);
	p = make(0, 0x0f, 1, 100);
	kernel_enqueue(p, 1, 1, SCX_ENQ_WAKEUP);
	schedule_cpu(1);
	CHECK(curr[1] == p);
	tick(1 << 1);
	sleep_task(p);
	CHECK(p->ctx.state == TASK_IN && p->ctx.usage == Q);
	list = p->ctx.list;
	CHECK(list && list < LIST_ALL && host_slots[list].state == SLOT_LIVE);
	host_this = 3;
	expect_flags(p, 2, sync, MASKEDSYNC, 81);
	expect_flags(p, 2, sync | SCX_WAKE_FORK, false, 82);
	expect_flags(p, 2, sync & ~(u64)SCX_WAKE_SYNC, false, 83);
	expect_flags(p, 2, sync & ~(u64)SCX_WAKE_TTWU, false, 84);
	p->mask.bits[0] = 0x1b;
	expect_flags(p, 2, sync, false, 85);
	p->mask.bits[0] = 0x0f;
	host_this = 4;
	expect_flags(p, 2, sync, false, 86);
	host_this = 1;
	expect_flags(p, 2, sync, false, 87);
	host_this = 3;
	p->no_ctx = true;
	expect_flags(p, 2, sync, false, 88);
	p->no_ctx = false;
	p->ctx.state = TASK_FRESH;
	expect_flags(p, 2, sync, false, 89);
	p->ctx.state = TASK_IN;
	host_slots[list].state = SLOT_CLAIMED;
	expect_flags(p, 2, sync, false, 90);
	host_slots[list].state = SLOT_LIVE;
	p->migration_disabled = true;
	expect_flags(p, 2, sync, false, 91);
	p->migration_disabled = false;

	/*
	 * Supply legal selections on two different CPUs to the real enqueue.
	 * This isolates queue/key/charge from the model of the kernel picker.
	 */
	usage = p->ctx.usage;
	kernel_enqueue(p, MASKEDSYNC ? 1 : 3, MASKEDSYNC ? 1 : 3, SCX_ENQ_WAKEUP);
	CHECK_ID(CK_PLACE, p->dsq == LIST_DSQ(list) && p->ctx.list == list);
	CHECK_ID(CK_CHARGE, p->ctx.usage == usage);
	key = p->scx.dsq_vtime;
	pos = p->ctx.pos;
	schedule_cpu(3);
	CHECK_ID(CK_SERVED, curr[3] == p);
	tick(1 << 3);
	sleep_task(p);
	CHECK_ID(CK_CHARGE, p->ctx.usage == 2 * Q);
	printf("rank %llu position %llu dsq %llu after %llu\n",
	       (unsigned long long)key, (unsigned long long)pos,
	       (unsigned long long)LIST_DSQ(list), (unsigned long long)p->ctx.usage);

	/* Full affinity still uses F's own wake learning or fixed selection. */
	reset(8);
	p = make(0, 0xff, 1, 100);
	host_this = 3;
	select_mode = LERTICK_SELECT_CURRENT;
	CHECK(lertick_select_cpu(p, 2, sync) == 3 && host_dfl_calls == 0);
	select_mode = LERTICK_SELECT_IDLE;
	host_idle = 6;
	CHECK(lertick_select_cpu(p, 2, sync) == 6 && host_dfl_calls == 0);

	reset(96);
	p = make(0, 0x07, 0, 100);
	memset(&p->mask, 0, sizeof(p->mask));
	set_cpu(64, &p->mask);
	set_cpu(65, &p->mask);
	set_cpu(66, &p->mask);
	p->cpu = 64;
	p->ctx.list = list_find(p, true);
	p->ctx.state = TASK_IN;
	host_this = 65;
	CHECK(p->ctx.list && p->ctx.list < LIST_ALL);
	expect_flags(p, 64, sync, MASKEDSYNC, 92);
	p->mask.bits[1] &= ~(1ULL << 2);
	set_cpu(67, &p->mask);
	expect_flags(p, 64, sync, false, 93);
	CHECK(host_gets == host_puts);
	return 0;
}
