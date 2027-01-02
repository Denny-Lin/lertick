/* SPDX-License-Identifier: GPL-2.0-only */
#include <linux/bpf.h>
#include <stdbool.h>
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_tracing.h>
#include "wait.h"

struct thread_info {
	__u32 cpu;
} __attribute__((preserve_access_index));
struct task_struct {
	struct thread_info thread_info;
	int pid, tgid, on_cpu;
	unsigned long nvcsw, nivcsw;
} __attribute__((preserve_access_index));

struct {
	__uint(type, BPF_MAP_TYPE_HASH);
	__uint(max_entries, 20);
	__type(key, __u32);
	__type(value, struct record);
} times SEC(".maps");

struct {
	__uint(type, BPF_MAP_TYPE_ARRAY);
	__uint(max_entries, 1);
	__type(key, __u32);
	__type(value, __u32);
} gate SEC(".maps");

static __always_inline bool active(void)
{
	__u32 zero = 0, *v = bpf_map_lookup_elem(&gate, &zero);

	return v && *v;
}

static __always_inline struct record *find_task(struct task_struct *p)
{
	__u32 tid = p->pid;
	struct record *r = bpf_map_lookup_elem(&times, &tid);

	if (r && r->tgid != (__u32)p->tgid) {
		r->bad++;
		return NULL;
	}
	return r;
}

SEC("tp_btf/sched_waking")
int BPF_PROG(start_wake, struct task_struct *p)
{
	__u64 now = bpf_ktime_get_ns();
	struct record *r;

	if (active() && (r = find_task(p))) {
		__u64 sender = bpf_get_current_pid_tgid();
		__u32 tid = sender;
		struct record *other = bpf_map_lookup_elem(&times, &tid);

		issuer_event(r, bpf_get_smp_processor_id(), tid, sender >> 32,
			     other ? other->tgid : 0);
		waking_event(r, now);
	}
	return 0;
}

SEC("tp_btf/sched_wakeup")
int BPF_PROG(ready_task, struct task_struct *p)
{
	__u64 now = bpf_ktime_get_ns();
	struct record *r;

	if (active() && (r = find_task(p)))
		wake_event(r, now, p->nvcsw + p->nivcsw, p->thread_info.cpu, p->on_cpu);
	return 0;
}

SEC("tp_btf/sched_switch")
int BPF_PROG(switch_tasks, bool preempt, struct task_struct *prev,
	     struct task_struct *next, unsigned int prev_state)
{
	__u64 now = bpf_ktime_get_ns();
	__u32 cpu = bpf_get_smp_processor_id();
	struct record *r;

	if (!active())
		return 0;
	r = find_task(prev);
	if (r)
		out_event(r, prev->nvcsw + prev->nivcsw, cpu, !preempt && prev_state);
	r = find_task(next);
	if (r)
		in_event(r, now, next->nvcsw + next->nivcsw, cpu);
	return 0;
}

char LICENSE[] SEC("license") = "GPL";
