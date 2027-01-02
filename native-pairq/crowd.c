/* SPDX-License-Identifier: GPL-2.0-only */
#define main original_main
#include "cw-check.c"
#undef main

/* All twelve compete for all four CPUs. Serialize dispatch events at
 * each common slice boundary. No claim about real lock interleavings. */
static void compete(bool mixed, bool reverse)
{
	const int slices = 4200;
	int last[12] = {}, worst = 0;
	u64 total = 0, low = ~0ULL, high = 0;

	reset(4);
	for (int i = 0; i < 12; i++) {
		struct task_struct *p = make(i, 15, i%4, mixed ? (25U << (i%3)) : 100U);

		host_this = i%4;
		lertick_enqueue(p, 0);
		CHECK(p->dsq == PREFERRED_DSQ((i%4)/STEP*STEP));
	}
	for (int k = 1; k <= slices; k++) {
		unsigned seen = 0;

		for (int j = 0; j < 4; j++) {
			int c = reverse ? 3-j : j;
			int id;

			CHECK(!schedule_cpu(c) && curr[c] && curr[c]->on == c);
			id = curr[c]->pid - 1;
			CHECK(id >= 0 && id < 12 && !(seen & (1U << id)));
			seen |= 1U << id;
			if (k - 1 - last[id] > worst)
				worst = k - 1 - last[id];
			last[id] = k;
		}
		tick(15);
	}
	for (int c = 0; c < 4; c++)
		sleep_task(curr[c]);
	for (int i = 0; i < 12; i++) {
		struct task_struct *p = &tasks[i];
		u64 usage = p->served * 100 / p->scx.weight;

		CHECK(last[i] && usage == p->ctx.usage && !p->ctx.frac);
		if (slices - last[i] > worst)
			worst = slices - last[i];
		if (usage < low)
			low = usage;
		if (usage > high)
			high = usage;
		total += p->served;
	}
	CHECK(!host_errors && total == 4ULL * slices * Q);
	CHECK(100 * low >= 95 * high && worst <= 32);
	printf("mixed %d reverse %d low %llu high %llu worst %d\n",
	       mixed, reverse, (unsigned long long)low, (unsigned long long)high, worst);
}

int main(void)
{
	for (int m = 0; m < 2; m++)
		for (int r = 0; r < 2; r++)
			compete(m, r);
	return 0;
}
