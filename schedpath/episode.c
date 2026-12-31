// SPDX-License-Identifier: GPL-2.0-only
#include <linux/cgroup.h>
#include <linux/cpu.h>
#include <linux/debugfs.h>
#include <linux/percpu.h>
#include <linux/rcupdate.h>
#include <linux/seq_file.h>
#include <linux/slab.h>
#include <linux/smp.h>

#include "sched.h"
#include "schedorigin.h"
#include "schedpath.h"

u32 schedpath_epoch;
u64 schedpath_cgroup;

struct episode_cpu {
	u64 eligible, sampled, sampled_changed, superseded, classified_changed;
	u64 outcomes[EP_OUTCOMES];
	u32 cadence_epoch;
	u32 countdown;
};

static DEFINE_PER_CPU(struct episode_cpu, episode_cpus);

static bool active(const struct task_struct *p)
{
	return p->schedpath_epoch && p->schedpath_epoch == READ_ONCE(schedpath_epoch);
}

static bool in_cohort(struct task_struct *p)
{
	u64 id;

	rcu_read_lock();
	id = cgroup_id(task_dfl_cgroup(p));
	rcu_read_unlock();
	return id == READ_ONCE(schedpath_cgroup);
}

/* A detached task under p->pi_lock. Publish before ttwu_queue(). */
void schedpath_wake(struct task_struct *p, int old, int target)
{
	u32 epoch = READ_ONCE(schedpath_epoch);
	u32 period = READ_ONCE(schedorigin_period);
	struct episode_cpu *s;

	if (!period || !epoch || !in_cohort(p))
		return;
	s = this_cpu_ptr(&episode_cpus);
	s->eligible++;
	if (p->schedpath_epoch == epoch) {
		s->superseded++;
		p->schedpath_epoch = 0;
	}
	if (s->cadence_epoch != epoch) {
		s->cadence_epoch = epoch;
		s->countdown = 0;
	}
	if (s->countdown) {
		s->countdown--;
		return;
	}
	s->countdown = period - 1;
	s->sampled++;
	s->sampled_changed += old != target;
	p->schedpath_old_cpu = old;
	p->schedpath_wake_cpu = target;
	p->schedpath_last_cpu = target;
	p->schedpath_moves = 0;
	p->schedpath_remote = 0;
	p->schedpath_broken = target != task_cpu(p);
	p->schedpath_epoch = epoch;
}

/* The existing set_task_cpu() caller serializes ownership of the task. */
void schedpath_assign(struct task_struct *p, int old, int dest)
{
	if (!active(p))
		return;
	if (p->schedpath_last_cpu != old || p->schedpath_moves == U32_MAX)
		p->schedpath_broken = true;
	else
		p->schedpath_moves++;
	p->schedpath_last_cpu = dest;
}

/* After the matching set_task_cpu(), before releasing the source rq. */
void schedpath_remote(struct task_struct *p)
{
	if (active(p) && !p->schedpath_broken)
		p->schedpath_remote++;
}

/* The destination rq is held through the committed switch. */
void schedpath_switch(struct task_struct *p, int cpu)
{
	enum episode_outcome result;
	struct episode_cpu *s;

	if (!active(p))
		return;
	if (p->schedpath_broken || task_cpu(p) != cpu)
		result = EP_BROKEN;
	else if (!in_cohort(p))
		result = EP_OTHER;
	else
		result = episode_classify(p->schedpath_old_cpu, p->schedpath_wake_cpu,
					  p->schedpath_last_cpu, cpu,
					  p->schedpath_moves, p->schedpath_remote);
	s = this_cpu_ptr(&episode_cpus);
	s->outcomes[result]++;
	if (result < EP_OTHER)
		s->classified_changed += p->schedpath_old_cpu != p->schedpath_wake_cpu;
	p->schedpath_epoch = 0;
}

static void copy_episode_cpu(void *data)
{
	struct episode_cpu *dst = data;
	int cpu = raw_smp_processor_id();

	dst[cpu] = *this_cpu_ptr(&episode_cpus);
}

static int episodes_show(struct seq_file *file, void *unused)
{
	struct episode_cpu *dst;
	int cpu, i;

	(void)unused;
	if (READ_ONCE(schedorigin_period))
		return -EBUSY;
	dst = kcalloc(nr_cpu_ids, sizeof(*dst), GFP_KERNEL);
	if (!dst)
		return -ENOMEM;
	cpus_read_lock();
	on_each_cpu(copy_episode_cpu, dst, 1);
	seq_printf(file, "IDENT %u %llu\n", READ_ONCE(schedpath_epoch),
		   READ_ONCE(schedpath_cgroup));
	for_each_online_cpu(cpu) {
		const struct episode_cpu *s = &dst[cpu];

		seq_printf(file, "CPU %d %llu %llu %llu %llu %llu", cpu,
			   s->eligible, s->sampled, s->sampled_changed,
			   s->superseded, s->classified_changed);
		for (i = 0; i < EP_OUTCOMES; i++)
			seq_printf(file, " %llu", s->outcomes[i]);
		seq_putc(file, '\n');
	}
	cpus_read_unlock();
	kfree(dst);
	return 0;
}
DEFINE_SHOW_ATTRIBUTE(episodes);

void schedpath_init(struct dentry *dir)
{
	debugfs_create_u32("epoch", 0600, dir, &schedpath_epoch);
	debugfs_create_u64("cohort", 0600, dir, &schedpath_cgroup);
	debugfs_create_file("episodes", 0400, dir, NULL, &episodes_fops);
}
