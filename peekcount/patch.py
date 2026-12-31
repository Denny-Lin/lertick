# SPDX-License-Identifier: GPL-2.0-only
"""Add one experiment-only kfunc to the disposable Linux v7.0 image."""
from pathlib import Path


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"unexpected v7.0 anchor: {old!r}")
    return text.replace(old, new, 1)


path = Path("linux-lab/kernel/sched/ext.c")
text = path.read_text()
anchor = "__bpf_kfunc_end_defs();\n\nstatic s32 __bstr_format"
helper = """/*
 * Experiment with one lookup for the peek-then-count sequence on F's
 * immutable, scheduler-owned DSQs. A miss keeps the original count
 * validation and does not promise that a following iterator will be empty.
 */
__bpf_kfunc struct task_struct *scx_bpf_lab_peek_count(u64 dsq_id, s32 *count)
{
	struct scx_sched *sch;
	struct scx_dispatch_q *dsq;
	struct task_struct *p;

	sch = rcu_dereference(scx_root);
	if (unlikely(!sch)) {
		*count = -ENODEV;
		return NULL;
	}
	if (unlikely(dsq_id & SCX_DSQ_FLAG_BUILTIN)) {
		scx_error(sch, "peek disallowed on builtin DSQ 0x%llx", dsq_id);
		*count = -EINVAL;
		return NULL;
	}
	dsq = find_user_dsq(sch, dsq_id);
	if (unlikely(!dsq)) {
		scx_error(sch, "peek on non-existent DSQ 0x%llx", dsq_id);
		*count = -ENOENT;
		return NULL;
	}
	p = rcu_dereference(dsq->first_task);
	if (!p) {
		/* The absence check must precede the independent count read. */
		smp_rmb();
		*count = READ_ONCE(dsq->nr);
	}
	return p;
}

"""
text = replace(text, anchor, helper + anchor)
signature = "BTF_ID_FLAGS(func, scx_bpf_dsq_peek, KF_RCU_PROTECTED | KF_RET_NULL)"
text = replace(text, signature, signature +
               "\nBTF_ID_FLAGS(func, scx_bpf_lab_peek_count, KF_RCU_PROTECTED | KF_RET_NULL)")
path.write_text(text)
