# SPDX-License-Identifier: GPL-2.0-only
"""Build only the runner copy. No change to the baseline source."""
from hashlib import sha256
from pathlib import Path

F = 'de552c3acc8bf143c64eebe98b71598ea794560786c3b19c4d5178fdd299f890'
source = Path('src/bpf/main.bpf.c').read_bytes()
if sha256(source).hexdigest() != F:
    raise SystemExit('unreviewed base')
text = source.decode()
old = '''		if (found && move_found(dsq, cpu, found->raw))
			goto moved;'''
new = '''		/*
		 * First pass only, after all comparisons. Only enqueue on
		 * rq[cpu] adds to this preferred DSQ. On 7.0 the dispatch
		 * holds that rq, remote iterator moves must lock it before
		 * unlink, and this dispatch buffers no inserts to flush.
		 * Never use the unbounded consume on another CPU's DSQ.
		 */
		if (found && !i && dsq == PREFERRED_DSQ(cpu) &&
		    (u32)cpu == bpf_get_smp_processor_id() &&
		    LINUX_KERNEL_VERSION >= KERNEL_VERSION(7, 0, 0) &&
		    LINUX_KERNEL_VERSION < KERNEL_VERSION(7, 1, 0) &&
		    bpf_ksym_exists(scx_bpf_dsq_peek)) {
			struct task_struct *p = scx_bpf_dsq_peek(dsq);

			if (p && scx_bpf_task_cpu(p) == cpu &&
			    !time_after(p->scx.dsq_vtime, found->raw) &&
			    bpf_cpumask_test_cpu(cpu, p->cpus_ptr)) {
				if (scx_bpf_dsq_move_to_local(dsq, 0))
					goto moved;
			} else if (move_found(dsq, cpu, found->raw)) {
				goto moved;
			}
		} else if (found && move_found(dsq, cpu, found->raw)) {
			goto moved;
		}'''
if text.count(old) != 1:
    raise SystemExit('dispatch changed')
Path('result/direct.bpf.c').write_text(text.replace(old, new))
