/* SPDX-License-Identifier: GPL-2.0 */
#define main original_main
#include "cw-check.c"
#undef main

static void check_reads(int self, int n, int uncertain, bool last)
{
	u64 expected[SIM_CPUS + 3] = { CPU_DSQ(self), PREFERRED_DSQ(self) };
	int c, count = 2;

	for (c = 0; c < n; c++) {
		if (c == self)
			continue;
		expected[count++] = PREFERRED_DSQ(c);
		if (c == uncertain) {
			if (!last)
				break;
			expected[count++] = PREFERRED_DSQ(c);
		}
	}
	if (host_head_count != count ||
	    memcmp(host_heads, expected, sizeof(*expected) * count)) {
		fprintf(stderr, "preferred read order mismatch at width %d\n", n);
		exit(48);
	}
}

static void run_scan(int n, int unsure, bool last)
{
	struct task_struct *tail, *u;
	u64 mask = (1ULL << n) - 1;
	int self = n == 1 ? 0 : 1;
	u64 selected;
	u64 tail_key = last || unsure >= 0 ? T0 + 40 * Q : T0 + 1;

	reset(n);
	tail = make(0, mask, n - 1, 100);
	host_insert(tail, PREFERRED_DSQ(n - 1), Q, tail_key);
	if (last || unsure >= 0) {
		host_cs[self].z[shift_index(LIST_ALL)] = 3 * Q;
		host_cs[n - 1].h = T0 + 80 * Q;
	}
	if (unsure >= 0) {
		u = make(1, mask, unsure, 100);
		unsure_dsq = PREFERRED_DSQ(unsure);
		host_insert(u, unsure_dsq, Q, T0);
	}
	host_log_heads = true;
	selected = earliest_queue(self, 0, 0, last);
	check_reads(self, n, unsure, last);
	if (unsure >= 0 && !last) {
		CHECK(selected == PREFERRED_DSQ(unsure));
		CHECK(host_found.raw == VTIME_UNSURE);
	} else {
		CHECK(selected == PREFERRED_DSQ(n - 1));
		CHECK(host_found.raw == tail_key);
		if (last) {
			u64 z = (unsure >= 0 ? 3 : 24) * Q;

			CHECK(host_cs[self].z[shift_index(LIST_ALL)] == z);
			CHECK(host_found.cmp == tail_key - z);
		}
	}
}

int main(void)
{
	for (int n = 1; n <= SIM_CPUS; n++)
		run_scan(n, -1, false);
	run_scan(9, 4, false);
	run_scan(9, 4, true);
	run_scan(9, -1, true);
	puts("preferred head read order and retry checked for 1–16 simulated CPUs");
	return 0;
}
