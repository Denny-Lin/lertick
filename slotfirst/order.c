/* SPDX-License-Identifier: GPL-2.0 */
#define LOG_LIST_PROBES
#define main scripted_cases
#include "cw-check.c"
#undef main

enum { CK_SLOT_VALUE = 30, CK_SLOT_ORDER, CK_SLOT_FENCE, CK_SLOT_VISIBLE };

static void expect_find(struct task_struct *p, u32 claim, u32 expected,
			const u32 *probes, u32 probe_count, u32 fences)
{
	u32 before = host_rb;
	u32 id;

	host_slot_count = 0;
	host_log_slot_probes = true;
	id = list_find(p, claim);
	host_log_slot_probes = false;

	CHECK_ID(CK_SLOT_VALUE, id == expected);
	CHECK_ID(CK_SLOT_ORDER, host_slot_count == probe_count);
	CHECK_ID(CK_SLOT_ORDER, !memcmp(probes, host_slot_probes,
				       probe_count * sizeof(*probes)));
	CHECK_ID(CK_SLOT_FENCE, host_rb - before == fences);
}

static void expect_visible(u32 list, u64 mask)
{
	u64 bit = 1ULL << (list % 64);
	u32 cpu;

	for (cpu = 0; cpu < host_n; cpu++)
		CHECK_ID(CK_SLOT_VISIBLE,
			 !!(host_cs[cpu].visible[list / 64] & bit) ==
			 !!(mask & (1ULL << cpu)));
}

int main(void)
{
	const u32 probes[] = { 254, 1, 2 };
	const u64 masks[] = { 0xfe, 0x1fe, 0x2fe };
	struct task_struct first = { .mask.bits = { masks[0] } };
	struct task_struct second = { .mask.bits = { masks[1] } };
	struct task_struct third = { .mask.bits = { masks[2] } };
	struct bpf_cpumask *published;
	u32 i;

	reset(10);
	first.cpus_ptr = &first.mask;
	second.cpus_ptr = &second.mask;
	third.cpus_ptr = &third.mask;
	expect_find(NULL, 1, 0, probes, 0, 0);
	expect_find(&first, 0, 0, probes, 1, 0);
	expect_find(&first, 1, 254, probes, 1, 0);
	expect_find(&first, 0, 254, probes, 1, 1);
	expect_find(&second, 0, 0, probes, 2, 1);
	expect_find(&second, 1, 1, probes, 2, 1);
	expect_find(&third, 0, 0, probes, 3, 2);
	expect_find(&third, 1, 2, probes, 3, 2);
	expect_find(&third, 0, 2, probes, 3, 3);

	/* Inject unavailable states while keeping the later match visible. */
	published = host_slots[254].mask;
	host_slots[254].state = SLOT_CLAIMED;
	expect_find(&third, 1, 0, probes, 1, 0);
	host_slots[254].state = SLOT_LIVE;
	host_slots[254].mask = NULL;
	expect_find(&third, 1, 0, probes, 1, 1);
	host_slots[254].mask = published;
	expect_find(&third, 0, 2, probes, 3, 3);

	for (i = 0; i < 3; i++)
		expect_visible(probes[i], masks[i]);
	puts("slot probes, publication and wraparound agree");
	return 0;
}
