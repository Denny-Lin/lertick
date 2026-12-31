/* SPDX-License-Identifier: GPL-2.0-only */
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

typedef uint64_t u64;
typedef int32_t s32;
#define __bpf_kfunc
#define unlikely(e) (e)
#define SCX_DSQ_FLAG_BUILTIN (1ULL << 63)

struct scx_sched { int stub; };
struct task_struct { int id; };
struct scx_dispatch_q {
	struct task_struct *first_task;
	s32 nr;
};

static struct scx_sched scheduler, *scx_root = &scheduler;
static struct task_struct task;
static struct scx_dispatch_q queue;
static int looked_up, head_reads, count_reads, barriers, errors, publish_after_null;

static void check(int passed, int id)
{
	if (!passed) {
		fprintf(stderr, "kernel helper check %d\n", id);
		exit(70 + id);
	}
}

static struct scx_dispatch_q *find_user_dsq(struct scx_sched *sch, u64 id)
{
	check(sch == &scheduler, 1);
	looked_up++;
	return id == 1 ? &queue : NULL;
}

static void after_read(const void *addr)
{
	if (addr == &queue.first_task) {
		head_reads++;
		if (publish_after_null) {
			queue.first_task = &task;
			queue.nr = 1;
		}
	}
}

static s32 count_read(s32 *nr)
{
	check(nr == &queue.nr && head_reads == 1 && barriers == 1, 2);
	count_reads++;
	return *nr;
}

#define rcu_dereference(p) ({ __typeof__(p) value = (p); after_read(&(p)); value; })
#define READ_ONCE(n) count_read(&(n))
#define smp_rmb() (barriers++)
#define scx_error(...) (errors++)
#include "peekcount-helper.h"

static void reset(void)
{
	scx_root = &scheduler;
	queue = (struct scx_dispatch_q){ 0 };
	looked_up = head_reads = count_reads = barriers = errors = publish_after_null = 0;
}

int main(void)
{
	s32 count = -1;

	reset();
	check(!scx_bpf_lab_peek_count(1, &count) && count == 0 &&
	      looked_up == 1 && head_reads == 1 && count_reads == 1 && !errors, 3);

	reset();
	publish_after_null = 1;
	count = -1;
	check(!scx_bpf_lab_peek_count(1, &count) && count == 1 &&
	      looked_up == 1 && head_reads == 1 && count_reads == 1 && !errors, 4);

	reset();
	queue.first_task = &task;
	count = -1;
	check(scx_bpf_lab_peek_count(1, &count) == &task && count == -1 &&
	      looked_up == 1 && head_reads == 1 && !count_reads && !barriers, 5);

	reset();
	check(!scx_bpf_lab_peek_count(2, &count) && count == -ENOENT &&
	      looked_up == 1 && !head_reads && !count_reads && errors == 1, 6);

	reset();
	check(!scx_bpf_lab_peek_count(SCX_DSQ_FLAG_BUILTIN, &count) && count == -EINVAL &&
	      !looked_up && !head_reads && !count_reads && errors == 1, 7);

	reset();
	scx_root = NULL;
	check(!scx_bpf_lab_peek_count(1, &count) && count == -ENODEV &&
	      !looked_up && !head_reads && !count_reads && !errors, 8);
	puts("kernel helper keeps peek before count");
}
