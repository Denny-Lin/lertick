// SPDX-License-Identifier: GPL-2.0-only
#include <stdbool.h>
#include <stdint.h>
#include <assert.h>
typedef uint32_t u32;
typedef int32_t s32;
typedef uint64_t u64;
#define __noinline __attribute__((noinline))
#define bpf_get_smp_processor_id() 3
#define bpf_ktime_get_ns() 70
#define bpf_map_lookup_elem(map, key) (*(key) ? 0 : &sample)
#define SCX_DSQ_LOCAL_ON (1ULL << 63)
#define time_after(a,b) ((int64_t)((b)-(a)) < 0)
struct task_struct {
	struct { u64 dsq_vtime; } scx;
	bool migration_disabled;
	int cpu;
	bool allowed;
};
static struct task_struct t;
static bool present, accept;
static int calls;
#define bpf_for_each(kind,p,q,fl) for ((void)(q), (p) = present ? &t : 0; (p); (p)=0)
#define bpf_cpumask_test_cpu(cpu, ptr) t.allowed
#define scx_bpf_task_cpu(p) ((p)->cpu)
#define scx_bpf_dsq_move(iter,p,id,f) (++calls, accept)
#include "probe.h"

int main(void)
{
	for (int i = 1; i < 6; i++) {
		present = i != 1;
		t.scx.dsq_vtime = i == 2 ? 51 : 50;
		t.allowed = i != 3 && i != 2;
		accept = i == 5;
		calls = 0;
		assert(move_found(1, 1, 50) == (u32)i);
		assert(calls == (i >= 4));
	}
	t.scx.dsq_vtime = 49;
	assert(move_found(1, 1, 50) == 5);
	t.migration_disabled = true;
	assert(move_found(1, 1, 50) == 3);
	t.cpu = 1;
	assert(move_found(1, 1, 50) == 5);
	const u64 targets[] = { (2ULL << 32) | 1, (2ULL << 32) | 3, (5ULL << 32) | 1 };
	for (u32 i = 0; i < 20; i++) {
		u32 reason = i >= 18 ? i - 12 : i % 6;
		for (u32 j = 0; j <= i; j++)
			record_attempt(5, targets[i < 18 ? i/6 : 0], reason, j == 0, 1);
		assert(sample.count[i] == i + 1 && sample.elapsed[i] == (i + 1) * 65);
	}
	for (int i = 0; i < 6; i++)
		assert(sample.final_loss[i] == (i < 5 ? 3 : 0));
	record_attempt(5, (1ULL << 32) | 1, 0, 0, 1);
	assert(sample.count[12] == 14 && sample.final_loss[0] == 3);
	record_attempt(0, 0, 8, 0, 1);
	assert(sample.invalid == 1);
	return 0;
}
