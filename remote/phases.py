# SPDX-License-Identifier: GPL-2.0
"""Build an F timing copy. Do not use it as a performance candidate."""
from hashlib import sha256
from pathlib import Path

base = Path('base.c').read_bytes()
if sha256(base).hexdigest() != 'de552c3acc8bf143c64eebe98b71598ea794560786c3b19c4d5178fdd299f890':
    raise ValueError('source mismatch')
src = base.decode()
start = src.index('__noinline bool move_found(')
end = src.index('\n}', start) + 2

source = '''/* Clock samples are elapsed time. Each row has 6 counters. */
struct move_times {
	u64 phase[8][6];
};

struct {
	__uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
	__uint(max_entries, 1);
	__type(key, u32);
	__type(value, struct move_times);
} fc_cost SEC(".maps");

struct move_clocks {
	u64 begin, head, call, done, end;
};

__noinline int note_move(u32 tag, struct move_clocks *t)
{
	u32 zero = 0;
	struct move_times *totals = bpf_map_lookup_elem(&fc_cost, &zero);
	u64 *r;

	if (!totals || !t)
		return 0;
	r = totals->phase[tag & 7];
	r[0]++;
	r[1] += t->head - t->begin;
	r[2] += t->call - t->head;
	r[3] += t->done - t->call;
	r[4] += t->end - t->done;
	r[5] += t->end - t->begin;
	return 0;
}

''' + src[start:end].replace('move_found(', 'plain_move(', 1) + '''

__noinline bool move_found(u64 dsq, s32 cpu, u64 vtime)
{
	struct bpf_iter_scx_dsq it;
	struct move_clocks t = {};
	struct task_struct *p;
	bool remote, ok = false;
	u32 tag = 0;

	if (bpf_get_prandom_u32() & 31)
		return plain_move(dsq, cpu, vtime);

	t.begin = bpf_ktime_get_ns();
	bpf_iter_scx_dsq_new(&it, dsq, 0);
	p = bpf_iter_scx_dsq_next(&it);
	t.head = bpf_ktime_get_ns();
	if (p) {
		if (time_after(p->scx.dsq_vtime, vtime) ||
		    !bpf_cpumask_test_cpu(cpu, p->cpus_ptr) ||
		    (p->migration_disabled && scx_bpf_task_cpu(p) != cpu)) {
			tag = 1;
		} else {
			remote = scx_bpf_task_cpu(p) != cpu;
			t.call = bpf_ktime_get_ns();
			ok = scx_bpf_dsq_move(&it, p, SCX_DSQ_LOCAL_ON | (u32)cpu, 0);
			t.done = bpf_ktime_get_ns();
			tag = 2 + (u32)remote * 2 + !ok;
		}
	}
	if (tag < 2) {
		t.call = bpf_ktime_get_ns();
		t.done = t.call;
	}
	bpf_iter_scx_dsq_destroy(&it);
	t.end = bpf_ktime_get_ns();
	note_move(tag, &t);
	return ok;
}'''
Path('phases.c').open('x').write(src[:start] + source + src[end:])
