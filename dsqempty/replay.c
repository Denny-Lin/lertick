/* SPDX-License-Identifier: GPL-2.0-only */
#define main original_main
#include "../replay/cw-check.c"
#undef main

enum {
	CK_EMPTY_WEIGH = 52,
	CK_ACTIVE_HEAD = 53,
	CK_FOLD_ORDER = 54,
};

static void check_empty_prev(void)
{
	const u32 width = 4;
	u64 shift = (80 - KEY_L_SLICES - KEY_D_SLICES) * Q;
	struct scan scan = { .dsq = SCX_DSQ_INVALID, .plist = LIST_ALL,
			     .pk = T0 + 80 * Q, .last = true };

	reset(width);
	host_cs[3].h = T0 + 80 * Q;
	host_log_heads = true;
	host_group_empty = true;
	weigh_all(&scan, LIST_ALL, 0, width);
	CHECK_ID(CK_EMPTY_WEIGH, host_group_calls == 1 && host_head_count == 0);
	CHECK_ID(CK_EMPTY_WEIGH, host_group_first == PREFERRED_DSQ(0));
	CHECK_ID(CK_EMPTY_WEIGH, host_group_width == width);
	CHECK_ID(CK_EMPTY_WEIGH, scan.dsq == SCX_DSQ_INVALID && scan.plist_seen);
	CHECK_ID(CK_EMPTY_WEIGH, !scan.left_out && !scan.unsure);
	CHECK_ID(CK_EMPTY_WEIGH, shift && host_cs[0].z[shift_index(LIST_ALL)] == shift);

	scan.unsure = true;
	weigh_all(&scan, LIST_ALL, 0, width);
	CHECK_ID(CK_EMPTY_WEIGH, host_group_calls == 1 && host_head_count == 0);
}

static void check_active_group(bool last)
{
	const u32 width = 4;
	const u64 lead = T0 + Q;
	struct scan scan = { .dsq = SCX_DSQ_INVALID, .last = last };
	struct task_struct *changed, *remote;
	u64 expected[] = {
		PREFERRED_DSQ(2), PREFERRED_DSQ(0), PREFERRED_DSQ(0),
		PREFERRED_DSQ(1), PREFERRED_DSQ(3),
	};
	size_t reads = last ? 5 : 2;

	reset(width);
	changed = make(0, 15, 0, 100);
	remote = make(1, 15, 3, 100);
	host_insert(changed, PREFERRED_DSQ(0), Q, T0);
	host_insert(remote, PREFERRED_DSQ(3), Q, lead);
	unsure_dsq = PREFERRED_DSQ(0);
	host_log_heads = true;
	weigh_all(&scan, LIST_ALL, 2, width);
	CHECK_ID(CK_ACTIVE_HEAD, host_group_calls == 1);
	if (last) {
		CHECK_ID(CK_ACTIVE_HEAD, scan.dsq == PREFERRED_DSQ(3) && scan.raw == lead);
		CHECK_ID(CK_ACTIVE_HEAD, !scan.unsure && scan.left_out);
	} else {
		CHECK_ID(CK_ACTIVE_HEAD, scan.dsq == PREFERRED_DSQ(0) && scan.unsure);
		CHECK_ID(CK_ACTIVE_HEAD, scan.raw == VTIME_UNSURE && !scan.left_out);
	}
	CHECK_ID(CK_FOLD_ORDER, (size_t)host_head_count == reads);
	CHECK_ID(CK_FOLD_ORDER, !memcmp(host_heads, expected, reads * sizeof(*expected)));
}

int main(void)
{
	check_empty_prev();
	check_active_group(false);
	check_active_group(true);
	puts("group empty weighed once, active group preserves retry and order");
	return 0;
}
