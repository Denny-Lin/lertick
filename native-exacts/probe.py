# SPDX-License-Identifier: GPL-2.0-only
"""Observe keys returned by F's existing head reads, without extra DSQ lookups."""
from pathlib import Path
from hashlib import sha256

COUNT = """
struct outcomes {
	u64 ok[14], loss[14];
	u64 unsure, empty, prev, exhausted, invalid, pad[15];
};

struct {
	__uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
	__uint(max_entries, 1);
	__type(key, u32);
	__type(value, struct outcomes);
} fc_cost SEC(".maps");

/* Count once per attempt, using the pre-move scan even when the lock drops. */
__noinline int record_attempt(u32 slot, u32 why, u32 last)
{
	u32 zero = 0;
	struct outcomes *o = bpf_map_lookup_elem(&fc_cost, &zero);

	if (!o)
		return 0;
	if (why == 0)
		o->unsure++;
	else if (why == 1)
		o->empty++;
	else if (why == 2)
		o->prev++;
	else if (slot >= 14 || why > 4)
		o->invalid++;
	else if (why == 3)
		o->loss[slot]++;
	else
		o->ok[slot]++;
	if (last && (why == 0 || why == 3))
		o->exhausted++;
	return 0;
}
"""

TIES = """
/* 0: one best key, 1: key shared, 2: key and earliest jiffy shared. */
__noinline u32 tied(u64 key, u64 age, u64 k, u64 a, u32 state)
{
	if (!k || (key && time_before(key, k)))
		return state;
	if (!key || k != key)
		return 0;
	if (a == age)
		return 2;
	if (time_before(a, age))
		return 1;
	return state ? state : 1;
}

/* 0: local selected, 1: no local, 2: later local key, 3: later local jiffy.
 * Slot 12 is any incomplete preferred fold. 13 is any non-preferred move.
 */
__noinline u32 classify(u32 ties, u64 local, u64 raw, u32 remote, u32 whole)
{
	u32 relation;

	if (!whole)
		return 12;
	relation = !remote ? 0 : !local ? 1 : local != raw ? 2 : 3;
	return 3 * relation + ties;
}
"""

def one(s,a,b):
    if s.count(a)!=1:
        raise ValueError(a)
    return s.replace(a,b)

def make(s):
    s=one(s,'UEI_DEFINE(uei);','UEI_DEFINE(uei);\n'+COUNT)
    s=one(s,'struct found_key {','struct found_key {\n	u32 observed;')
    s=one(s,'struct scan {','struct scan {\n	u32 observed;')
    s=one(s,'static __always_inline bool fold_head(',TIES+'\nstatic __always_inline bool fold_head(')
    s=one(s,'u64 *at, bool last, bool *whole)','u64 *at, bool last, bool *whole, u32 *ties)')
    s=one(s,'if (k == VTIME_UNSURE || (k &&','''if (k && k != VTIME_UNSURE)
		*ties = tied(*raw, *at, k, a, *ties);
	if (k == VTIME_UNSURE || (k &&''')
    s=one(s,'bool last = sc->last, whole = true;', '''bool last = sc->last, whole = true;
	u64 local = 0;
	u32 ties = 0;''')
    s=one(s,'&at, last, &whole))\n		goto out;', '''&at, last, &whole, &ties))
		goto out;
	local = raw;''')
    s=one(s,'&whole))\n			goto out;', '&whole, &ties))\n			goto out;')
    s=one(s,'out:\n	weigh_head(sc, best,', '''out:
	sc->observed = classify(ties, local, raw, best != PREFERRED_DSQ(cpu), whole);
	weigh_head(sc, best,''')
    s=one(s,'found->raw = sc.raw;', '''found->observed = (sc.dsq >> 32) == 2 ? sc.observed : 13;
			found->raw = sc.raw;''')
    s=one(s,'if (dsq == SCX_DSQ_INVALID)\n			goto run_on;', '''if (dsq == SCX_DSQ_INVALID) {
			record_attempt(0, 1, 0);
			goto run_on;
		}''')
    s=one(s,'if (found && found->raw == VTIME_UNSURE)\n			continue;', '''if (found && found->raw == VTIME_UNSURE) {
			record_attempt(0, 0, i == DISPATCH_TRIES - 1);
			continue;
		}''')
    s=one(s,'''time_after(found->cmp, pb.k - list_z(pb.list, cpu)))
			goto run_on;
		if (found && move_found(dsq, cpu, found->raw))''','''time_after(found->cmp, pb.k - list_z(pb.list, cpu))) {
			record_attempt(0, 2, 0);
			goto run_on;
		}
		u32 slot = found ? found->observed : 14;
		bool moved_ok = found && move_found(dsq, cpu, found->raw);

		record_attempt(slot, moved_ok ? 4 : 3, i == DISPATCH_TRIES - 1);
		if (moved_ok)''')
    return s

if __name__=='__main__':
    body=Path('src/bpf/main.bpf.c').read_bytes()
    if sha256(body).hexdigest()!='de552c3acc8bf143c64eebe98b71598ea794560786c3b19c4d5178fdd299f890':
        raise ValueError('source')
    s=make(body.decode())
    Path('result/plain.bpf.c').write_text(s)
    retained=Path('result/reuse.bpf.c').read_bytes()
    if sha256(retained).hexdigest()!='bc19d7a98506b2c84532a5a16d35bed72c07d1d72384e0bea647083abf626863':
        raise ValueError('retained source')
    Path('result/retain.bpf.c').write_text(make(retained.decode()))
    def extract(a,b):
        p=s.index(a)
        return s[p:s.index(b,p)]
    Path('result/probe.h').write_text(COUNT[:COUNT.index('\nstruct {')]+
        'static struct outcomes sample;\n'+COUNT[COUNT.index('__noinline int record_attempt'):]+
        extract('struct scan {','\n/*')+extract('__noinline u32 tied','\n/*\n * Return the queue'))
