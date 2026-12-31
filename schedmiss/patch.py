# SPDX-License-Identifier: GPL-2.0-only
"""Record selected move observations without participating in validation."""
import runpy


base = runpy.run_path("schedlock/patch.py")
root, once = base["path"].parent, base["replace_once"]

header = root / "schedorigin.h"
text = once(header.read_text(), "struct origin_lock_trace {", """enum origin_miss {
	MISS_COMPATIBLE, MISS_MEMBERSHIP, MISS_SEQUENCE, MISS_HOLDING, MISS_TASK_RQ,
	MISS_REASONS,
};

struct origin_lock_trace {""")
text = once(text, """	bool sample;
	int emitter;
};""", """	bool sample;
	int emitter;
	bool observe_miss;
	bool miss_seen;
	enum origin_miss before_rq, after_rq, locked;
};""")
header.write_text(text)

stats = root / "schedorigin.c"
text = once(stats.read_text(), "struct origin_cpu {", """struct origin_miss_counts {
	u64 selected, accepted, wall, steal;
};

struct origin_cpu {
	struct origin_miss_counts miss[MISS_REASONS][MISS_REASONS][MISS_REASONS];""")
text = once(text, """	}
}

static void origin_copy_cpu""", """	}
	if (trace->miss_seen) {
		const struct origin_lock_part *p = &trace->parts[WAIT_SOURCE_RQ];
		struct origin_cpu *cpu = this_cpu_ptr(&origin_cpus);
		struct origin_miss_counts *row =
			&cpu->miss[trace->before_rq][trace->after_rq][trace->locked];

		if (unlikely((route != MOVE_REMOTE_FAIL && route != MOVE_REMOTE_SAME &&
			      route != MOVE_REMOTE_TRANSFER) ||
			     ((trace->locked != MISS_COMPATIBLE) != (route == MOVE_REMOTE_FAIL)))) {
			atomic64_inc(&escaped);
			return;
		}
		row->selected++;
		if (p->valid) {
			row->accepted++;
			row->wall += p->wall;
			row->steal += p->steal;
		}
	}
}

static void origin_show_misses(struct seq_file *file, int cpu,
			       const struct origin_cpu *snapshot)
{
	int before, after, final;

	seq_printf(file, "MISS-CPU %d\\n", cpu);
	for (before = 0; before < MISS_REASONS; before++) {
		for (after = 0; after < MISS_REASONS; after++) {
			for (final = 0; final < MISS_REASONS; final++) {
				const struct origin_miss_counts *r =
					&snapshot->miss[before][after][final];

				if (r->selected)
					seq_printf(file, "MISS %d %d %d %d %llu %llu %llu %llu\\n",
						   cpu, before, after, final, r->selected,
						   r->accepted, r->wall, r->steal);
			}
		}
	}
}

static void origin_copy_cpu""")
text = once(text, """	for_each_online_cpu(cpu) {
		for (path""", """	for_each_online_cpu(cpu) {
		origin_show_misses(file, cpu, &snapshots[cpu]);
		for (path""")
text = once(text, "kcalloc(nr_cpu_ids, sizeof(*snapshots), GFP_KERNEL)",
            "kvcalloc(nr_cpu_ids, sizeof(*snapshots), GFP_KERNEL)")
text = once(text, "kfree(snapshots);", "kvfree(snapshots);")
stats.write_text(text)

ext = root / "ext.c"
text = once(ext.read_text(), "static bool scx_dsq_move(", """/*
 * First two observations may race any producer. Never use them to
 * decide whether to move a task or to dereference its observed DSQ.
 */
static __always_inline enum origin_miss
observe_move_validation(struct task_struct *p, struct scx_dispatch_q *dsq,
			struct rq *rq, u32 cutoff)
{
	if (READ_ONCE(p->scx.dsq) != dsq)
		return MISS_MEMBERSHIP;
	if (u32_before(cutoff, READ_ONCE(p->scx.dsq_seq)))
		return MISS_SEQUENCE;
	if (READ_ONCE(p->scx.holding_cpu) >= 0)
		return MISS_HOLDING;
	if (rq != task_rq(p))
		return MISS_TASK_RQ;
	return MISS_COMPATIBLE;
}

static bool scx_dsq_move(""")
text = once(text, """		if (this_rq != src_rq) {
			raw_spin_rq_unlock(this_rq);
			if (locks)
				origin_lock_open(locks, WAIT_SOURCE_RQ);
			raw_spin_rq_lock(src_rq);
			if (locks)
				origin_lock_close(locks, WAIT_SOURCE_RQ);
		}""", """		if (this_rq != src_rq) {
			if (locks && locks->observe_miss) {
				locks->miss_seen = true;
				locks->before_rq = observe_move_validation(p, src_dsq, src_rq,
									   kit->cursor.priv);
			}
			raw_spin_rq_unlock(this_rq);
			if (locks)
				origin_lock_open(locks, WAIT_SOURCE_RQ);
			raw_spin_rq_lock(src_rq);
			if (locks)
				origin_lock_close(locks, WAIT_SOURCE_RQ);
			if (locks && locks->miss_seen)
				locks->after_rq = observe_move_validation(p, src_dsq, src_rq,
									  kit->cursor.priv);
		}""")
validation = """	/*
	 * Did someone else get to it? @p could have already left $src_dsq, got
	 * re-enqueud, or be in the process of being consumed by someone else.
	 */
	if (unlikely(p->scx.dsq != src_dsq ||"""
text = once(text, validation, """	if (locks && locks->miss_seen)
		locks->locked = observe_move_validation(p, src_dsq, src_rq, kit->cursor.priv);

""" + validation)
text = once(text, """			.sample = origin.cpu >= 0,
			.emitter = origin.emitter,""", """			.sample = origin.cpu >= 0,
			.emitter = origin.emitter,
			.observe_miss = origin.selected,""")
ext.write_text(text)
