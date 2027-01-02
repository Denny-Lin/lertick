/* SPDX-License-Identifier: GPL-2.0-only */
#define main original_main
#include "cw-check.c"
#undef main

static struct task_struct *put(int index, int cpu, u64 dsq, int key, int age)
{
	struct task_struct *p = make(index, 15, cpu, 100);

	host_insert(p, dsq, Q, T0 + key * Q);
	p->scx.runnable_at = age;
	return p;
}

static void route(int c, int test)
{
	int other = (c + 1) % 4;
	u64 here = PREFERRED_DSQ(c);
	struct task_struct *p, *r, *want;

	reset(4);
	consumed = 0;
	replace_at_peek = false;
	p = put(0, c, here, 100, 2);
	r = put(1, other, PREFERRED_DSQ(other), test == 1 ? 99 :
		test == 2 ? 100 : 101, test == 2 ? 1 : 2);
	want = test == 1 || test == 2 ? r : p;
	if (test == 3) {
		refuse_p = p;
		refuse_cpu = c;
		refuse_dsq = here;
	}
	if (test == 4)
		unsure_dsq = PREFERRED_DSQ(other);
	if (test == 5) {
		/* Inject a replacement before the bound check, even though
		 * the owner lock should prevent this on the real path. */
		put(2, c, here, 105, 2);
		replace_at_peek = true;
		want = r;
	}
	if (test == 6) {
		want = make(3, 1ULL << c, c, 100);
		host_insert(want, CPU_DSQ(c), Q, T0 + 50 * Q);
	}
	schedule_cpu(c);
	CHECK_ID(41, curr[c] == want);
	CHECK_ID(42, consumed == (unsigned)(test == 0 || test == 3));
	CHECK_ID(43, refused == (unsigned)(test == 3));
	CHECK_ID(44, host_stats[LERTICK_STAT_RESCANS] ==
			 (test == 4 ? 3U : (unsigned)(test == 3 || test == 5)));
	if (test == 5)
		CHECK_ID(45, !replace_at_peek && dsq_head(here) == &tasks[2]);
}

int main(void)
{
	for (int c = 0; c < 4; c++)
		for (int t = 0; t < 7; t++)
			route(c, t);
	puts("28 owner, remote, tie, retry, unsure, replacement and affinity cases");
	return 0;
}
