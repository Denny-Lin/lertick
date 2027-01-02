# SPDX-License-Identifier: GPL-2.0-only
"""Check wake keys on a measured copy of F. Keep the controls uninstrumented."""
from itertools import permutations
import json
from pathlib import Path
import sys
from compare import capacity, raw_samples, require, validate_window
from experiment import DURATION, capture, workload
from tracecheck import roles

TAGS=('E','base','lag')

def layout(rep):
    require(rep in (1,2), 'replica')
    seq=list(permutations(TAGS))
    for i,order in enumerate(seq if rep==1 else seq[::-1]):
        for j,t in enumerate(order):
            yield f'w-{i}-{j}-{t}',t

def run(rep):
    from run import get, measure, out, postgres, save, sha
    host=capacity()
    accounting=Path('/proc/sys/kernel/bpf_stats_enabled')
    require(get('state')=='disabled' and accounting.read_text().strip()=='0','busy')
    seq=int(get('enable_seq'))
    digests={k:sha(f'bin/{k}/scx_lertick') for k in TAGS[1:]}
    require(len(set(digests.values()))==2, 'build alias')
    with postgres('0-3',major=18) as (bench,root,common):
        require(common==workload(0)[:-1], 'PG')
        for label,tag in layout(rep):
            def session(*opts):
                if '-l' in opts:
                    return capture(opts,root,label,tag=='lag',out)
                status=bench(*opts)
                require('number of failed transactions: 0 (' in status, 'warmup')
                return status
            measure(tag,label,DURATION,(session,root,workload(0)))
            raw_samples(root,label,out)
    require(capacity()==host and get('state')=='disabled' and int(get('enable_seq'))==seq+12 and
            accounting.read_text().strip()=='0','cleanup')
    save('complete',dict(host=host,replica=rep,binaries=digests,sequence=seq))

def decode(trace,membership,lo,hi):
    start,stop=trace['start'],trace['stop']
    require(lo<=start<stop<=hi and stop-start==8_000_000_000 and trace['id']>0,'time gate')
    remain=membership.copy()
    totals={role:[[0]*5 for _ in range(4)] for role in ('pgbench','postgres')}
    for r in trace['tasks']:
        require(r['tid'] in remain, 'unknown TID')
        role,tgid=remain.pop(r['tid'])
        require(r['tgid']==tgid and r['errors']==0 and 0<=r['index']<4,'bad record')
        require(len(r['bins'])==4 and (r['pending']==0 or start<=r['pending']<stop),'pending')
        for i,b in enumerate(r['bins']):
            require(len(b)==5 and all(type(x) is int and x>=0 for x in b), 'bin')
            n,done,ns,late,peak=b
            require(n==done+int(i==r['index'] and bool(r['pending'])), 'wake balance')
            require(peak<=ns<=peak*done and (done or not peak) and
                    (late>0)==(peak>=100000) and late<=done and
                    ns>=peak+100000*max(0,late-1) and
                    ns<=late*peak+(done-late)*99999,'wait totals')
            dst=totals[role][i]
            for j in range(4):
                dst[j]+=b[j]
            dst[4]=max(dst[4],peak)
        require(sum(b[1] for b in r['bins'])>=100 and
                sum(b[2] for b in r['bins'])<=(r['pending'] or stop)-start,'thread totals')
    require(not remain,'task missing')
    return totals

def read(rep,path):
    def data(name):
        return json.loads((path/name).read_text())
    meta=data('complete.json')
    require(meta['replica']==rep and meta['host']['cpus']==list(range(4)),'wrong runner')
    builds=meta['binaries']
    require(set(builds)==set(TAGS[1:]) and len(set(builds.values()))==2,'builds')
    for k,h in builds.items():
        require((path/'hashes').read_text().splitlines().count(h+'  bin/'+k+'/scx_lertick')==1,'hash')
    seq=meta['sequence']
    result=[]
    labels={label for label,t in layout(rep)}
    for pattern in ('w-*.json','w-*.samples.gz','ids-w-*.json','w-*.trace'):
        actual={p.name.split('.')[0].removeprefix('ids-') for p in path.glob(pattern)}
        expected={label for label in labels if pattern!='w-*.trace' or label.endswith('-lag')}
        require(actual==expected,'files '+pattern)
    for label,t in layout(rep):
        seq+=t!='E'
        row=validate_window(path,label,t,seq,builds.get(t),DURATION)
        rec=data(f'ids-{label}.json')
        require(rec['args']==workload(0)+['-n','-T',str(DURATION),'-l','--sampling-rate=0.10',
                                        '--log-prefix='+label], 'arguments')
        require(rec['before']==rec['after'] and 8<=(rec['hi']-rec['lo'])/1e9<11,'identity')
        membership=roles(rec['before'],rec['pid'])
        if t=='lag':
            trace=data(label+'.trace')
            row['map_id']=trace['id']
            row['bins']=decode(trace,membership,rec['lo'],rec['hi'])
            require(sum(b[0] for bins in row['bins'].values() for b in bins)<=row['stats'][1],'volume')
        result.append(row)
    require(len({r['map_id'] for r in result if 'map_id' in r})==6,'map lifetime')
    return result

if __name__=='__main__':
    mode,rep=sys.argv[1:]
    if mode=='run':
        run(int(rep))
    elif mode=='read':
        print(json.dumps(read(int(rep),Path('result')),indent=2))
    else:
        raise ValueError(mode)
