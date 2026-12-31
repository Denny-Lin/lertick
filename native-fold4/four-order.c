/* SPDX-License-Identifier: GPL-2.0-only */
#define main original_main
#include "cw-check.c"
#undef main

static void simulate(int n, int cpu, unsigned occupied, int uncertain,
		     bool last, int mode)
{
	u64 reads[SIM_CPUS + 3] = {CPU_DSQ(cpu)};
	u64 keys[SIM_CPUS] = {}, ages[SIM_CPUS] = {};
	u64 expected = SCX_DSQ_INVALID, expected_key = 0, expected_age = 0;
	u64 mask = (1ULL << n) - 1;
	int c, i, count = 1;

	reset(n);
	for (c = 0; c < n; c++) {
		struct task_struct *task;

		if (!(occupied & (1U << c)))
			continue;
		task = make(c, mask, c, 100);
		keys[c] = T0 + (mode == 2 && c == n - 1 ? 1 : 2) * Q;
		ages[c] = mode == 1 ? n - c : 1;
		host_insert(task, PREFERRED_DSQ(c), Q, keys[c]);
		task->scx.runnable_at = ages[c];
	}
	if (uncertain >= 0)
		unsure_dsq = PREFERRED_DSQ(uncertain);
	for (i = -1; i < n; i++) {
		if (i == cpu)
			continue;
		c = i < 0 ? cpu : i;
		reads[count++] = PREFERRED_DSQ(c);
		if (c == uncertain) {
			if (!last) {
				expected = PREFERRED_DSQ(c);
				expected_key = VTIME_UNSURE;
				break;
			}
			reads[count++] = PREFERRED_DSQ(c);
			continue;
		}
		if (keys[c] && (!expected_key || keys[c] < expected_key ||
		    (keys[c] == expected_key && ages[c] < expected_age))) {
			expected = PREFERRED_DSQ(c);
			expected_key = keys[c];
			expected_age = ages[c];
		}
	}
	if (last && uncertain >= 0 && !expected_key) {
		expected = CPU_DSQ(cpu);
		expected_key = VTIME_UNSURE;
	}

	host_log_heads = true;
	u64 picked = earliest_queue(cpu, 0, 0, last);

	if (host_head_count != count ||
	    memcmp(host_heads, reads, sizeof(*reads) * count)) {
		fprintf(stderr, "read order: width=%d cpu=%d mask=%u unsure=%d last=%d mode=%d\n",
			n, cpu, occupied, uncertain, last, mode);
		exit(48);
	}
	CHECK(picked == expected);
	if (picked != SCX_DSQ_INVALID) {
		CHECK(host_found.raw == expected_key);
		CHECK(host_found.cmp == expected_key);
	}
	CHECK(host_cs[cpu].z[shift_index(LIST_ALL)] == 0);
}

int main(void)
{
	const int widths[] = {1, 2, 3, 4, 5, 8, 16};
	unsigned cases = 0;

	for (unsigned w = 0; w < sizeof(widths) / sizeof(widths[0]); w++) {
		int n = widths[w];
		unsigned all = (1U << n) - 1, masks = n == 4 ? all + 1 : 3;

		for (int cpu = 0; cpu < n; cpu++)
			for (unsigned i = 0; i < masks; i++)
				for (int uncertain = -1; uncertain < n; uncertain++) {
					unsigned occupied = n == 4 ? i : i == 2 ? 1U << cpu : i * all;

					if (uncertain >= 0 && !(occupied & (1U << uncertain)))
						continue;
					for (int last = 0; last <= 1; last++)
						for (int mode = 0; mode < 3; mode++) {
							simulate(n, cpu, occupied, uncertain, last, mode);
							cases++;
						}
				}
	}
	printf("checked %u preferred queue walks\n", cases);
	return 0;
}
