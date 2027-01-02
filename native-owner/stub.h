/* SPDX-License-Identifier: GPL-2.0-only */
/* Emulate consume without a key bound. Never repair an invalid fast call. */
static unsigned consumed;
static bool replace_at_peek;
static struct task_struct *trial_peek(u64 dsq)
{
	if (replace_at_peek) {
		replace_at_peek = false;
		dsq_remove(dsq_head(dsq));
	}
	return scx_bpf_dsq_peek(dsq);
}
#define scx_bpf_dsq_peek(id) trial_peek(id)
static bool scx_bpf_dsq_move_to_local(u64 dsq, u64 flags)
{
	struct task_struct *p = dsq_head(dsq);

	consumed++;
	CHECK(!flags && p);
	return host_take(p, SCX_DSQ_LOCAL_ON | host_this);
}
