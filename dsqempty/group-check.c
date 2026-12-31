/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint64_t u64;
typedef uint32_t u32;
typedef int32_t s32;
typedef struct { int value; } atomic_t;

struct task_struct { int id; };
struct scx_dispatch_q {
	u64 id;
	u32 nr;
	bool lock;
	atomic_t *lab_nonempty;
};
struct scx_sched {
	struct task_struct *lab_init_task;
	u64 lab_group_first;
	u32 lab_group_count;
	bool lab_group_ready;
	struct { atomic_t nonempty; } lab_group;
};

#define SCX_DSQ_FLAG_BUILTIN (UINT64_C(1) << 63)
#define FIRST (UINT64_C(2) << 32)
#define __bpf_kfunc
#define READ_ONCE(value) (value)
#define smp_load_acquire(pointer) (*(pointer))
#define atomic_read_acquire(counter) ((counter)->value)
#define atomic_inc_return(counter) (++(counter)->value)
#define atomic_dec_return(counter) (--(counter)->value)
#define rcu_read_lock() (++rcu)
#define rcu_read_unlock() (--rcu)
#define rcu_dereference(pointer) (pointer)
#define raw_spin_lock_irqsave(lock, flags) \
	do { assert(!*(lock)); *(lock) = true; (flags) = 1; } while (0)
#define raw_spin_unlock_irqrestore(lock, flags) \
	do { assert(*(lock) && (flags) == 1); *(lock) = false; } while (0)
#define scx_error(sch, ...) (++errors)

static struct task_struct caller, other;
static struct scx_sched scheduler, *scx_root = &scheduler;
static struct task_struct *current = &caller;
static struct scx_dispatch_q queues[64];
static u32 nr_cpu_ids, errors, rcu;
static u32 missing;

static struct scx_dispatch_q *find_user_dsq(struct scx_sched *sch, u64 id)
{
	assert(rcu == 1 && sch == scx_root && id >= FIRST && id - FIRST < 64);
	if (id - FIRST == missing)
		return NULL;
	return &queues[id - FIRST];
}

#include "kernel-group.h"

static void reset(u32 count)
{
	memset(&scheduler, 0, sizeof(scheduler));
	memset(queues, 0, sizeof(queues));
	scx_root = &scheduler;
	current = &caller;
	nr_cpu_ids = count;
	missing = 64;
	errors = rcu = 0;
	for (u32 i = 0; i < 64; i++)
		queues[i].id = FIRST + i;
}

static void check_registration(void)
{
	reset(64);
	assert(scx_bpf_lab_group_register(FIRST, 64) == -EINVAL);
	scheduler.lab_init_task = &other;
	assert(scx_bpf_lab_group_register(FIRST, 64) == -EINVAL);
	scheduler.lab_init_task = &caller;
	assert(scx_bpf_lab_group_register(FIRST, 63) == -EINVAL);
	assert(scx_bpf_lab_group_register(SCX_DSQ_FLAG_BUILTIN - 63, 64) == -EINVAL);
	assert(scx_bpf_lab_group_register(FIRST, 64) == 0);
	assert(!errors && !rcu && scheduler.lab_group_count == 64);
	assert(!scx_bpf_lab_group_empty(FIRST, 64));
	scheduler.lab_group_ready = true;
	assert(scx_bpf_lab_group_empty(FIRST, 64));
	assert(!scx_bpf_lab_group_empty(FIRST - 1, 64));
	assert(!scx_bpf_lab_group_empty(FIRST, 63));
	assert(queues[0].lab_nonempty == &scheduler.lab_group.nonempty);
	assert(queues[63].lab_nonempty == &scheduler.lab_group.nonempty);
	assert(scx_bpf_lab_group_register(FIRST, 64) == -EINVAL);

	reset(2);
	scheduler.lab_init_task = &caller;
	missing = 1;
	assert(scx_bpf_lab_group_register(FIRST, 2) == -EINVAL);
	assert(!rcu && errors == 1 && scheduler.lab_group_count == 0);
	assert(!scx_bpf_lab_group_empty(FIRST, 2));
	assert(queues[0].lab_nonempty && !queues[1].lab_nonempty);

	reset(2);
	scheduler.lab_init_task = &caller;
	queues[0].id = FIRST + 2;
	assert(scx_bpf_lab_group_register(FIRST, 2) == -EINVAL);
	assert(!rcu && errors == 1 && !queues[0].lab_nonempty);

	reset(2);
	scheduler.lab_init_task = &caller;
	queues[1].nr = 1;
	assert(scx_bpf_lab_group_register(FIRST, 2) == -EINVAL);
	assert(!rcu && errors == 1 && !queues[1].lab_nonempty);

	reset(65);
	scheduler.lab_init_task = &caller;
	assert(scx_bpf_lab_group_register(FIRST, 65) == -EINVAL);
	assert(!errors && !rcu && !queues[0].lab_nonempty);
	scx_root = NULL;
	assert(!scx_bpf_lab_group_empty(FIRST, 65));
}

static void check_transitions(void)
{
	struct scx_dispatch_q *first = &queues[0], *second = &queues[1];
	struct scx_dispatch_q untracked = {};

	reset(2);
	scheduler.lab_init_task = &caller;
	assert(scx_bpf_lab_group_register(FIRST, 2) == 0);
	scheduler.lab_group_ready = true;
	lab_group_enqueue(&untracked);
	lab_group_dequeue(&untracked);
	assert(scx_bpf_lab_group_empty(FIRST, 2));

	lab_group_enqueue(first);
	assert(!first->nr && !scx_bpf_lab_group_empty(FIRST, 2));
	first->nr++;
	lab_group_enqueue(first);
	first->nr++;
	assert(scheduler.lab_group.nonempty.value == 1);
	first->nr--;
	lab_group_dequeue(first);
	assert(scheduler.lab_group.nonempty.value == 1);

	lab_group_enqueue(second);
	second->nr++;
	assert(scheduler.lab_group.nonempty.value == 2);
	first->nr--;
	assert(!scx_bpf_lab_group_empty(FIRST, 2));
	lab_group_dequeue(first);
	assert(scheduler.lab_group.nonempty.value == 1);
	second->nr--;
	assert(!scx_bpf_lab_group_empty(FIRST, 2));
	lab_group_dequeue(second);
	assert(scx_bpf_lab_group_empty(FIRST, 2));
}

int main(void)
{
	check_registration();
	check_transitions();
	puts("registered group identity and empty/nonempty transitions passed");
	return 0;
}
