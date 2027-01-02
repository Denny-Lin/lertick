/* SPDX-License-Identifier: GPL-2.0-only */
#define main original_main
#include "cw-check.c"
#undef main

int main(void)
{
	struct task_struct *w, *p;
	struct sel_learn before;
	u64 flags = SCX_WAKE_TTWU | SCX_WAKE_SYNC;
	s32 picked;

	reset(4);
	w = make(0, 15, 0, 100);
	p = make(1, 15, 2, 100);
	host_current = w;
	host_this = 0;
	before = w->ctx.sl;
	select_mode = LERTICK_SELECT_IDLE;
	CHECK_ID(50, lertick_select_cpu(p, 2, flags) == 2);
	CHECK_ID(51, lertick_select_cpu(p, 1, flags) == 2);
	host_online.bits[0] = 11;
	CHECK_ID(52, lertick_select_cpu(p, 1, flags) == 0);
	host_online.bits[0] = 15;
	CHECK_ID(53, host_gets == host_puts && host_gets == 3);
	CHECK_ID(54, host_idle_picks == 3 && !host_dfl_calls);
	p->cpu = -1;
	CHECK_ID(55, lertick_select_cpu(p, 1, flags) == 0);
	p->cpu = 4;
	CHECK_ID(55, lertick_select_cpu(p, 1, flags) == 0);
	p->cpu = 0;
	CHECK_ID(55, lertick_select_cpu(p, 1, flags) == 0);
	p->cpu = 2;
	CHECK_ID(56, lertick_select_cpu(p, 1, flags | SCX_WAKE_FORK) == 1);
	p->migration_disabled = true;
	CHECK_ID(56, lertick_select_cpu(p, 1, flags) == 1);
	p->migration_disabled = false;
	CHECK_ID(56, host_dfl_calls == 2 && host_idle_picks == 6);
	CHECK_ID(57, lertick_select_cpu(p, 1, SCX_WAKE_TTWU) == 0);
	host_idle = 3;
	CHECK_ID(58, lertick_select_cpu(p, 1, flags) == 3 && host_idle == -1);
	select_mode = LERTICK_SELECT_CURRENT;
	CHECK_ID(59, lertick_select_cpu(p, 1, flags) == 0 && host_idle_picks == 7);
	CHECK_ID(59, same_sl(&before, &w->ctx.sl));
	select_mode = LERTICK_SELECT_LEARN;
	w->ctx.sl = (struct sel_learn){
		.count = 102, .group = 1, .known = 1, .seen = 3, .valid = 1,
	};
	picked = sync_wake(w, 0, p, 102);
	CHECK_ID(60, tried && picked == 2 && host_gets == host_puts);
	check_event(w, p, &seq[4], 0, CK_PREDICT);
	kernel_enqueue(p, picked, picked, SCX_ENQ_WAKEUP | SCX_ENQ_CPU_SELECTED);
	CHECK_ID(61, p->dsq == PREFERRED_DSQ(2) && p->ctx.list == LIST_ALL);
	CHECK_ID(61, p->scx.dsq_vtime == T0 + Q && !p->ctx.usage);
	schedule_cpu(3);
	CHECK_ID(62, curr[3] == p);
	tick(8);
	sleep_task(p);
	CHECK_ID(62, p->ctx.usage == Q && p->served == Q && !host_errors);
	puts("idle miss, old CPU, rank, remote service and charge checked");
	return 0;
}
