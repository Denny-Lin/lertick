# SPDX-License-Identifier: GPL-2.0-only
"""Produce a trial copy only. Keep the F checkout and the learner intact."""
from hashlib import sha256
from pathlib import Path

src=Path('src/bpf/main.bpf.c').read_bytes()
if sha256(src).hexdigest()!='de552c3acc8bf143c64eebe98b71598ea794560786c3b19c4d5178fdd299f890':
    raise ValueError('wrong F')
before='''	idle = scx_bpf_pick_idle_cpu(p->cpus_ptr, 0);
	if (idle < 0)
		return (s32)this;'''
after='''	idle = scx_bpf_pick_idle_cpu(p->cpus_ptr, 0);
	if (idle < 0) {
		const struct cpumask *online;
		s32 old = scx_bpf_task_cpu(p);
		bool ok;

		if ((u32)old == this || (u32)old >= scx_bpf_nr_cpu_ids() ||
		    !bpf_cpumask_test_cpu(old, p->cpus_ptr))
			return (s32)this;
		online = scx_bpf_get_online_cpumask();
		ok = bpf_cpumask_test_cpu(old, online);
		scx_bpf_put_cpumask(online);
		return ok ? old : (s32)this;
	}'''
doc=""" * CPU found it gets the CPU handling it. Any other wakeup gets the
 * kernel's default pick."""
newdoc=""" * CPU found after a search, try the wakee's existing allowed, online
 * CPU before falling back to this CPU. Other ineligible wakeups use
 * the kernel's default pick."""
def once(text,a,b):
    if text.count(a)!=1:
        raise ValueError(a)
    return text.replace(a,b)
trial=once(once(src.decode(),before,after),doc,newdoc)
Path('result/reuse.bpf.c').write_text(trial)
for case,a,b in [
    ('never','return ok ? old : (s32)this;', 'return (s32)this;'),
    ('offline','ok = bpf_cpumask_test_cpu(old, online);', 'ok = true;'),
    ('hint','s32 old = scx_bpf_task_cpu(p);', 's32 old = prev_cpu;')]:
    Path('result',case+'.bpf.c').write_text(once(trial,a,b))
