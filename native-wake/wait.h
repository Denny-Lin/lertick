/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef WAIT_H
#define WAIT_H
#include <linux/types.h>

#define NBUCKETS 1280
struct distribution {
	__u64 count, ns, max_ns;
	__u32 bin[NBUCKETS];
};

struct record {
	__u64 starts, wakes, running, boundary, ins, outs, misses, bad;
	__u64 waking, ready, at_switch, last_out;
	__u32 dest, old_cpu, blocked, tgid;
	__u64 target_change, run_change, net_change, known_cpu;
	struct distribution activate, wait, total;
};

static inline __attribute__((always_inline)) void
observe(struct distribution *d, __u64 ns)
{
	__u64 us = ns / 1000;

	if (us >= 1024)
		us = 1024 + (us - 1024) / 16;
	if (us >= NBUCKETS)
		us = NBUCKETS - 1;
	d->bin[us]++;
	d->count++;
	d->ns += ns;
	if (ns > d->max_ns)
		d->max_ns = ns;
}

static inline __attribute__((always_inline)) void
waking_event(struct record *r, __u64 now)
{
	if (r->waking)
		r->bad++;
	r->starts++;
	r->waking = now;
}

static inline __attribute__((always_inline)) void
wake_event(struct record *r, __u64 now, __u64 switches, __u32 cpu, int on)
{
	r->wakes++;
	if (r->ready || cpu >= 4)
		r->bad++;
	if (!r->waking) {
		/* sched_waking may precede the opening edge. */
		if (r->wakes != 1)
			r->bad++;
		r->boundary++;
		r->blocked = 0;
		return;
	}
	if (now < r->waking)
		r->bad++;
	if (on) {
		r->running++;
		r->waking = 0;
		return;
	}
	r->ready = now;
	r->at_switch = switches;
	r->dest = cpu;
}

static inline __attribute__((always_inline)) void
out_event(struct record *r, __u64 switches, __u32 cpu, int blocked)
{
	if (r->ready || (r->outs && switches != r->last_out + 1))
		r->bad++;
	r->outs++;
	r->last_out = switches;
	r->old_cpu = cpu;
	r->blocked = blocked;
}

static inline __attribute__((always_inline)) void
in_event(struct record *r, __u64 now, __u64 switches, __u32 cpu)
{
	r->ins++;
	if (r->outs && switches != r->last_out)
		r->bad++;
	if (!r->ready) {
		/* A runnable switch-out is not a wakeup. */
		if (r->blocked)
			r->misses++;
		r->blocked = 0;
		return;
	}
	if (switches != r->at_switch || now < r->ready ||
	    !r->waking || r->waking > r->ready || cpu >= 4) {
		r->bad++;
		return;
	}
	observe(&r->activate, r->ready - r->waking);
	observe(&r->wait, now - r->ready);
	observe(&r->total, now - r->waking);
	r->run_change += r->dest != cpu;
	if (r->outs) {
		r->known_cpu++;
		r->target_change += r->old_cpu != r->dest;
		r->net_change += r->old_cpu != cpu;
	}
	r->waking = r->ready = 0;
	r->blocked = 0;
}
#endif
