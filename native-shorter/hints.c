/* SPDX-License-Identifier: GPL-2.0-only */
#define main original_main
#include "cw-check.c"
#undef main

int main(void)
{
	const u64 sync = SCX_WAKE_TTWU | SCX_WAKE_SYNC;
	struct task_struct *w, *p, *a, *b, *c;
	int picked;

	reset(4);
	w = make(0, 15, 0, 100);
	p = make(1, 15, 2, 100);
	a = make(2, 15, 0, 100);
	b = make(3, 15, 2, 100);
	c = make(4, 15, 2, 100);
	host_this = 0;
	host_current = w;
	select_mode = LERTICK_SELECT_IDLE;
	CHECK_ID(66, lertick_select_cpu(p, 1, sync) == 0);
	host_insert(a, PREFERRED_DSQ(0), Q, T0 + 2*Q);
	CHECK_ID(70, lertick_select_cpu(p, 1, sync) == 2);
	host_insert(b, PREFERRED_DSQ(2), Q, T0 + 3*Q);
	CHECK_ID(71, lertick_select_cpu(p, 1, sync) == 0);
	host_insert(c, PREFERRED_DSQ(2), Q, T0 + 4*Q);
	CHECK_ID(67, lertick_select_cpu(p, 1, sync) == 0);
	dsq_remove(c);
	dsq_remove(b);
	fake_depth = -1;
	CHECK_ID(72, lertick_select_cpu(p, 1, sync) == 0);
	fake_depth = -2;
	CHECK_ID(68, lertick_select_cpu(p, 1, sync) == 0);
	fake_depth = 0;
	host_online.bits[0] = 11;
	CHECK_ID(73, lertick_select_cpu(p, 1, sync) == 0);
	host_online.bits[0] = 15;
	p->cpu = -1;
	CHECK_ID(69, lertick_select_cpu(p, 1, sync) == 0);
	p->cpu = 4;
	CHECK_ID(69, lertick_select_cpu(p, 1, sync) == 0);
	p->cpu = 2;
	p->migration_disabled = true;
	CHECK_ID(74, lertick_select_cpu(p, 1, sync) == 1);
	p->migration_disabled = false;
	CHECK_ID(74, lertick_select_cpu(p, 1, sync | SCX_WAKE_FORK) == 1);
	CHECK_ID(74, host_dfl_calls == 2);
	CHECK_ID(74, lertick_select_cpu(p, 1, SCX_WAKE_TTWU) == 0);
	host_idle = 3;
	CHECK_ID(75, lertick_select_cpu(p, 1, sync) == 3 && host_idle == -1);
	select_mode = LERTICK_SELECT_CURRENT;
	CHECK_ID(76, lertick_select_cpu(p, 1, sync) == 0);
	select_mode = LERTICK_SELECT_LEARN;
	w->ctx.sl = (struct sel_learn){
		.count = 102, .group = 1, .known = 1, .seen = 3, .valid = 1,
	};
	picked = sync_wake(w, 0, p, 102);
	CHECK_ID(77, picked == 2 && tried && host_gets == host_puts);
	check_event(w, p, &seq[4], 0, CK_PREDICT);
	kernel_enqueue(p, picked, picked, SCX_ENQ_WAKEUP | SCX_ENQ_CPU_SELECTED);
	CHECK_ID(78, p->dsq == PREFERRED_DSQ(2) && p->ctx.list == LIST_ALL);
	CHECK_ID(78, p->scx.dsq_vtime == T0 + Q && !p->ctx.usage);
	schedule_cpu(3);
	CHECK_ID(79, curr[3] == p && dsq_head(PREFERRED_DSQ(0)) == a);
	tick(8);
	sleep_task(p);
	CHECK_ID(79, p->ctx.usage == Q && p->served == Q && !host_errors);
	puts("depth, eligibility, placement, remote service and charge checked");
	return 0;
}
