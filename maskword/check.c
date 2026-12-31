// SPDX-License-Identifier: GPL-2.0-only
#define COUNT_MASK_TESTS 1
#define main replay_original
#include "cw-check.c"
#undef main

#if !FAST_WORD
#define head_on_cpu bpf_cpumask_test_cpu
#endif

static void expect(u32 cpu, const struct cpumask *mask, bool allowed,
		   bool fallback, int check_id)
{
	host_mask_tests = 0;
	CHECK_ID(check_id, head_on_cpu(cpu, mask) == allowed);
	CHECK_ID(check_id, host_mask_tests == (!FAST_WORD || fallback));
}

int main(void)
{
	struct cpumask mask = {}, singleton = {};
	struct task_struct *p;
	u64 key;

	reset(64);
	set_cpu(0, &mask);
	set_cpu(8, &mask);
	set_cpu(31, &mask);
	set_cpu(32, &mask);
	set_cpu(63, &mask);
	expect(0, &mask, true, false, 31);
	expect(7, &mask, false, false, 31);
	expect(8, &mask, true, false, 31);
	expect(31, &mask, true, false, 32);
	expect(32, &mask, true, false, 32);
	expect(63, &mask, true, false, 32);

	reset(8);
	expect(8, &mask, false, true, 34);
	expect((u32)-1, &mask, false, true, 34);

	reset(64);
	host_mask_word_bytes = 4;
	expect(31, &mask, true, true, 35);
	expect(32, &mask, true, true, 35);
	expect(62, &mask, false, true, 35);
	host_mask_word_bytes = 8;

	reset(96);
	set_cpu(64, &mask);
	set_cpu(95, &mask);
	expect(64, &mask, true, true, 36);
	expect(65, &mask, false, true, 36);
	expect(95, &mask, true, true, 36);
	expect(96, &mask, false, true, 36);

	reset(4);
	p = make(0, 0xf, 3, 100);
	host_this = 3;
	lertick_enqueue(p, 0);
	CHECK(p->dsq == PREFERRED_DSQ(3));
	key = p->scx.dsq_vtime;
	CHECK_ID(37, !move_found(p->dsq, 3, key - 1) && !host_move_calls);
	set_cpu(3, &singleton);
	p->cpus_ptr = &singleton;
	p->migration_disabled = true;
	CHECK_ID(38, !move_found(p->dsq, 1, key) && !host_move_calls);
	p->cpus_ptr = &p->mask;
	CHECK_ID(39, !move_found(p->dsq, 1, key) && !host_move_calls);
	CHECK_ID(40, move_found(p->dsq, 3, key) && host_move_calls == 1);
	puts("mask word, fallback, migration and dispatch bounds checked");
	return 0;
}
