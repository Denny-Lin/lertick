// SPDX-License-Identifier: GPL-2.0-only
#define main replay_original
#include "cw-check.c"
#undef main

#define TIE_KEY (T0 + 2 * Q)
#define JIFFY 700

static struct task_struct *place(u32 index, s32 cpu, u64 mask, u64 key, u64 at)
{
	struct task_struct *p = make(index, mask, cpu, 100);

	host_this = cpu;
	lertick_enqueue(p, 0);
	CHECK(p->dsq == PREFERRED_DSQ(cpu));
	p->scx.dsq_vtime = key;
	p->scx.runnable_at = at;
	return p;
}

static u64 choose(s32 cpu, bool last)
{
	u64 chosen;

	host_this = cpu;
	host_head_count = 0;
	host_log_heads = true;
	chosen = earliest_queue(cpu, 0, 0, last);
	host_log_heads = false;
	return chosen;
}

static void check_order(const u64 *expected, size_t length)
{
	CHECK_ID(31, (size_t)host_head_count == length);
	CHECK_ID(31, !memcmp(host_heads, expected, length * sizeof(*expected)));
}

int main(void)
{
	const u64 normal[] = { CPU_DSQ(1), PREFERRED_DSQ(1), PREFERRED_DSQ(0),
			       PREFERRED_DSQ(2), PREFERRED_DSQ(3) };
	const u64 reread[] = { CPU_DSQ(1), PREFERRED_DSQ(1), PREFERRED_DSQ(0),
			       PREFERRED_DSQ(2), PREFERRED_DSQ(3), PREFERRED_DSQ(3) };
	const u64 bits = 0xf, sparse = (1ULL << 7) | (1ULL << 3) | 1;
	const u64 winner = PREFERRED_DSQ(RING ? 2 : 0);
	struct task_struct *low, *high;
	u64 got;

	reset(4);
	low = place(0, 0, bits, TIE_KEY, JIFFY);
	high = place(1, 2, bits, TIE_KEY, JIFFY);
	got = choose(1, false);
	check_order(normal, sizeof(normal) / sizeof(*normal));
	CHECK_ID(32, got == winner && host_found.raw == TIE_KEY);
	CHECK_ID(33, choose(3, false) == PREFERRED_DSQ(0));
	CHECK_ID(34, !move_found(winner, 1, TIE_KEY - 1) && host_move_calls == 0);
	schedule_cpu(1);
	CHECK_ID(35, curr[1] == (RING ? high : low));
	tick(1ULL << 1);
	sleep_task(curr[1]);
	schedule_cpu(1);
	CHECK_ID(36, curr[1] == (RING ? low : high));

	reset(4);
	place(0, 0, bits, TIE_KEY, JIFFY);
	place(1, 2, bits, TIE_KEY, JIFFY);
	place(2, 3, bits, TIE_KEY, JIFFY);
	CHECK_ID(42, choose(1, false) == winner);

	reset(4);
	place(0, 0, bits, TIE_KEY, JIFFY);
	place(1, 2, bits, TIE_KEY, JIFFY);
	place(2, 1, bits, TIE_KEY, JIFFY);
	CHECK_ID(37, choose(1, false) == PREFERRED_DSQ(1));

	reset(4);
	place(0, 0, bits, TIE_KEY, JIFFY);
	high = place(1, 2, bits, TIE_KEY, JIFFY + 1);
	CHECK_ID(38, choose(1, false) == PREFERRED_DSQ(0));
	high->scx.dsq_vtime = TIE_KEY - 1;
	CHECK_ID(39, choose(1, false) == PREFERRED_DSQ(2));

	reset(4);
	place(0, 0, bits, TIE_KEY, JIFFY);
	place(1, 2, bits, TIE_KEY, JIFFY);
	place(2, 3, bits, TIE_KEY - 1, JIFFY);
	unsure_dsq = PREFERRED_DSQ(3);
	CHECK_ID(40, choose(1, false) == unsure_dsq && host_found.raw == VTIME_UNSURE);
	CHECK_ID(40, choose(1, true) == winner && host_found.raw == TIE_KEY);
	check_order(reread, sizeof(reread) / sizeof(*reread));

	reset(8);
	host_possible.bits[0] = sparse;
	host_online = host_possible;
	nr_possible = 3;
	place(0, 0, sparse, TIE_KEY, JIFFY);
	place(1, 7, sparse, TIE_KEY, JIFFY);
	CHECK_ID(41, choose(3, false) == PREFERRED_DSQ(RING ? 7 : 0));
	puts("remote exact ties, priority, rereads and service checked");
	return 0;
}
