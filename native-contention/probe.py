# SPDX-License-Identifier: GPL-2.0-only
"""Attribute retries without a second peek or a new lock in the scan."""
from pathlib import Path
from hashlib import sha256

RECORD = """
struct outcomes {
	u64 count[20];
	u64 elapsed[20];
	u64 final_loss[6];
	u64 invalid, reserved;
};

struct {
	__uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
	__uint(max_entries, 1);
	__type(key, u32);
	__type(value, struct outcomes);
} fc_cost SEC(".maps");

/* Reasons: 0 unsure, 1 no iterator member, 2 later, 3 ineligible,
 * 4 kernel move failed, 5 moved. 6 and 7 are terminal, without a move.
 */
static __noinline int record_attempt(u64 start, u64 dsq, u32 why, u32 last, u32 cpu)
{
	u64 elapsed = bpf_ktime_get_ns() - start;
	u32 zero = 0, slot;
	struct outcomes *o = bpf_map_lookup_elem(&fc_cost, &zero);

	if (!o)
		return 0;
	if (why >= 8) {
		o->invalid++;
		return 0;
	}
	if (why >= 6)
		slot = why + 12;
	else {
		u32 group = dsq >> 32 != 2 ? 2 :
			     (u32)dsq != cpu;
		slot = 6 * group + why;
		if (last && why < 5)
			o->final_loss[why]++;
	}
	if (slot < 20) {
		o->count[slot]++;
		o->elapsed[slot] += elapsed;
	} else {
		o->invalid++;
	}
	return 0;
}
"""

def one(s, a, b):
    if s.count(a)!=1:
        raise ValueError(a)
    return s.replace(a,b)

def build(s):
    s=one(s,'UEI_DEFINE(uei);','UEI_DEFINE(uei);\n'+RECORD)
    s=one(s,'__noinline bool move_found(', '__noinline u32 move_found(')
    s=one(s,'''if (time_after(p->scx.dsq_vtime, vtime) ||
		    !bpf_cpumask_test_cpu(cpu, p->cpus_ptr) ||''',
          '''if (time_after(p->scx.dsq_vtime, vtime))
			return 2;
		if (!bpf_cpumask_test_cpu(cpu, p->cpus_ptr) ||''')
    s=one(s,'''return false;
		return scx_bpf_dsq_move(BPF_FOR_EACH_ITER, p,
					SCX_DSQ_LOCAL_ON | (u32)cpu, 0);
	}
	return false;''',
          '''return 3;
		return scx_bpf_dsq_move(BPF_FOR_EACH_ITER, p,
					SCX_DSQ_LOCAL_ON | (u32)cpu, 0) ? 5 : 4;
	}
	return 1;''')
    s=one(s,'dsq = earliest_queue(cpu,', '''u64 started = bpf_ktime_get_ns();
		u32 reason;

		dsq = earliest_queue(cpu,''')
    s=one(s,'''if (dsq == SCX_DSQ_INVALID)
			goto run_on;''','''if (dsq == SCX_DSQ_INVALID) {
			record_attempt(started, dsq, 6, 0, cpu);
			goto run_on;
		}''')
    s=one(s,'''if (found && found->raw == VTIME_UNSURE)
			continue;''','''if (found && found->raw == VTIME_UNSURE) {
			record_attempt(started, dsq, 0, i == DISPATCH_TRIES - 1, cpu);
			continue;
		}''')
    s=one(s,'''time_after(found->cmp, pb.k - list_z(pb.list, cpu)))
			goto run_on;
		if (found && move_found(dsq, cpu, found->raw))''','''time_after(found->cmp, pb.k - list_z(pb.list, cpu))) {
			record_attempt(started, dsq, 7, 0, cpu);
			goto run_on;
		}
		reason = found ? move_found(dsq, cpu, found->raw) : 8;
		record_attempt(started, dsq, reason, i == DISPATCH_TRIES - 1, cpu);
		if (reason == 5)''')
    return s

if __name__=='__main__':
    for name,src in [('plain','src/bpf/main.bpf.c'),('retain','result/reuse.bpf.c')]:
        body=Path(src).read_bytes()
        expect={'plain':'de552c3acc8bf143c64eebe98b71598ea794560786c3b19c4d5178fdd299f890',
                'retain':'bc19d7a98506b2c84532a5a16d35bed72c07d1d72384e0bea647083abf626863'}[name]
        if sha256(body).hexdigest()!=expect:
            raise ValueError(name)
        Path('result',name+'.bpf.c').write_text(build(body.decode()))
    s=Path('result/plain.bpf.c').read_text()
    a=s.index('__noinline u32 move_found(')
    Path('result/probe.h').write_text(RECORD[:RECORD.index('\nstruct {')]+
        'static struct outcomes sample;\n'+RECORD[RECORD.index('static __noinline int record_attempt'):]+
        s[a:s.index('\n}',a)+2]+'\n')
