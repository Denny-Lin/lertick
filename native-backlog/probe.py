# SPDX-License-Identifier: GPL-2.0-only
"""Measure F before wake placement. Do not change the target or skip a search."""
from hashlib import sha256
from pathlib import Path

COUNT = """
struct receipts {
	u64 path[24];
	u64 calls[4];
	u64 wall_ns[4];
	u64 invalid, pad[15];
};

struct {
	__uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
	__uint(max_entries, 1);
	__type(key, u32);
	__type(value, struct receipts);
} fc_cost SEC(".maps");
"""

RECORD = """
/* Called on eligible wakeups that would suggest the waker in F.
 * 0 ordinary, 1 synchronous without search, 2 failed idle search.
 * One bin per case: same CPU, old much longer, old one longer,
 * equal, old one shorter, old at least two shorter (nonempty),
 * old empty and at least two shorter, or invalid observations.
 */
__noinline int note_pressure(u32 kind, u32 cpu, s32 old)
{
	u32 zero = 0, pos = 7;
	struct receipts *o = bpf_map_lookup_elem(&fc_cost, &zero);

	if (!o)
		return 0;
	if (kind > 2 || cpu >= 4) {
		o->invalid++;
		return 0;
	}
	if ((u32)old == cpu)
		pos = 0;
	else if ((u32)old < 4) {
		s32 here = scx_bpf_dsq_nr_queued(PREFERRED_DSQ(cpu));
		s32 there = scx_bpf_dsq_nr_queued(PREFERRED_DSQ(old));

		if (here >= 0 && there >= 0) {
			s32 gap = here - there;

			pos = gap <= -2 ? 1 : gap == -1 ? 2 : gap == 0 ? 3 :
			      gap == 1 ? 4 : there > 0 ? 5 : 6;
		}
	}
	u32 i = kind * 8 + pos;

	if (i < 24)
		o->path[i]++;
	else
		o->invalid++;
	return 0;
}

/* elapsed contains the search and both clock boundaries. */
__noinline int note_time(u32 site, s32 idle, u64 start)
{
	u64 elapsed = bpf_ktime_get_ns() - start;
	u32 zero = 0, i = 2 * site + (idle >= 0);
	struct receipts *o = bpf_map_lookup_elem(&fc_cost, &zero);

	if (o) {
		if (i < 4) {
			o->calls[i]++;
			o->wall_ns[i] += elapsed;
		} else {
			o->invalid++;
		}
	}
	return 0;
}
"""

def one(s,a,b):
    if s.count(a)!=1:
        raise ValueError(a)
    return s.replace(a,b)

def probe(s):
    s=one(s,'UEI_DEFINE(uei);','UEI_DEFINE(uei);\n'+COUNT)
    s=one(s,'/* Select only for movable', RECORD+'\n/* Select only for movable')
    s=one(s,'''	if (!idle_first)
		return (s32)this;
	stat_inc(LERTICK_STAT_IDLE_FIRST);
	idle = scx_bpf_pick_idle_cpu(p->cpus_ptr, 0);''','''	if (!idle_first) {
		note_pressure(!!(wake_flags & SCX_WAKE_SYNC), this, scx_bpf_task_cpu(p));
		return (s32)this;
	}
	stat_inc(LERTICK_STAT_IDLE_FIRST);
	u64 start = bpf_ktime_get_ns();

	idle = scx_bpf_pick_idle_cpu(p->cpus_ptr, 0);
	note_time(0, idle, start);
	if (idle < 0)
		note_pressure(2, this, scx_bpf_task_cpu(p));''')
    s=one(s,'''		s32 idle = scx_bpf_pick_idle_cpu(p->cpus_ptr, 0);

		if (idle >= 0)''','''		u64 began = bpf_ktime_get_ns();
		s32 idle = scx_bpf_pick_idle_cpu(p->cpus_ptr, 0);

		note_time(1, idle, began);
		if (idle >= 0)''')
    return s

for tag,path,expect in [
    ('plain','src/bpf/main.bpf.c','de552c3acc8bf143c64eebe98b71598ea794560786c3b19c4d5178fdd299f890'),
    ('retain','result/reuse.bpf.c','bc19d7a98506b2c84532a5a16d35bed72c07d1d72384e0bea647083abf626863')]:
    body=Path(path).read_bytes()
    if sha256(body).hexdigest()!=expect:
        raise ValueError(tag)
    Path('result',tag+'.bpf.c').write_text(probe(body.decode()))

Path('result/probe.h').write_text(COUNT[:COUNT.index('\nstruct {')]+
    'static struct receipts sample;\n'+RECORD)
