// SPDX-License-Identifier: GPL-2.0-only
#include <linux/cpu.h>
#include <linux/debugfs.h>
#include <linux/interrupt.h>
#include <linux/module.h>
#include <linux/percpu.h>
#include <linux/sched/cputime.h>
#include <linux/seq_file.h>
#include <linux/slab.h>
#include <linux/smp.h>
#include <linux/timekeeping.h>

#include "schedorigin.h"

u32 schedorigin_period;
u32 schedorigin_wake_period;
static atomic64_t escaped;

struct origin_stats {
	u64 calls;
	u64 unsafe;
	u64 selected;
	u64 accepted;
	u64 rejected;
	u64 wall_ns;
	u64 steal_ns;
	u64 active_ns;
	u64 calibration;
	u64 calibration_ns;
	u32 until_sample;
	u32 previous_period;
};

struct origin_cpu {
	struct origin_stats path[ORIGIN_PATHS];
	struct origin_stats moves[MOVE_ROUTES];
	struct origin_stats locks[MOVE_ROUTES][WAIT_LOCKS];
};

static DEFINE_PER_CPU(struct origin_cpu, origin_cpus);

static const char *const path_names[] = {
	[ORIGIN_SELECT] = "wake_select",
	[ORIGIN_WAKE_MOVE] = "wake_move",
	[ORIGIN_KFUNC] = "dsq_kfunc",
	[ORIGIN_DSQ] = "remote_dsq",
	[ORIGIN_CONSUME] = "remote_consume",
	[ORIGIN_LOCAL] = "remote_local",
};

static const char *const move_names[] = {
	[MOVE_REJECT_EARLY] = "reject_early",
	[MOVE_LOCAL_FAIL] = "local_fail",
	[MOVE_REMOTE_FAIL] = "remote_fail",
	[MOVE_EXTERNAL_FAIL] = "external_fail",
	[MOVE_LOCAL_DONE] = "local_done",
	[MOVE_REMOTE_TRANSFER] = "remote_transfer",
	[MOVE_REMOTE_SAME] = "remote_same",
	[MOVE_EXTERNAL_TRANSFER] = "external_transfer",
	[MOVE_EXTERNAL_SAME] = "external_same",
};

static const char *const lock_names[] = {
	[WAIT_SOURCE_RQ] = "source_rq",
	[WAIT_SOURCE_DSQ] = "source_dsq",
	[WAIT_DEST_RQ] = "dest_rq",
	[WAIT_DISPATCH_RQ] = "dispatch_rq",
};

static bool read_edge(int cpu, struct origin_edge *edge)
{
	u64 steal = paravirt_steal_clock(cpu);

	edge->ns = ktime_get_mono_fast_ns();
	edge->steal = paravirt_steal_clock(cpu);
	return steal == edge->steal;
}

static bool elapsed(const struct origin_edge *a, const struct origin_edge *b,
		    u64 *wall, u64 *steal)
{
	if (b->ns < a->ns || b->steal < a->steal)
		return false;

	*wall = b->ns - a->ns;
	*steal = b->steal - a->steal;
	return *steal <= *wall;
}

struct origin_stamp origin_begin_sample(enum origin_path path, u32 period)
{
	struct origin_stamp stamp = { .cpu = -1, .emitter = -1 };
	struct origin_edge left, right;
	struct origin_stats *stats;
	u64 wall, steal;
	int cpu;

	if (unlikely(!irqs_disabled() || in_nmi())) {
		this_cpu_inc(origin_cpus.path[path].unsafe);
		return stamp;
	}
	cpu = raw_smp_processor_id();
	stamp.emitter = cpu;
	stamp.period = period;
	stats = &per_cpu(origin_cpus, cpu).path[path];
	stats->calls++;
	if (stats->previous_period != period) {
		stats->previous_period = period;
		stats->until_sample = 0;
	}
	if (stats->until_sample) {
		stats->until_sample--;
		return stamp;
	}
	stats->until_sample = period - 1;
	stats->selected++;
	stamp.selected = true;
	if (read_edge(cpu, &left) && read_edge(cpu, &right) &&
	    elapsed(&left, &right, &wall, &steal)) {
		stats->calibration++;
		stats->calibration_ns += wall - steal;
	}
	if (!read_edge(cpu, &stamp.start)) {
		stats->rejected++;
		return stamp;
	}
	stamp.cpu = cpu;
	return stamp;
}

static void add_time(struct origin_stats *stats, u64 wall, u64 steal)
{
	stats->accepted++;
	stats->wall_ns += wall;
	stats->steal_ns += steal;
	stats->active_ns += wall - steal;
}

static void finish_sample(enum origin_path path, struct origin_stamp stamp,
			  struct origin_stats *move)
{
	struct origin_stats *stats;
	struct origin_edge end;
	u64 wall, steal;

	if (unlikely(!irqs_disabled() || in_nmi() ||
		     stamp.cpu != raw_smp_processor_id())) {
		atomic64_inc(&escaped);
		return;
	}
	stats = &per_cpu(origin_cpus, stamp.cpu).path[path];
	if (!read_edge(stamp.cpu, &end) ||
	    !elapsed(&stamp.start, &end, &wall, &steal)) {
		stats->rejected++;
		if (move)
			move->rejected++;
		return;
	}
	add_time(stats, wall, steal);
	if (move)
		add_time(move, wall, steal);
}

void origin_finish_sample(enum origin_path path, struct origin_stamp stamp)
{
	finish_sample(path, stamp, NULL);
}

