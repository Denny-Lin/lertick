# SPDX-License-Identifier: GPL-2.0-only
"""Generate a one-peer tie experiment, never a replacement for the checkout."""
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
s=one(s,'''/*
 * Fold @dsq's head''','''/*
 * Only between two heads of the same key and runnable jiffy. Use
 * adjacent IDs as disjoint pairs, without assuming any topology.
 * Either count may change. A stale count can only decide a tie.
 */
__noinline bool peer_surplus(u64 best, u64 dsq, s32 cpu)
{
	s32 peer, here;

	if (best != PREFERRED_DSQ(cpu) ||
	    dsq != PREFERRED_DSQ((u32)cpu ^ 1U))
		return false;
	peer = scx_bpf_dsq_nr_queued(dsq);
	if (peer < 3)
		return false;
	here = scx_bpf_dsq_nr_queued(best);
	return here > 0 && peer - here >= 2;
}

/*
 * Fold @dsq's head''')
s=one(s,'equal one only if runnable since an earlier jiffy.', 'equal one by earlier jiffy, then peer_surplus().')
s=one(s,'(k == *raw && time_before(a, *at))', '''(k == *raw && time_before(a, *at)) ||
					(k == *raw && a == *at &&
					 peer_surplus(*best, dsq, cpu))''')
s=one(s,'other CPUs\' in CPU order.',"""other CPUs' in CPU order. On an exact tie the local head
 * yields to its paired neighbor with at least two more queued.""")
s=one(s,'other preferred DSQs, then the DSQs of this CPU\'s',"""other preferred DSQs (subject to the
 * paired tie rule above), then the DSQs of this CPU's""")
Path('result/surplus.bpf.c').write_text(s)
for name,a,b in [
    ('never','peer - here >= 2','false'),
    ('margin','peer - here >= 2','peer - here >= 1'),
    ('age','k == *raw && a == *at &&','k == *raw &&'),
    ('key','k == *raw && a == *at &&','a == *at &&'),
    ('prior','best != PREFERRED_DSQ(cpu) ||','false ||'),
    ('any','dsq != PREFERRED_DSQ((u32)cpu ^ 1U)','false')]:
    Path('result',name+'.bpf.c').write_text(one(s,a,b))
