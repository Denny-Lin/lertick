// SPDX-License-Identifier: GPL-2.0-only
#define main replay_original
#include "cw-check.c"
#undef main

int main(void)
{
	const u64 possible = (1ULL << 7) | (1ULL << 2) | 1;
	const u64 partial = (1ULL << 7) | 1;
	struct task_struct *full, *member, *wrong;
	u32 list;

	reset(8);
	host_possible.bits[0] = possible;
	host_online = host_possible;
	nr_possible = 3;
	full = make(0, possible, 7, 100);
	member = make(1, partial, 7, 100);
	wrong = make(2, possible ^ (1ULL << 2) ^ (1ULL << 3), 0, 100);
	host_this = 7;
	select_mode = LERTICK_SELECT_CURRENT;
	CHECK_ID(31, lertick_select_cpu(full, 0, SCX_WAKE_TTWU) == 7);
	CHECK_ID(32, lertick_select_cpu(wrong, 0, SCX_WAKE_TTWU) == 0);

	list = list_find(member, true);
	CHECK_ID(33, list && list_has(&host_cs[7], list, 7));
	host_cs[7].h = T0 + 30 * Q;
	CHECK_ID(34, list_progress(list) == host_cs[7].h);

	lertick_enqueue(full, SCX_ENQ_WAKEUP);
	CHECK_ID(35, full->dsq == PREFERRED_DSQ(7));
	CHECK_ID(36, earliest_queue(0, 0, 0, false) == PREFERRED_DSQ(7));
	host_online.bits[0] = 1ULL << 7;
	CHECK_ID(37, serve_cpu(member, 0) == 7);
	puts("sparse IDs and changed online mask agree");
	return 0;
}
