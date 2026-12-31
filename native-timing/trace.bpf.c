/* SPDX-License-Identifier: GPL-2.0-only */
#include <stdbool.h>
#include "trace.h"
#include <linux/bpf.h>
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_tracing.h>
#include <bpf/bpf_core_read.h>

struct task_struct {
	unsigned long nvcsw, nivcsw;
} __attribute__((preserve_access_index));

struct key {
	__u64 pid_tgid;
	__u32 idle_cpu, phase;
};

struct stamp {
	__u64 start, switches;
	__u32 depth;
};

struct {
	__uint(type, BPF_MAP_TYPE_ARRAY);
	__uint(max_entries, 1);
	__type(key, __u32);
	__type(value, __u32);
} timing_gate SEC(".maps");

struct {
	__uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
	__uint(max_entries, NR_PHASES);
	__type(key, __u32);
	__type(value, struct phase_stats);
} timing_totals SEC(".maps");

struct {
	__uint(type, BPF_MAP_TYPE_HASH);
	__uint(max_entries, 8192);
	__type(key, struct key);
	__type(value, struct stamp);
} timing_starts SEC(".maps");

static __always_inline struct key key_for(__u32 phase)
{
	__u64 id = bpf_get_current_pid_tgid();

	return (struct key){ .pid_tgid = id,
			     .idle_cpu = id ? 0 : bpf_get_smp_processor_id(),
			     .phase = phase };
}

static __always_inline __u64 switches(void)
{
	struct task_struct *p = bpf_get_current_task_btf();

	return BPF_CORE_READ(p, nvcsw) + BPF_CORE_READ(p, nivcsw);
}

static __always_inline bool running(void)
{
	__u32 zero = 0;
	__u32 *value = bpf_map_lookup_elem(&timing_gate, &zero);

	return value && *value;
}

static __always_inline int begin(__u32 phase)
{
	struct phase_stats *totals;
	struct stamp *previous, next = {};
	struct key key;
	bool active = running();

	totals = bpf_map_lookup_elem(&timing_totals, &phase);
	if (!totals)
		return 0;
	if (active)
		__sync_fetch_and_add(&totals->entries, 1);
	key = key_for(phase);
	previous = bpf_map_lookup_elem(&timing_starts, &key);
	if (previous) {
		previous->depth++;
		if (active)
			__sync_fetch_and_add(&totals->nested, 1);
		return 0;
	}
	if (!active || (bpf_get_prandom_u32() & 63))
		return 0;
	__sync_fetch_and_add(&totals->sampled, 1);
	next.depth = 1;
	next.switches = switches();
	next.start = bpf_ktime_get_ns();
	if (bpf_map_update_elem(&timing_starts, &key, &next, BPF_NOEXIST))
		__sync_fetch_and_add(&totals->lost, 1);
	return 0;
}

static __always_inline int end(__u32 phase, bool success)
{
	struct phase_stats *totals;
	struct stamp *stamp;
	struct key key = key_for(phase);
	__u64 now;

	totals = bpf_map_lookup_elem(&timing_totals, &phase);
	if (!totals)
		return 0;
	if (running()) {
		__sync_fetch_and_add(&totals->exits, 1);
		if (success)
			__sync_fetch_and_add(&totals->successes, 1);
	}
	stamp = bpf_map_lookup_elem(&timing_starts, &key);
	if (!stamp)
		return 0;
	if (stamp->depth > 1) {
		stamp->depth--;
		return 0;
	}
	now = bpf_ktime_get_ns();
	if (stamp->switches == switches()) {
		__sync_fetch_and_add(&totals->kept, 1);
		__sync_fetch_and_add(&totals->elapsed_ns, now - stamp->start);
	} else {
		__sync_fetch_and_add(&totals->context_switched, 1);
	}
	bpf_map_delete_elem(&timing_starts, &key);
	return 0;
}

SEC("fentry/try_to_wake_up")
int wake_in(void *ctx) { return begin(WAKE); }

SEC("fexit/try_to_wake_up")
int BPF_PROG(wake_out, void *p, unsigned int state, int flags, int ret)
{
	return end(WAKE, ret != 0);
}

SEC("fentry/ttwu_do_activate")
int activate_in(void *ctx) { return begin(ACTIVATE); }

SEC("fexit/ttwu_do_activate")
int activate_out(void *ctx) { return end(ACTIVATE, false); }

SEC("fentry/pick_next_task")
int pick_in(void *ctx) { return begin(PICK); }

SEC("fexit/pick_next_task")
int pick_out(void *ctx) { return end(PICK, false); }

char LICENSE[] SEC("license") = "GPL";
