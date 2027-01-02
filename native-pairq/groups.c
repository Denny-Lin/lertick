/* SPDX-License-Identifier: GPL-2.0-only */
#define main original_main
#include "cw-check.c"
#undef main

_Static_assert(STEP == 1 || STEP == 2, "unexpected queue width");

static u64 pref(int cpu)
{
	return PREFERRED_DSQ(cpu - cpu % STEP);
}

static void add(int n, int cpu)
{
	host_insert(make(cpu, (1ULL << n) - 1, cpu, 100),
		    pref(cpu), Q, T0 + Q);
}

/* Make each injected fault fail on its own behavior first. */
static void probes(void)
{
	struct task_struct *p;

	reset(4);
	p = make(0, 15, 1, 100);
	host_this = 1;
	lertick_enqueue(p, 0);
	CHECK_ID(80, p->dsq == pref(1));
	reset(5);
	add(5, 4);
	CHECK_ID(81, earliest_queue(0, 0, 0, false) == pref(4));
	reset(4);
	add(4, 0);
	add(4, 2);
	CHECK_ID(82, earliest_queue(2, 0, 0, false) == pref(2));
	reset(4);
	add(4, 2);
	CHECK_ID(83, earliest_queue(0, 0, 0, false) == pref(2));
}

static void route(int n, int origin, int dispatcher)
{
	struct task_struct *p;
	u64 allowed = (1ULL << n) - 1;

	reset(n);
	p = make(0, allowed, origin, 100);
	host_this = origin;
	lertick_enqueue(p, 0);
	CHECK(p->dsq == (n == 1 ? CPU_DSQ(0) : pref(origin)));
	CHECK(!schedule_cpu(dispatcher) && curr[dispatcher] == p);
	tick(allowed);
	sleep_task(p);
	CHECK(p->runs == 1 && p->served == Q && p->ctx.usage == Q &&
	      !p->ctx.frac && !host_errors);
}

/* All queues full except for the all-unsure singleton case. One
 * uncertain group suffices to check both stopping and the last try. */
static void walk(int n, int cpu, int bad, bool last, bool single)
{
	u64 expected[SIM_CPUS + 3] = { CPU_DSQ(cpu) };
	int first = cpu - cpu % STEP, count = 1;
	u64 choice = SCX_DSQ_INVALID;

	reset(n);
	for (int i = 0; i < n; i += STEP)
		if (!single || i == bad)
			add(n, i);
	if (bad >= 0)
		unsure_dsq = pref(bad);
	for (int i = -STEP; i < n; i += STEP) {
		int j = i < 0 ? first : i;

		if (i == first)
			continue;
		expected[count++] = pref(j);
		if (j == bad) {
			if (!last) {
				choice = pref(j);
				break;
			}
			expected[count++] = pref(j);
		} else if (!single && choice == SCX_DSQ_INVALID) {
			choice = pref(j);
		}
	}
	bool unsure = bad >= 0 && (!last || choice == SCX_DSQ_INVALID);
	if (last && unsure)
		choice = CPU_DSQ(cpu);
	host_log_heads = true;
	CHECK(earliest_queue(cpu, 0, 0, last) == choice);
	CHECK(host_head_count == count);
	CHECK(!memcmp(expected, host_heads, count * sizeof(*expected)));
	CHECK(host_found.raw == (unsure ? VTIME_UNSURE : T0 + Q));
	CHECK(host_found.cmp == host_found.raw);
	CHECK(!host_cs[cpu].z[shift_index(LIST_ALL)] && !host_errors);
}

/* Predict each DSQ's head from the input order and key alone, then
 * rank those heads by key, runnable jiffy, local group and group ID.
 * Equal keys in one queue retain insertion order even across jiffies. */
static void choices(int code, int cpu, bool reverse)
{
	int head[4] = {-1,-1,-1,-1}, key[4] = {}, age[4] = {};
	int best = -1, d[4];

	reset(4);
	for (int i = 0; i < 4; i++, code /= 5)
		d[i] = code % 5;
	for (int i = 0; i < 4; i++) {
		int c = reverse ? 3-i : i, g = c/STEP;
		struct task_struct *p;

		if (!d[c])
			continue;
		key[c] = 1 + (d[c] - 1)/2;
		age[c] = 1 + (d[c] - 1)%2;
		p = make(c, 15, c, 100);
		host_insert(p, pref(c), Q, T0 + Q * key[c]);
		p->scx.runnable_at = age[c];
		if (head[g] < 0 || key[c] < key[head[g]])
			head[g] = c;
	}
	for (int g = 0; g < 4/STEP; g++) {
		int c = head[g];

		if (c < 0)
			continue;
		if (best < 0 || key[c] < key[best] ||
		    (key[c] == key[best] && (age[c] < age[best] ||
		     (age[c] == age[best] && g == cpu/STEP))))
			best = c;
	}
	CHECK(!schedule_cpu(cpu));
	CHECK(curr[cpu] == (best < 0 ? NULL : &tasks[best]));
	CHECK(!host_errors);
}

int main(void)
{
	unsigned routes = 0, walks = 0;

	probes();
	for (int n = 1; n <= SIM_CPUS; n++) {
		for (int c = 0; c < n; c++) {
			for (int i = 0; i < n; i++) {
				route(n, i, c);
				routes++;
			}
			for (int bad = -STEP; bad < n; bad += STEP) {
				for (int last = 0; last < 2; last++) {
					walk(n, c, bad, last, false);
					walks++;
					if (bad >= 0) {
						walk(n, c, bad, last, true);
						walks++;
					}
				}
			}
		}
	}
	for (int c = 0; c < 4; c++)
		for (int code = 0; code < 625; code++) {
			choices(code, c, false);
			choices(code, c, true);
		}
	printf("step %d routes %u walks %u choices 5000\n", STEP, routes, walks);
	return 0;
}
