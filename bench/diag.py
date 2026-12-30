from pathlib import Path
import sys
tag=sys.argv[1]
detail=tag.endswith("deep")
p=Path(sys.argv[2]+'.c').read_text()
def one(a,b):
 global p
 assert p.count(a)==1, (a,p.count(a))
 p=p.replace(a,b)
def wrap(name,args,call,kind,typ,inside=''):
 global p
 at=p.index('__noinline '+typ+' '+name+'(')
 end=p.index('\n}',at)+2
 p=p[:at]+p[at:end].replace(name+'(', 'meas_'+name+'(',1)+'''
__noinline '''+typ+' '+name+'('+args+''')
{
	u64 start = bpf_ktime_get_ns();
	'''+typ+' ret = meas_'+name+'('+call+''');
	u64 elapsed = bpf_ktime_get_ns() - start;

	fc_add('''+kind+''', elapsed);
	'''+inside+'''
	return ret;
}'''+p[end:]
one('UEI_DEFINE(uei);','''UEI_DEFINE(uei);
struct costrow {
	u64 n[16];
	u64 ns[16];
	u64 reserved[16];
};
struct {
	__uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
	__uint(max_entries, 1);
	__type(key, u32);
	__type(value, struct costrow);
} fc_cost SEC(".maps");
__noinline int fc_add(u32 k, u64 dt)
{
	u32 idx = 0;
	struct costrow *row = bpf_map_lookup_elem(&fc_cost, &idx);
	if (!row)
		return 0;
	k &= 15;
	row->n[k]++;
	row->ns[k] += dt;
	return 0;
}
''')
wrap('list_progress','u32 list','list','list >= LIST_ONE ? 0 : list == LIST_ALL ? 1 : 2','u64')
wrap('lists_progress','u32 from, u32 to, struct list_pair *rp','from, to, rp','3','int')
one('r   = list_progress(list) - KEY_L_SLICES * slice_ns;', '''{
		u64 start = bpf_ktime_get_ns();
		r = meas_list_progress(list) - KEY_L_SLICES * slice_ns;
		fc_add(4, bpf_ktime_get_ns() - start);
	}''')
wrap('earliest_queue','s32 cpu, u32 plist, u64 pk, bool last','cpu, plist, pk, last','last ? 6 : 5','u64','''start = bpf_ktime_get_ns();
	fc_add(9, bpf_ktime_get_ns() - start);''')
wrap('move_found','u64 dsq, s32 cpu, u64 vtime','dsq, cpu, vtime','ret ? 7 : 8','bool')
if detail:
 wrap('earliest_allowed','u64 dsq, s32 cpu, u64 *at','dsq, cpu, at','!ret ? 10 : ret == VTIME_UNSURE ? 11 : 12','u64')
 one('return scx_bpf_dsq_move(BPF_FOR_EACH_ITER, p,\n\t\t\t\t\tSCX_DSQ_LOCAL_ON | (u32)cpu, 0);','''bool local = scx_bpf_task_cpu(p) == cpu;
		u64 ft = bpf_ktime_get_ns();
		volatile u64 ok = scx_bpf_dsq_move(BPF_FOR_EACH_ITER, p,
					 SCX_DSQ_LOCAL_ON | (u32)cpu, 0);
		fc_add(local ? 13 : ok ? 14 : 15, bpf_ktime_get_ns() - ft);
		return !!ok;''')
Path(tag+'.c').open('x').write('\n'.join(line.rstrip() for line in p.splitlines())+'\n')
