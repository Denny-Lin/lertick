# SPDX-License-Identifier: GPL-2.0
"""Check every worker. Separate a successful window from its share ratio."""
import re, sys
from pathlib import Path

def require(cond, *msg):
    if not cond:
        raise ValueError(msg)

s=Path(sys.argv[1]).read_text()
require('GUEST-EXIT 0' in s and 'SHARE-FINISHED' in s, 'incomplete')
if len(sys.argv) == 2:
    order = ['base', 'move', 'progress', 'owner', 'E']
elif sys.argv[2:] == ['--base-only']:
    order = ['base', 'E']
elif sys.argv[2:] == ['--snapshot']:
    order = ['base', 'snapshot', 'E']
else:
    require(len(sys.argv) == 4 and sys.argv[2] == '--trial' and
            sys.argv[3] in ('snapshot', 'prefwalk', 'wordloop', 'splitwalk', 'departed', 'foundarg', 'stackkey', 'shiftarg', 'chargearg', 'blockwalk', 'blockcall', 'barrierreg', 'mapreuse', 'localdsq', 'loopwalk', 'slotfirst', 'affcache'), 'bad plan')
    order = ['base', sys.argv[3], 'E']
cols='idx tid nice_set nice_read cpus aff_err nice_err ready_err clk_err state ready_ns wake_ns first_ns last_ns longest_ns tail_ns chunks ck_n ck_at_ns ck_chunks cpu_ns overshoot_ns flags'
require(re.findall('^DONE (.+)$',s,re.M)==order,'completion')
require(s.count('GUEST-EXIT ')==1 and s.count('SHARE-FINISHED')==1,'end markers')
if order == ['base', 'affcache', 'E']:
    rebind = [line for line in s.splitlines() if line.startswith('REBIND') or line.startswith('DONE ')]
    expected_rebind = [line for arm in order for line in (
        f'REBIND {arm}', *(f'REBIND-WORKER {i} 448' for i in range(4)),
        f'REBIND-DONE {arm}', f'DONE {arm}')]
    require(rebind == expected_rebind, 'affinity change coverage')
weights={0:100,3:51,6:27}
expected=[(a,n,m) for a in order for n in range(1,9) for m in ('equal','mixed')]
print('arm\tallowed\tmode\tworkers\tmin_over_max_pct\tmax_gap_ms')
for group, block in zip(expected,re.split('^WINDOW ',s,flags=re.M)[1:],strict=True):
    arm,n,mode=group
    lines=block.splitlines()
    require(lines[0]==f'{arm} {n} {mode}',group,'order')
    hdr=dict(word.split('=') for word in lines[1].split())
    cpus=','.join(map(str,[*range(n-1),7]))
    require(len(hdr)==len(lines[1].split()),group,'duplicate setup field')
    require((hdr['mode'],hdr['cpus'])==(mode,cpus),group,'mask')
    require(all(int(hdr[k])==v for k,v in
                dict(k=n,workers=3*n,made=3*n,create_err=0,sleep_err=0,
                     main_cpus_kept=1,main0_err=0,main1_err=0).items()),group,'setup')
    require(lines[2]==cols,group,'columns')
    names=lines[2].split()
    require(len(lines)>=3+3*n and not any(re.match(r'^[0-9]+ ',v)
                                         for v in lines[3+3*n:]), group,'workers')
    w=int(hdr['window_ns'])
    require(w==3600000000 and w==int(hdr['end_ns'])-int(hdr['start_ns']),group,'window')
    seen=set()
    values=[]
    gap=0
    for i in range(3*n):
        r=dict(zip(names,lines[3+i].split(),strict=True))
        nice=(i%3)*3 if mode=='mixed' else 0
        require(r['tid'] not in seen and int(r['tid'])>0,group,i,'duplicate')
        seen.add(r['tid'])
        require(r['flags']=='-' and r['cpus']==cpus,group,i,'worker')
        require(all(int(r[k])==v for k,v in dict(idx=i,nice_read=nice,nice_set=nice,state=3,
                aff_err=0,nice_err=0,ready_err=0,clk_err=0).items()),group,i,'invalid')
        require(int(r['ready_ns'])<=0<=int(r['wake_ns'])<=int(r['first_ns'])<=
                int(r['last_ns'])<w and int(r['tail_ns'])==w-int(r['last_ns']),group,i,'miss')
        require(int(r['ck_n'])>0 and int(r['cpu_ns'])>0 and
                0<int(r['ck_at_ns'])<w and 0<=int(r['longest_ns'])<w,
                group,i,'no progress')
        # share.c records chunk 1, then 32, 64, ... . The last clock
        # read may cross end_ns and leave the previous checkpoint.
        count=int(r['ck_n'])
        expected_chunk=1 if count==1 else (count-1)*32
        require(int(hdr['ck_every'])==32 and
                int(r['ck_chunks'])==expected_chunk<=int(r['chunks'])<=count*32,
                group,i,'checkpoint')
        gap=max(gap,*(int(r[k]) for k in ('first_ns','longest_ns','tail_ns')))
        values.append(int(r['cpu_ns'])/weights[nice])
    print(f'{arm}\t{n}\t{mode}\t{len(values)}\t{100*min(values)/max(values):.3f}\t{gap/1e6:.3f}')
