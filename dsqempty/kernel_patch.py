# SPDX-License-Identifier: GPL-2.0-only
"""Add a closed-group empty check to the disposable v7.0 kernel."""
from pathlib import Path


def replace(text, anchor, replacement):
    if text.count(anchor) != 1:
        raise ValueError(f"unexpected v7.0 anchor: {anchor!r}")
    return text.replace(anchor, replacement, 1)


def patch_dispatch_queue(text):
    anchor = "\tstruct rcu_head\t\trcu;\n};\n\n/* scx_entity.flags */"
    return replace(text, anchor, anchor.replace("\n};", "\n\tatomic_t\t\t*lab_nonempty; /* under lock */\n};"))


def patch_sched(text):
    anchor = "\tstruct rcu_work\t\trcu_work;\n};\n\nenum scx_wake_flags"
    tail = """
	/* Optional queue group, configured by ops.init() once per instance. */
	struct task_struct	*lab_init_task;
	u64			lab_group_first;
	u32			lab_group_count;
	bool			lab_group_ready;
	struct {
		atomic_t nonempty;
	} ____cacheline_aligned_in_smp lab_group;
"""
    return replace(text, anchor, anchor.replace("\n};", "\n" + tail + "};"))


PUBLISH = """
static void lab_group_enqueue(struct scx_dispatch_q *dsq)
{
	/* Complete the increment before publishing the first queued task. */
	if (dsq->lab_nonempty && !dsq->nr)
		atomic_inc_return(dsq->lab_nonempty);
}

static void lab_group_dequeue(struct scx_dispatch_q *dsq)
{
	/* Retire the last member after both nr and the peek head are clear. */
	if (dsq->lab_nonempty && !dsq->nr)
		atomic_dec_return(dsq->lab_nonempty);
}

"""


REGISTER = """
/* Bind the exact existing DSQ instances before the first task can use them. */
__bpf_kfunc s32 scx_bpf_lab_group_register(u64 first, u32 count)
{
	struct scx_dispatch_q *dsq;
	struct scx_sched *sch;
	unsigned long flags;
	s32 ret = -EINVAL;
	u32 offset;

	rcu_read_lock();
	sch = rcu_dereference(scx_root);
	if (!sch || READ_ONCE(sch->lab_init_task) != current)
		goto out;
	if (!count || count != nr_cpu_ids || count > 64 ||
	    first >= SCX_DSQ_FLAG_BUILTIN ||
	    count > SCX_DSQ_FLAG_BUILTIN - first || sch->lab_group_count)
		goto out;

	for (offset = 0; offset < count; offset++) {
		dsq = find_user_dsq(sch, first + offset);
		if (!dsq)
			break;
		raw_spin_lock_irqsave(&dsq->lock, flags);
		if (dsq->id != first + offset || dsq->lab_nonempty || dsq->nr) {
			raw_spin_unlock_irqrestore(&dsq->lock, flags);
			break;
		}
		dsq->lab_nonempty = &sch->lab_group.nonempty;
		raw_spin_unlock_irqrestore(&dsq->lock, flags);
	}
	if (offset != count) {
		/* A partial group is never used. Failed init reclaims its DSQs. */
		scx_error(sch, "incomplete lab queue group at slot %u", offset);
		goto out;
	}
	sch->lab_group_first = first;
	sch->lab_group_count = count;
	ret = 0;
out:
	rcu_read_unlock();
	return ret;
}

"""


EMPTY = """
/* False also means the range was not registered by this instance. */
__bpf_kfunc bool scx_bpf_lab_group_empty(u64 first, u32 count)
{
	struct scx_sched *sch = rcu_dereference(scx_root);

	return sch && smp_load_acquire(&sch->lab_group_ready) &&
		first == sch->lab_group_first && count == sch->lab_group_count &&
		!atomic_read_acquire(&sch->lab_group.nonempty);
}

"""


def patch_core(text):
    anchor = "static void dispatch_enqueue(struct scx_sched *sch, struct scx_dispatch_q *dsq,\n"
    text = replace(text, anchor, PUBLISH.lstrip("\n") + anchor)
    anchor = "\tif (enq_flags & SCX_ENQ_DSQ_PRIQ) {\n\t\tstruct rb_node *rbp;"
    text = replace(text, anchor, "\tlab_group_enqueue(dsq);\n\n" + anchor)
    anchor = "\t\trcu_assign_pointer(dsq->first_task, first_task);\n\t}\n}\n\nstatic void dispatch_dequeue"
    text = replace(text, anchor, anchor.replace("\n}\n\nstatic", "\n\tlab_group_dequeue(dsq);\n}\n\nstatic"))
    anchor = "static void destroy_dsq(struct scx_sched *sch, u64 dsq_id)\n"
    text = replace(text, anchor, anchor.replace("dsq_id)", "dsq_id, bool teardown)"))
    anchor = "\traw_spin_lock_irqsave(&dsq->lock, flags);\n\n\tif (dsq->nr) {"
    text = replace(text, anchor, """
	raw_spin_lock_irqsave(&dsq->lock, flags);

	if (dsq->lab_nonempty && !teardown) {
		scx_error(sch, "attempting to destroy watched dsq 0x%016llx", dsq->id);
		goto out_unlock_dsq;
	}
	if (dsq->nr) {""".lstrip("\n"))
    text = replace(text, "destroy_dsq(sch, dsq->id);", "destroy_dsq(sch, dsq->id, true);")
    text = replace(text, "destroy_dsq(sch, dsq_id);", "destroy_dsq(sch, dsq_id, false);")
    anchor = "\t\tret = SCX_CALL_OP_RET(sch, SCX_KF_UNLOCKED, init, NULL);\n"
    text = replace(text, anchor, "\t\tWRITE_ONCE(sch->lab_init_task, current);\n" + anchor +
                   "\t\tWRITE_ONCE(sch->lab_init_task, NULL);\n")
    anchor = "\t\tsch->exit_info->flags |= SCX_EFLAG_INITIALIZED;\n"
    text = replace(text, anchor, "\t\tif (sch->lab_group_count)\n"
                   "\t\t\tsmp_store_release(&sch->lab_group_ready, true);\n" + anchor)
    anchor = "__bpf_kfunc_end_defs();\n\nBTF_KFUNCS_START(scx_kfunc_ids_unlocked)"
    text = replace(text, anchor, REGISTER.lstrip("\n") + anchor)
    anchor = "BTF_ID_FLAGS(func, scx_bpf_create_dsq, KF_SLEEPABLE)"
    text = replace(text, anchor, anchor +
                   "\nBTF_ID_FLAGS(func, scx_bpf_lab_group_register, KF_SLEEPABLE)")
    anchor = "__bpf_kfunc_end_defs();\n\nstatic s32 __bstr_format"
    text = replace(text, anchor, EMPTY.lstrip("\n") + anchor)
    anchor = "BTF_ID_FLAGS(func, scx_bpf_dsq_peek, KF_RCU_PROTECTED | KF_RET_NULL)"
    return replace(text, anchor, anchor +
                   "\nBTF_ID_FLAGS(func, scx_bpf_lab_group_empty, KF_RCU_PROTECTED)")


def main():
    tree = Path("linux-lab")
    edits = {
        "include/linux/sched/ext.h": patch_dispatch_queue,
        "kernel/sched/ext_internal.h": patch_sched,
        "kernel/sched/ext.c": patch_core,
    }
    updated = {tree / name: patch((tree / name).read_text()) for name, patch in edits.items()}
    for path, source in updated.items():
        path.write_text(source)


if __name__ == "__main__":
    main()
