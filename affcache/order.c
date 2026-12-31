// SPDX-License-Identifier: GPL-2.0-only
#define LOG_AFFINITY_CACHE 1
#define LOG_LIST_PROBES 1
#define main replay_original
#include "cw-check.c"
#undef main

enum { CK_CACHE_HIT = 50, CK_CACHE_RAW, CK_CACHE_WIDE, CK_CACHE_FALLBACK, CK_CACHE_ENQUEUE };

static u32 lookup(struct task_struct *p, bool claim, bool *alone)
{
	host_slot_count = 0;
	host_log_slot_probes = true;
#ifdef REPLAY_AFFCACHE
	u32 id = list_of(p, p->cpu, task_ctx(p), claim, alone);
#else
	u32 id = list_of(p, p->cpu, claim, alone);
#endif
	host_log_slot_probes = false;
	return id;
}

static unsigned int fast_probes(void)
{
#ifdef REPLAY_AFFCACHE
	return 0;
#else
	return 1;
#endif
}

static void mask_shapes(void)
{
	struct task_struct *p;
	bool alone;
	u32 id;

	reset(4);
	host_compare_bits = 4;
	p = make(0, 3, 0, 100);
	id = lookup(p, true, &alone);
	CHECK_ID(CK_CACHE_HIT, id == 3 && !alone && host_slot_count == fast_probes());

	/* Equal to mask 3 under the narrow kernel bitmap comparison.
	 * The raw byte still starts a different slot search in F. */
	p->mask.bits[0] = 19;
	id = lookup(p, true, &alone);
	CHECK_ID(CK_CACHE_RAW, id == 19 && !alone && host_slot_probes[0] == 19);
	id = lookup(p, true, &alone);
	CHECK_ID(CK_CACHE_HIT, id == 19 && !alone && host_slot_count == fast_probes());
	p->mask.bits[0] = 3;
	CHECK_ID(CK_CACHE_RAW, lookup(p, true, &alone) == 3 && !alone);

	host_slot_count = 0;
	host_log_slot_probes = true;
	lertick_enqueue(p, SCX_ENQ_WAKEUP);
	host_log_slot_probes = false;
	CHECK_ID(CK_CACHE_ENQUEUE, host_slot_count == fast_probes());
	CHECK_ID(CK_CACHE_RAW, p->dsq == LIST_DSQ(3));
	dsq_remove(p);
	p->mask.bits[0] = 5;
	host_slot_count = 0;
	host_log_slot_probes = true;
	lertick_enqueue(p, SCX_ENQ_WAKEUP);
	host_log_slot_probes = false;
	CHECK_ID(CK_CACHE_ENQUEUE, host_slot_count == 1 && host_slot_probes[0] == 5);
	CHECK_ID(CK_CACHE_RAW, p->dsq == LIST_DSQ(5) && p->ctx.list == 5);
	dsq_remove(p);

	p->mask.bits[0] = 1;
	p->nr_cpus_allowed = 1;
	CHECK_ID(CK_CACHE_FALLBACK, lookup(p, true, &alone) == LIST_ONE && !alone);
	p->mask.bits[0] = 5;
	p->nr_cpus_allowed = 2;
	p->migration_disabled = true;
	CHECK_ID(CK_CACHE_FALLBACK, lookup(p, true, &alone) == LIST_ONE && !alone);
	p->migration_disabled = false;
	p->no_ctx = true;
	CHECK_ID(CK_CACHE_FALLBACK, lookup(p, true, &alone) == 5 && !alone && host_slot_count == 1);
}

static void wide_masks(void)
{
	struct task_struct *p;
	bool alone;
	u32 id;

	reset(64);
	p = make(0, (1ULL << 63) | 3, 0, 100);
	CHECK_ID(CK_CACHE_HIT, lookup(p, true, &alone) == 3 && !alone && host_slot_count == fast_probes());
	p->mask.bits[0] = (1ULL << 62) | 3;
	id = lookup(p, true, &alone);
	CHECK_ID(CK_CACHE_RAW, id == 4 && !alone && host_slot_count == 2);

	reset(65);
	p = make(0, 3, 0, 100);
	p->mask.bits[1] = 1;
	p->nr_cpus_allowed = 3;
	CHECK_ID(CK_CACHE_WIDE, lookup(p, true, &alone) == 4 && !alone && host_slot_count == 2);

	reset(32);
#ifdef REPLAY_AFFCACHE
	host_mask_word_bytes = 4;
	cache_list_masks = cacheable_list_masks(32);
#endif
	p = make(0, 3, 0, 100);
	CHECK_ID(CK_CACHE_FALLBACK, lookup(p, true, &alone) == 3 && !alone && host_slot_count == 1);
}

static void visibility(void)
{
	struct task_struct *p;
	bool alone;

	reset(8);
	p = make(0, 3, 0, 100);
	p->mask.bits[0] = 5;
	host_slots[5].state = SLOT_CLAIMED;
	CHECK_ID(CK_CACHE_FALLBACK, lookup(p, true, &alone) == LIST_ONE && alone && host_slot_count == 1);
	host_slots[5].state = SLOT_FREE;
	CHECK_ID(CK_CACHE_FALLBACK, lookup(p, false, &alone) == LIST_ONE && alone && host_slot_count == 1);
	CHECK_ID(CK_CACHE_FALLBACK, lookup(p, true, &alone) == 5 && !alone && host_slot_count == 1);
	CHECK_ID(CK_CACHE_HIT, lookup(p, true, &alone) == 5 && !alone && host_slot_count == fast_probes());

	/* Possible IDs 0 and 7, including a mask with an impossible ID. */
	host_possible.bits[0] = 129;
	nr_possible = 2;
	p->mask.bits[0] = 129;
	CHECK_ID(CK_CACHE_FALLBACK, lookup(p, true, &alone) == LIST_ALL && !alone && host_slot_count == 0);
	p->mask.bits[0] = 5;
	CHECK_ID(CK_CACHE_HIT, lookup(p, true, &alone) == 5 && !alone && host_slot_count == fast_probes());
}

int main(void)
{
	mask_shapes();
	wide_masks();
	visibility();
	puts("affinity memo lookup and fallback cases passed");
	return 0;
}
