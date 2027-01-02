# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
from hashlib import sha256

def one(s,a,b):
    if s.count(a)!=1:
        raise ValueError(a)
    return s.replace(a,b)

b=Path('src/bpf/main.bpf.c').read_bytes()
if sha256(b).hexdigest()!='de552c3acc8bf143c64eebe98b71598ea794560786c3b19c4d5178fdd299f890':
    raise ValueError('F mismatch')
s=b.decode()
start=s.index('__noinline u64 list_progress(')
stop=s.index('\n}',start)
loop='	bpf_for(c, 0, n) {'
fast="""	/*
	 * Small machines, all CPUs only. Read each H and Z live, in
	 * the original CPU order. All other lists and larger machines
	 * keep the iterator. No shared summary or stored snapshot.
	 */
	if (list == LIST_ALL && n <= 8) {
#pragma unroll
		for (c = 0; c < 8; c++) {
			if (c >= n)
				break;
			st = cpu_state(c);
			if (!st)
				continue;
			v = READ_ONCE(st->h) + READ_ONCE(st->z[LIST_ALL]);
			if (!r || time_after(v, r))
				r = v;
		}
		return r;
	}
"""
def make(v):
    return s[:start]+one(s[start:stop],loop,v+loop)+s[stop:]
Path('result/progress.bpf.c').write_text(make(fast))
for tag,a,z in [
        ('disabled','n <= 8','n == 0'),
        ('missing',' + READ_ONCE(st->z[LIST_ALL])',''),
        ('reverse','cpu_state(c)','cpu_state(n-1-c)'),
        ('truncated','n <= 8','n <= 9'),
        ('partial','list == LIST_ALL','list <= LIST_ALL')]:
    Path('result',tag+'.bpf.c').write_text(make(one(fast,a,z)))

# Only observe map lookups and numeric iterator entries in the isolated test.
s=Path('replay/cw-check.c').read_text()
s=one(s,'static u32 host_state_lookups;', '''static u32 host_state_lookups, iterators, recorded;
static u32 order_log[HOST_CPUS];
static bool recording;''')
s=one(s,'#define bpf_for(i, a, b) for ((i) = (a);', '''#define bpf_for(i, a, b) for ((i) = (iterators++, (a));''')
s=one(s,'host_state_lookups++;','''host_state_lookups++;
		if (recording) {
			CHECK(recorded < HOST_CPUS);
			order_log[recorded++] = key;
		}''')
Path('result/walk-check.c').write_text(s)
