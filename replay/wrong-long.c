/*
 * A synthetic long-run extension to the extracted-source regression.
 * The waker and a lower-weight rival compete on CPU 0. The wakee may
 * run on any CPU. Only CPU 0 and the last CPU participate in dispatch.
 * The kernel, clocks, locks, idle helper and order of events are stubs.
 */
#define main replay_original
#include "cw-check.c"
#undef main

enum { WAKEUPS = 4106 };

static const struct want *event(int e)
{
	return &seq[e < 10 ? e : 6 + (e - 10) % 4];
}
static unsigned long input(int e)
{
	return event(e)->nv + (e < 10 ? 0 : 2 * (1 + (e - 10) / 4));
}

static void run_cycle(int cpus, int first, int mode)
{
	int end = cpus - 1;
	u64 allowed = (1ULL << cpus) - 1;
	int e = 0, miss = 0, blocks = 0, visits = 0;
	int age = 0, longest = 0, last_age = 0;
	int at0 = 0, far = 0, cross = 0, idle = 0;
	int offer = -1;
	unsigned long count = input(0);
	struct task_struct *w, *b, *t;

	reset(cpus);
	select_mode = mode;
	w = make(0, 1, 0, 100);
	b = make(1, 1, 0, 25);
	t = make(2, allowed, end, 100);
	t->scx.flags = 0;
	lertick_enqueue(w, 0);
	CHECK_ID(CK_SETUP, !schedule_cpu(0) && curr[0] == w);
	lertick_enqueue(b, 0);
	for (;;) {
		/* A limit on the test, never a priority boost. */
		CHECK_ID(CK_SERVED, ++visits < 10 * WAKEUPS);
		CHECK_ID(CK_ELIGIBLE, curr[0] && (!curr[end] || curr[end] == t));
		CHECK_ID(CK_ELIGIBLE, curr[0] == b || b->dsq == CPU_DSQ(0));
		tick(allowed);
		if (curr[0] == b)
			age = 0;
		else if (++age > longest)
			longest = age;
		if (t->on >= 0) {
			CHECK_ID(CK_ELIGIBLE, t->on == 0 || t->on == end);
			at0 += t->on == 0;
			far += t->on == end;
			cross += t->on != offer;
			sleep_task(t);
			CHECK_ID(CK_CHARGE, t->served == (u64)e * Q &&
				 t->ctx.usage == t->served && !t->ctx.frac);
			if (e == WAKEUPS)
				break;
			if (!w->scx.flags)
				kernel_enqueue(w, 0, 0, SCX_ENQ_WAKEUP);
		}
		if (curr[0] == w) {
			CHECK_ID(CK_SETUP, !t->scx.flags && t->on < 0 && !curr[end]);
			CHECK_ID(CK_WRONG, count == input(e));
			if (mode == LERTICK_SELECT_LEARN && event(e)->judged) {
				/* Score the preceding event, including ties at zero. */
				CHECK_ID(CK_WRONG, tried != (count == w->nvcsw));
				miss++;
			}
			host_idle = end;
			offer = sync_wake(w, 0, t, count);
			if (mode == LERTICK_SELECT_LEARN) {
				check_event(w, t, event(e), count - event(e)->nv, CK_WRONG);
			} else {
				CHECK_ID(CK_PREDICT, !w->ctx.sl.seen &&
					 tried == (mode == LERTICK_SELECT_IDLE));
			}
			CHECK_ID(CK_PLACE, offer == (tried ? end : 0));
			idle += tried;
			kernel_enqueue(t, offer, offer,
				       SCX_ENQ_WAKEUP | SCX_ENQ_CPU_SELECTED);
			CHECK_ID(CK_PLACE, t->dsq == PREFERRED_DSQ(offer));
			e++;
			if (e < WAKEUPS && input(e) != count) {
				/* A real stop in the replay, already served this tick. */
				sleep_task(w);
				blocks++;
				count++;
			}
		}
		/* Prescribed orders exercise both busy and idle placements. */
		CHECK_ID(CK_SETUP, !schedule_cpu(first ? end : 0));
		CHECK_ID(CK_SETUP, !schedule_cpu(first ? 0 : end));
		if (e > at0 + far)
			CHECK_ID(CK_SERVED, t->on >= 0);
	}
	last_age = age;
	if (curr[0])
		sleep_task(curr[0]);
	CHECK_ID(CK_WRONG, e == WAKEUPS && blocks == (int)(input(e-1)-input(0)));
	CHECK_ID(CK_WRONG, miss == (mode == LERTICK_SELECT_LEARN ? e-4 : 0));
	CHECK_ID(CK_WRONG, idle == (mode == LERTICK_SELECT_LEARN ?
			2051 : (mode == LERTICK_SELECT_IDLE ? e : 0)));
	CHECK_ID(CK_CHARGE, w->served == w->ctx.usage && !w->ctx.frac);
	CHECK_ID(CK_CHARGE, b->served && b->served * 4 == b->ctx.usage && !b->ctx.frac);
	CHECK_ID(CK_CHARGE, (b->served + w->served) / Q + at0 == (u64)visits);
	CHECK_ID(CK_SERVED, e == at0 + far && t->served == (u64)e * Q);
	CHECK_ID(CK_SETUP, !host_errors && !host_dfl_calls);
	printf("%d %d %d %d %d %d %d %d %d %d %d %llu %llu %d %d\n",
	       cpus, first, mode, e, blocks, miss, idle, at0, far, cross, visits,
	       (unsigned long long)(w->served/Q), (unsigned long long)(b->served/Q),
	       longest, last_age);
}

int main(void)
{
	const int modes[] = {LERTICK_SELECT_LEARN, LERTICK_SELECT_CURRENT,
			     LERTICK_SELECT_IDLE};
	puts("slots far_first mode wakes voluntary wrong idle run0 far other ticks W B gapB endB");
	for (int n=2; n<=SIM_CPUS; n++)
		for (int i=0; i<2; i++)
			for (int j=0; j<3; j++)
				run_cycle(n, i, modes[j]);
	return 0;
}
