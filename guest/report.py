# SPDX-License-Identifier: GPL-2.0
"""Check every worker. Separate a successful window from its share ratio."""
import re, sys
from pathlib import Path

def require(cond, *msg):
    if not cond:
        raise ValueError(msg)

s=Path(sys.argv[1]).read_text()
require('GUEST-EXIT 0' in s and 'SHARE-FINISHED' in s, 'incomplete')
order=['base','move','progress','owner','E']
weights={0:100,3:51,6:27}
expected=[(a,n,m) for a in order for n in range(1,9) for m in ('equal','mixed')]
print('arm\tallowed\tmode\tworkers\tmin_over_max_pct\tmax_gap_ms')
for group, block in zip(expected,re.split('^WINDOW ',s,flags=re.M)[1:],strict=True):
    arm,n,mode=group
    lines=block.splitlines()
    require(lines[0]==f'{arm} {n} {mode}',group,'order')
    hdr=dict(word.split('=') for word in lines[1].split())
    cpus=','.join(map(str,[*range(n-1),7]))
    require((hdr['mode'],hdr['cpus'])==(mode,cpus),group,'mask')
    require(all(int(hdr[k])==v for k,v in
                dict(k=n,workers=3*n,made=3*n,create_err=0,sleep_err=0,
                     main_cpus_kept=1,main0_err=0,main1_err=0).items()),group,'setup')
    names=lines[2].split()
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
        require(int(r['ck_n'])>0 and 0<int(r['cpu_ns']) and int(r['ck_at_ns'])<w,group,i,'no progress')
        gap=max(gap,*(int(r[k]) for k in ('first_ns','longest_ns','tail_ns')))
        values.append(int(r['cpu_ns'])/weights[nice])
    print(f'{arm}\t{n}\t{mode}\t{len(values)}\t{100*min(values)/max(values):.3f}\t{gap/1e6:.3f}')