void origin_finish_move(enum origin_route route, struct origin_stamp stamp)
{
	struct origin_stats *move;

	if (unlikely(!irqs_disabled() || in_nmi() ||
		     stamp.emitter != raw_smp_processor_id())) {
		atomic64_inc(&escaped);
		return;
	}
	move = &this_cpu_ptr(&origin_cpus)->moves[route];
	if (stamp.cpu >= 0)
		finish_sample(ORIGIN_KFUNC, stamp, move);
	move->calls++;
	if (!stamp.selected)
		return;
	move->selected++;
	if (stamp.cpu < 0)
		move->rejected++;
}

static bool same_entry_cpu(int cpu)
{
	return irqs_disabled() && !in_nmi() && cpu == raw_smp_processor_id();
}

void origin_lock_open(struct origin_lock_trace *trace, enum origin_lock part)
{
	struct origin_lock_part *slot = &trace->parts[part];

	if (unlikely(slot->seen || !same_entry_cpu(trace->emitter))) {
		atomic64_inc(&escaped);
		return;
	}
	slot->seen = true;
	if (trace->sample)
		slot->opened = read_edge(trace->emitter, &slot->start);
}

void origin_lock_close(struct origin_lock_trace *trace, enum origin_lock part)
{
	struct origin_lock_part *slot = &trace->parts[part];
	struct origin_edge end;

	if (!slot->opened)
		return;
	if (unlikely(!same_entry_cpu(trace->emitter))) {
		atomic64_inc(&escaped);
		return;
	}
	slot->opened = false;
	slot->valid = read_edge(trace->emitter, &end) &&
		      elapsed(&slot->start, &end, &slot->wall, &slot->steal);
}

void origin_finish_locks(enum origin_route route, struct origin_stamp stamp,
			 const struct origin_lock_trace *trace)
{
	struct origin_stats *out;
	int k;

	if (unlikely(!same_entry_cpu(trace->emitter))) {
		atomic64_inc(&escaped);
		return;
	}
	out = this_cpu_ptr(&origin_cpus)->locks[route];
	for (k = 0; k < WAIT_LOCKS; k++) {
		const struct origin_lock_part *p = &trace->parts[k];

		if (!p->seen)
			continue;
		out[k].calls++;
		if (!stamp.selected)
			continue;
		out[k].selected++;
		if (!p->valid)
			out[k].rejected++;
		else
			add_time(&out[k], p->wall, p->steal);
	}
}

static void origin_copy_cpu(void *snapshots)
{
	struct origin_cpu *copy = snapshots;
	int cpu = raw_smp_processor_id();

	copy[cpu] = per_cpu(origin_cpus, cpu);
}

static int origin_show(struct seq_file *file, void *unused)
{
	struct origin_cpu *snapshots;
	int cpu, path, kind, lock;

	(void)unused;
	if (READ_ONCE(schedorigin_period))
		return -EBUSY;
	snapshots = kcalloc(nr_cpu_ids, sizeof(*snapshots), GFP_KERNEL);
	if (!snapshots)
		return -ENOMEM;

	cpus_read_lock();
	/* IRQ-off producers finish before this CPU executes the callback. */
	on_each_cpu(origin_copy_cpu, snapshots, 1);
	seq_printf(file, "CLOCK %d\n", static_key_false(&paravirt_steal_enabled));
	seq_printf(file, "ESCAPED %lld\n", atomic64_read(&escaped));
	for_each_online_cpu(cpu) {
		for (path = 0; path < ORIGIN_PATHS; path++) {
			const struct origin_stats *p = &snapshots[cpu].path[path];

			seq_printf(file, "CPU %d %s %llu %llu %llu %llu %llu "
				   "%llu %llu %llu %llu %llu\n", cpu, path_names[path],
				   p->calls, p->unsafe, p->selected, p->accepted,
				   p->rejected, p->wall_ns, p->steal_ns, p->active_ns,
				   p->calibration, p->calibration_ns);
		}
		for (kind = 0; kind < MOVE_ROUTES; kind++) {
			const struct origin_stats *p = &snapshots[cpu].moves[kind];

			seq_printf(file, "MOVE %d %s %llu %llu %llu %llu %llu %llu %llu\n",
				   cpu, move_names[kind], p->calls, p->selected,
				   p->accepted, p->rejected, p->wall_ns,
				   p->steal_ns, p->active_ns);
			for (lock = 0; lock < WAIT_LOCKS; lock++) {
				p = &snapshots[cpu].locks[kind][lock];
				seq_printf(file, "LOCK %d %s %s %llu %llu %llu %llu "
					   "%llu %llu %llu\n", cpu, move_names[kind],
					   lock_names[lock], p->calls, p->selected,
					   p->accepted, p->rejected, p->wall_ns,
					   p->steal_ns, p->active_ns);
			}
		}
	}
	cpus_read_unlock();
	kfree(snapshots);
	return 0;
}
DEFINE_SHOW_ATTRIBUTE(origin);

static int __init origin_init(void)
{
	struct dentry *dir = debugfs_create_dir("sched_origin", NULL);

	if (IS_ERR(dir))
		return PTR_ERR(dir);
	debugfs_create_u32("period", 0600, dir, &schedorigin_period);
	debugfs_create_u32("wake_period", 0600, dir, &schedorigin_wake_period);
	debugfs_create_file("stats", 0400, dir, NULL, &origin_fops);
	return 0;
}
late_initcall(origin_init);
