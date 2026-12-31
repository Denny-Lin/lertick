/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _SCHED_PATH_EPISODE_H
#define _SCHED_PATH_EPISODE_H

enum episode_outcome {
	EP_STAY, EP_WAKE, EP_DISPATCH, EP_UNDO, EP_REPLACE, EP_MULTI,
	EP_OTHER, EP_BROKEN, EP_OUTCOMES,
};

static inline enum episode_outcome episode_classify(int old, int wake,
						   int last, int running,
						   unsigned int moves,
						   unsigned int remote)
{
	if (last != running || moves < remote || (!moves && wake != last) ||
	    (moves == 1 && wake == last))
		return EP_BROKEN;
	if (moves != remote)
		return EP_OTHER;
	if (remote > 1)
		return EP_MULTI;
	if (!remote)
		return wake == old ? EP_STAY : EP_WAKE;
	if (wake == old)
		return EP_DISPATCH;
	return running == old ? EP_UNDO : EP_REPLACE;
}

#ifdef __KERNEL__
#include <linux/types.h>

struct task_struct;
struct dentry;

extern u32 schedpath_epoch;
extern u64 schedpath_cgroup;

void schedpath_wake(struct task_struct *p, int old, int target);
void schedpath_assign(struct task_struct *p, int old, int dest);
void schedpath_remote(struct task_struct *p);
void schedpath_switch(struct task_struct *p, int cpu);
void schedpath_init(struct dentry *dir);
#endif
#endif
