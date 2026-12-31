/* SPDX-License-Identifier: GPL-2.0 */
/* Direct test of the preferred queue walk with independent scripted reads. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

typedef uint32_t u32;
typedef int32_t s32;
typedef uint64_t u64;
#include "../loopwalk/host.h"
#undef __always_inline
#define __always_inline inline
#define __noinline
#define bpf_for(i, lo, hi) for ((i) = (lo); (i) < (hi); (i)++)
#define SCX_DSQ_INVALID UINT64_MAX
#define VTIME_UNSURE 1ULL
#define PREFERRED_DSQ(cpu) ((2ULL << 32) | (u32)(cpu))
#define time_before(a, b) ((int64_t)((a) - (b)) < 0)
enum { LIMIT = 128 };

static u32 count, limit;
static u64 script[LIMIT + 1], order[LIMIT + 1];
static s32 uncertain, early;

static void check(bool ok, const char *reason)
{
	if (!ok) {
		fprintf(stderr, "%s\n", reason);
		exit(44);
	}
}

static u64 earliest_allowed(u64 dsq, s32 cpu, u64 *at)
{
	u32 i = (u32)dsq;

	check(count < limit && dsq == script[count], "preferred read order");
	order[count++] = dsq;
	check(cpu >= 0 && i < LIMIT, "cpu range");
	if ((s32)i == uncertain)
		return VTIME_UNSURE;
	*at = (s32)i == early ? 9 : 10;
	return 42;
}

static u64 list_shift(u32 list, s32 cpu, u64 first, bool whole)
{
	(void)list;
	(void)cpu;
	(void)first;
	(void)whole;
	return 0;
}

#include "preferred.h"

static void push(u32 cpu)
{
	check(limit < LIMIT + 1, "script overflow");
	script[limit++] = PREFERRED_DSQ(cpu);
}

static void expect(u32 cpu, bool last, bool *stopped)
{
	push(cpu);
	if ((s32)cpu == uncertain) {
		if (last)
			push(cpu);
		else
			*stopped = true;
	}
}

static void one(u32 width, u32 cpu, bool last)
{
	struct scan sc = { .dsq = SCX_DSQ_INVALID, .last = last };
	bool stopped = false;
	u32 win = cpu;

	count = limit = 0;
	expect(cpu, last, &stopped);
	for (u32 j = 0; j < width && !stopped; j++)
		if (j != cpu)
			expect(j, last, &stopped);
	weigh_all(&sc, 0, (s32)cpu, width);
	check(count == limit && order[0] == PREFERRED_DSQ(cpu), "preferred read count");

	if (stopped) {
		check(sc.unsure && sc.raw == VTIME_UNSURE &&
		      sc.dsq == PREFERRED_DSQ(uncertain) && !sc.left_out, "early stop");
		return;
	}
	check(!sc.unsure && sc.left_out == (uncertain >= 0), "last try flags");
	if (width == 1 && uncertain >= 0) {
		check(sc.dsq == SCX_DSQ_INVALID, "no trustworthy head");
		return;
	}
	if ((s32)win == uncertain)
		win = cpu == 0 ? 1 : 0;
	if (early >= 0 && early != uncertain)
		win = (u32)early;
	check(sc.dsq == PREFERRED_DSQ(win) && sc.raw == 42 &&
	      sc.at == ((s32)win == early ? 9 : 10), "tie order");
}

int main(void)
{
	unsigned checked = 0;
	for (u32 n = 1; n <= LIMIT; n++) {
		for (u32 c = 0; c < n; c++) {
			early = uncertain = -1;
			one(n, c, false);
			early = (c + 1) % n;
			one(n, c, false);
			uncertain = early;
			one(n, c, false);
			one(n, c, true);
			uncertain = (s32)c;
			one(n, c, false);
			one(n, c, true);
			checked += 6;
		}
	}
	printf("%u preferred scan cases\n", checked);
	return 0;
}
