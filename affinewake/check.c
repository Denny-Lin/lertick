/* SPDX-License-Identifier: GPL-2.0-only */
#define main original_main
#include "cw-check.c"
#undef main

static void expected(struct task_struct *p, s32 hint, u64 flags, s32 cpu,
		     bool fallback, int code)
{
	u32 calls = host_dfl_calls;
	s32 got = lertick_select_cpu(p, hint, flags);

	if (got != cpu || host_dfl_calls != calls + fallback) {
		fprintf(stderr, "wake placement check %d failed\n", code);
		exit(code);
	}
}

int main(void)
{
	const s32 chosen = PRIORCPU ? 1 : 2;
	struct task_struct *p;
	struct list_slot *slot;
	u64 key, pos, usage, queued;
	u32 list;

	reset(8);
	p = make(0, 0x0f, 1, 100);
	kernel_enqueue(p, 1, 1, SCX_ENQ_WAKEUP);
	schedule_cpu(1);
	CHECK(curr[1] == p);
	tick(1 << 1);
	sleep_task(p);
	CHECK(p->ctx.state == TASK_IN && p->ctx.usage == Q);
	list = p->ctx.list;
	CHECK(list && list < LIST_ALL);
	slot = &host_slots[list];
	CHECK(slot->state == SLOT_LIVE);
	host_this = 3;
	expected(p, 2, SCX_WAKE_TTWU, chosen, !PRIORCPU, 61);

	p->mask.bits[0] = 0x17;
	expected(p, 2, SCX_WAKE_TTWU, 2, true, 62);
	p->mask.bits[0] = 0x0f;
	host_online.bits[0] &= ~(1ULL << 1);
	expected(p, 2, SCX_WAKE_TTWU, 2, true, 63);
	host_online.bits[0] |= 1ULL << 1;
	expected(p, 2, SCX_WAKE_TTWU | SCX_WAKE_FORK, 2, true, 64);
	expected(p, 2, 0, 2, true, 64);
	p->migration_disabled = true;
	expected(p, 2, SCX_WAKE_TTWU, 2, true, 65);
	p->migration_disabled = false;
	p->no_ctx = true;
	expected(p, 2, SCX_WAKE_TTWU, 2, true, 66);
	p->no_ctx = false;
	slot->state = SLOT_CLAIMED;
	expected(p, 2, SCX_WAKE_TTWU, 2, true, 67);
	slot->state = SLOT_LIVE;
	p->ctx.state = TASK_FRESH;
	expected(p, 2, SCX_WAKE_TTWU, 2, true, 68);
	p->ctx.state = TASK_IN;
	p->cpu = 7;
	expected(p, 2, SCX_WAKE_TTWU, 2, true, 69);
	p->cpu = 1;

	usage = p->ctx.usage;
	kernel_enqueue(p, chosen, chosen, SCX_ENQ_WAKEUP);
	CHECK_ID(CK_PLACE, p->dsq == LIST_DSQ(list) && p->ctx.list == list);
	CHECK_ID(CK_CHARGE, p->ctx.usage == usage);
	key = p->scx.dsq_vtime;
	pos = p->ctx.pos;
	queued = p->dsq;
	schedule_cpu(3);
	CHECK_ID(CK_SERVED, curr[3] == p);
	tick(1 << 3);
	sleep_task(p);
	CHECK_ID(CK_CHARGE, p->ctx.usage == 2 * Q);
	printf("rank %llu position %llu dsq %llu after %llu\n",
	       (unsigned long long)key, (unsigned long long)pos,
	       (unsigned long long)queued, (unsigned long long)p->ctx.usage);

	/* All-CPU eligibility follows original C, including its fixed modes. */
	reset(8);
	p = make(0, 0xff, 1, 100);
	host_this = 3;
	select_mode = LERTICK_SELECT_CURRENT;
	expected(p, 2, SCX_WAKE_TTWU, 3, false, 70);
	select_mode = LERTICK_SELECT_IDLE;
	host_idle = 6;
	expected(p, 2, SCX_WAKE_TTWU | SCX_WAKE_SYNC, 6, false, 70);

	/* Nothing about the shortcut assumes a single mask word or eight CPUs. */
	reset(96);
	p = make(0, 0x03, 0, 100);
	memset(&p->mask, 0, sizeof(p->mask));
	set_cpu(64, &p->mask);
	set_cpu(65, &p->mask);
	p->cpu = 64;
	p->ctx.list = list_find(p, true);
	p->ctx.state = TASK_IN;
	CHECK(p->ctx.list && p->ctx.list < LIST_ALL);
	expected(p, 65, SCX_WAKE_TTWU | SCX_WAKE_SYNC, PRIORCPU ? 64 : 65,
		 !PRIORCPU, 71);
	p->mask.bits[1] &= ~(1ULL << 1);
	set_cpu(66, &p->mask);
	expected(p, 66, SCX_WAKE_TTWU, 66, true, 72);
	CHECK(host_gets == host_puts);
	reset(1);
	return 0;
}
