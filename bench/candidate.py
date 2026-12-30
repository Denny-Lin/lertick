# SPDX-License-Identifier: GPL-2.0
"""Each trial starts from the same source. Do not stack the experiments."""
import hashlib
import sys
from pathlib import Path

def replace(src, old, new):
    if src.count(old) != 1:
        raise ValueError(old)
    return src.replace(old, new)

def local_move(src):
    a = src.index('__noinline bool move_found(')
    b = src.index('\n}', a)+2
    return replace(src, src[a:b], '''__noinline bool move_found(u64 dsq, s32 cpu, u64 vtime)
{
	struct bpf_iter_scx_dsq it;
	struct task_struct *p = NULL;
	struct scx_dispatch_q *q;
	bool moved = false;

	if (bpf_iter_scx_dsq_new(&it, dsq, 0))
		goto out;
	/*
	 * The local rq lock spans iterator initialization and this read.
	 * A task on that rq cannot have joined between the two. An arrival
	 * from another rq may be too new. In that case keep the iterator's
	 * original cutoff and use next(), including on a changed head.
	 */
	if (bpf_ksym_exists(scx_bpf_dsq_peek) &&
	    LINUX_KERNEL_VERSION >= KERNEL_VERSION(7, 0, 0) &&
	    (u32)cpu == bpf_get_smp_processor_id()) {
		p = scx_bpf_dsq_peek(dsq);
		if (p) {
			q = p->scx.dsq;
			if (!q || q->id != dsq || scx_bpf_task_cpu(p) != cpu ||
			    READ_ONCE(q->first_task) != p)
				p = NULL;
		}
	}
	if (!p)
		p = bpf_iter_scx_dsq_next(&it);
	if (p && !time_after(p->scx.dsq_vtime, vtime) &&
	    bpf_cpumask_test_cpu(cpu, p->cpus_ptr) &&
	    (!p->migration_disabled || scx_bpf_task_cpu(p) == cpu))
		moved = scx_bpf_dsq_move(&it, p,
					 SCX_DSQ_LOCAL_ON | (u32)cpu, 0);
out:
	bpf_iter_scx_dsq_destroy(&it);
	return moved;
}''')

def scan(src):
    # Four words of published list IDs, regardless of CPU count. The
    # 64-bit walk inside a nonempty word remains a numeric BPF iterator.
    return replace(src, 'bpf_for(i, 0, LIST_WORDS) {',
                   'for (i = 0; i < LIST_WORDS; i++) {')

variants = {'move': local_move, 'scan': scan}
base = Path('base.c').read_bytes()
if hashlib.sha256(base).hexdigest() != 'de552c3acc8bf143c64eebe98b71598ea794560786c3b19c4d5178fdd299f890':
    raise ValueError('source mismatch')
for case in sys.argv[1:]:
    Path(case+'.c').open('x').write(variants[case](base.decode()))
