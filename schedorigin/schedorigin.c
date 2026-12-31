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

struct queue_results {
	u64 empty;
	u64 present;
	u64 error;
};

struct origin_cpu {
	struct origin_stats path[ORIGIN_PATHS];
	struct queue_results queues[ORIGIN_PATHS - ORIGIN_PEEK_CPU];
};

static DEFINE_PER_CPU(struct origin_cpu, origin_cpus);

static const char *const path_names[] = {
	[ORIGIN_SELECT] = "wake_select",
	[ORIGIN_WAKE_MOVE] = "wake_move",
	[ORIGIN_KFUNC] = "dsq_kfunc",
	[ORIGIN_DSQ] = "remote_dsq",
	[ORIGIN_CONSUME] = "remote_consume",
	[ORIGIN_LOCAL] = "remote_local",
	[ORIGIN_ENQUEUE_WAKE] = "enqueue_wake",
	[ORIGIN_ENQUEUE_OTHER] = "enqueue_other",
	[ORIGIN_DISPATCH] = "dispatch",
	[ORIGIN_RUNNING] = "running",
	[ORIGIN_STOPPING] = "stopping",
	[ORIGIN_KICK_WORK] = "kick_work",
	[ORIGIN_PEEK_CPU] = "peek_cpu",
	[ORIGIN_PEEK_PREFERRED] = "peek_preferred",
	[ORIGIN_PEEK_LIST] = "peek_list",
	[ORIGIN_PEEK_OTHER] = "peek_other",
	[ORIGIN_COUNT_CPU] = "count_cpu",
	[ORIGIN_COUNT_PREFERRED] = "count_preferred",
	[ORIGIN_COUNT_LIST] = "count_list",
	[ORIGIN_COUNT_OTHER] = "count_other",
	[ORIGIN_ITER_OPEN] = "iter_open",
	[ORIGIN_ITER_NEXT] = "iter_next",
	[ORIGIN_ITER_CLOSE] = "iter_close",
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

void origin_finish_sample(enum origin_path path, struct origin_stamp stamp)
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
		return;
	}
	stats->accepted++;
	stats->wall_ns += wall;
	stats->steal_ns += steal;
	stats->active_ns += wall - steal;
}

static void origin_copy_cpu(void *snapshots)
{
	struct origin_cpu *copy = snapshots;
	int cpu = raw_smp_processor_id();

	copy[cpu] = per_cpu(origin_cpus, cpu);
}

void origin_finish_queue(enum origin_path path, struct origin_stamp stamp, int result)
{
	struct queue_results *results;

	if (stamp.emitter < 0)
		return;
	if (unlikely(!irqs_disabled() || in_nmi() || stamp.emitter != raw_smp_processor_id())) {
		atomic64_inc(&escaped);
		return;
	}
	origin_end(path, stamp);
	results = &per_cpu(origin_cpus, stamp.emitter).queues[path - ORIGIN_PEEK_CPU];
	if (result < 0)
		results->error++;
	else if (result)
		results->present++;
	else
		results->empty++;
}

static int origin_show(struct seq_file *file, void *unused)
{
	struct origin_cpu *snapshots;
	int cpu, path;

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

			seq_printf(file, "%s %d %s %llu %llu %llu %llu %llu "
				   "%llu %llu %llu %llu %llu\n",
				   path < ORIGIN_ENQUEUE_WAKE ? "CPU" :
				   path < ORIGIN_PEEK_CPU ? "OP" : "DSQ", cpu, path_names[path],
				   p->calls, p->unsafe, p->selected, p->accepted,
				   p->rejected, p->wall_ns, p->steal_ns, p->active_ns,
				   p->calibration, p->calibration_ns);
			if (path >= ORIGIN_PEEK_CPU) {
				const struct queue_results *r = &snapshots[cpu].queues[path - ORIGIN_PEEK_CPU];

				seq_printf(file, "DSQ-RESULT %d %s %llu %llu %llu\n",
					   cpu, path_names[path], r->empty, r->present, r->error);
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
