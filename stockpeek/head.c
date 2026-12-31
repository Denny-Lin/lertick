/* SPDX-License-Identifier: GPL-2.0-only */
#define main original_main
#include "../replay/cw-check.c"
#undef main
#undef LINUX_KERNEL_VERSION
#define LINUX_KERNEL_VERSION KERNEL_VERSION(7, 1, 0)

static struct task_struct *first, *second;
static int calls, peeks, count;

static struct task_struct *peek(void)
{
	return peeks++ ? second : first;
}

#define scx_bpf_dsq_nr_queued(d) (++calls, count)
#define scx_bpf_dsq_peek(d) peek()
#define __COMPAT_scx_bpf_dsq_peek(d) peek()
#define earliest_allowed real_earliest_allowed
#include "head.h"

static void check(u64 expected, int queries, int reads, int rc)
{
	u64 at = 0;

	calls = peeks = 0;
	if (real_earliest_allowed(PREFERRED_DSQ(0), 0, &at) != expected ||
	    calls != queries || peeks != reads || at != (expected == 51 ? 37 : 0)) {
		fprintf(stderr, "stock peek case %d\n", rc);
		exit(rc);
	}
}

int main(void)
{
	struct task_struct *t;

	reset(4);
	t = make(0,15,0,100);
	t->scx.dsq = &t->sampled;
	t->sampled.id = PREFERRED_DSQ(0);
	t->sampled.first_task = t;
	t->scx.dsq_vtime = 51;
	t->scx.runnable_at = 37;

	check(0, COUNTED, 1, 71);
	count = -1;
	check(COUNTED ? VTIME_UNSURE : 0, COUNTED, 1, 72);
	count = 1;
	second = t;
	check(COUNTED ? 51 : 0, COUNTED, COUNTED ? 2 : 1, 73);
	first = t;
	check(51, 0, 1, 74);
	t->sampled.first_task = NULL;
	check(VTIME_UNSURE, 0, 1, 75);
	puts("stock 7.1 empty and live queue head checks passed");
}
