/* SPDX-License-Identifier: GPL-2.0 */
/* Exercise the extracted earliest_allowed() in addition to cw's stand-in. */
#define main original_main
#include "cw-check.c"
#undef main

#ifndef PEEKCOUNT
#define PEEKCOUNT 0
#endif
static int counts, peeks, slow, count, fused, test_case;
static struct task_struct *direct, *fallback;
#define scx_bpf_dsq_nr_queued(d) (++counts, count)
#define scx_bpf_dsq_peek(d) (++peeks, direct)
#define scx_bpf_lab_peek_count(d, n) (++fused, direct ? direct : (*(n) = count, direct))
#define __COMPAT_scx_bpf_dsq_peek(d) (++slow, fallback)
#define earliest_allowed real_earliest_allowed
#include "head.h"

static void verify(u64 dsq, u64 expected, int nr, int fast, int compat)
{
	counts = peeks = slow = fused = 0;
	u64 at = 0;
	u64 k = real_earliest_allowed(dsq, 0, &at);

	test_case++;
	if (k != expected || counts != (PEEKCOUNT ? 0 : nr) ||
	    peeks != (PEEKCOUNT ? 0 : fast) || fused != (PEEKCOUNT ? fast : 0) ||
	    slow != compat || at != (expected == 42 ? 37 : 0)) {
		fprintf(stderr, "head check case %d\n", test_case);
		exit(50 + test_case);
	}
}
int main(void)
{
	u64 own = PREFERRED_DSQ(0), other = PREFERRED_DSQ(1);
	reset(4);
	struct task_struct *t = make(0,15,0,100);
	t->scx.dsq = &t->sampled;
	t->sampled.id = own;
	t->sampled.first_task = t;
	t->scx.dsq_vtime = 42;
	t->scx.runnable_at = 37;
	host_this = 0;
	count = 0;
	verify(own,0,1,1-OWNER,0);
	verify(other,0,1,1,0);
	verify(CPU_DSQ(0),0,1,1,0);
	verify(LIST_DSQ(1),0,1,1,0);
	host_this = 1;
	verify(own,0,1,1,0);
	host_this = 0;
	count = -1;
	verify(own,VTIME_UNSURE,1+OWNER,1,0);
	verify(other,VTIME_UNSURE,1,1,0);
	count = 1;
	fallback = t;
	verify(own,42,1+OWNER,1,1);
	direct = t;
	verify(own,42,OWNER,1,0);
	verify(other,VTIME_UNSURE,0,1,0);
	t->sampled.first_task = NULL;
	verify(own,VTIME_UNSURE,OWNER,1,0);
	t->sampled.first_task = t;
	t->mask.bits[0] = 2;
	verify(own,VTIME_UNSURE,OWNER,1,0);
	t->mask.bits[0] = 15;
	t->cpu = 1;
	t->migration_disabled = true;
	verify(own,VTIME_UNSURE,OWNER,1,0);
	puts("heads: empty, error, reread, local, remote, changed, mask, migration");
}
