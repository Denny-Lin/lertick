/* SPDX-License-Identifier: GPL-2.0 */
#define main original_main
#include "cw-check.c"
#undef main

static void looks(u32 expected)
{
	if (host_state_lookups != expected) {
		fprintf(stderr, "state lookup count: %u, expected %u\n",
			host_state_lookups, expected);
		exit(46);
	}
}

static u64 run_scan(u32 list, u64 prev_key)
{
#ifdef RESULT_ARG
	return earliest_queue(0, list, prev_key, false, &host_found);
#else
	return earliest_queue(0, list, prev_key, false);
#endif
}

int main(void)
{
	struct task_struct *t;
	int missing;

	for (missing = 0; missing <= 1; missing++) {
		/* The all-CPU head reads the live shift when state is present. */
		reset(4);
		t = make(0, 15, 0, 100);
		host_insert(t, PREFERRED_DSQ(0), Q, T0);
		host_cs[0].z[shift_index(LIST_ALL)] = Q;
		host_no_state = missing;
		host_state_lookups = 0;
		CHECK(run_scan(0, 0) == PREFERRED_DSQ(0));
		CHECK(host_found.raw == T0);
		CHECK(host_found.cmp == (missing ? T0 : T0 - Q));
		looks(STATE_LOOKUPS);

		/* The prev-only path raises the live shift when state exists. */
		reset(4);
		host_found.raw = 77;
		host_cs[0].visible[0] |= 1ULL << 2;
		host_cs[1].visible[0] |= 1ULL << 2;
		host_cs[1].h = T0 + 40 * Q;
		host_no_state = missing;
		host_state_lookups = 0;
		CHECK(run_scan(2, T0 + 40 * Q) == SCX_DSQ_INVALID);
		CHECK(host_found.raw == 77);
		CHECK(host_cs[0].z[shift_index(2)] == (missing ? 0 : 8 * Q));
		CHECK(host_stats[LERTICK_STAT_SHIFTS] == (missing ? 0 : 1));
		looks(STATE_LOOKUPS + (missing ? 0 : 4));
	}
	puts("scan-state lookups and choices checked");
	return 0;
}
