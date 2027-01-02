# SPDX-License-Identifier: GPL-2.0-only
"""Cross-check dispatch attempt receipts against untouched scheduler statistics."""
from pathlib import Path
import copy
import json
import sys
from compare import capacity, raw_samples, require, validate_window

SECONDS = 12
PROBES = ('plain','retain')
ALL = ('base','reuse',*PROBES)
STEPS = ((0,1,3,2),(1,2,0,3),(2,3,1,0),(3,0,2,1))


def order(replica):
    require(replica in (1,2,3), 'replica')
    yield 'start-E', 'E'
    for block in range(4):
        for pos,i in enumerate(STEPS[(block+replica-1)%4]):
            yield f'b{block}-{pos}-{ALL[i]}',ALL[i]
    yield 'end-E', 'E'


def bracket(tag,label,call):
    import run
    if tag not in PROBES:
        call()
        return
    snaps=[]
    def capture(which):
        require(which==tag and len(snaps)<2,'snapshot request')
        def grab(key):
            return json.loads(run.run(['./snap',key]))
        # Stats in ./snap diag are read before fc_cost. Do not use them to bracket.
        left=grab('base')['stats']
        events=grab('diag')['fc_cost']
        right=grab('base')['stats']
        snaps.append((left,events,right))
        return {'stats':left if len(snaps)==1 else right}
    original=run.snap
    run.snap=capture
    try:
        call()
    finally:
        run.snap=original
    require(len(snaps)==2,'snapshot count')
    run.save('counters-'+label,snaps)


def collect(replica):
    import run
    default_args=run.args
    run.args=lambda exe: default_args(exe)+(["--verbose"] if exe.parent.name in PROBES else [])
    host=capacity()
    def check():
        require(run.get('state')=='disabled' and capacity()==host and
                Path('/proc/sys/kernel/bpf_stats_enabled').read_text().strip()=='0','cleanup')
    check()
    binaries={tag:run.sha(f'bin/{tag}/scx_lertick') for tag in ALL}
    seq=int(run.get('enable_seq'))
    with run.postgres('0-3',major=18) as (bench,pgroot,common):
        def client(*args):
            output=bench(*args)
            require('number of failed transactions: 0 (' in output,'transactions')
            return output
        for label,tag in order(replica):
            bracket(tag,label,lambda:run.measure(tag,label,SECONDS,
                                      (client,pgroot,[*common,'--exit-on-abort'])))
            raw_samples(pgroot,label,run.out)
    check()
    require(int(run.get('enable_seq'))==seq+16, 'loads')
    run.save('complete',dict(host=host,binaries=binaries,replica=replica,seq=seq))


def unpack(snapshots,before,after):
    (a,x,b),(c,y,d)=snapshots
    require(a==before and d==after,'outer')
    require(a['id']==b['id']==c['id']==d['id']>0 and x['id']==y['id']>0 and x['id']!=a['id'],'map id')
    for table,n,m in [(t,36,1) for t in (a,b,c,d)]+[(x,4,48),(y,4,48)]:
        require(len(table['data'])==n and all(len(row)==m and
                all(type(k) is int and 0<=k<2**64 for k in row) for row in table['data']),'shape')
    for i in range(36):
        require(a['data'][i]<=b['data'][i]<=c['data'][i]<=d['data'][i],'stats')
    rows=[]
    for cpu in range(4):
        delta=[u-v for u,v in zip(y['data'][cpu],x['data'][cpu],strict=True)]
        require(min(delta)>=0 and not any(delta[32:]),'invalid')
        require(not any(delta[7:24:8]), 'unknown')
        require(all((n==0)==(ns==0) for n,ns in zip(delta[24:28],delta[28:32],strict=True)), 'clocks')
        miss,found=delta[24:26]
        require(abs(miss-sum(delta[16:24]))<=1, 'site')
        for z,value in [(7,miss+found),(8,found)]:
            idx=4*z+cpu
            lower=c['data'][idx][0]-b['data'][idx][0]
            upper=d['data'][idx][0]-a['data'][idx][0]
            require(lower-1<=value<=upper+1,'search' if z==7 else 'hit')
        idx=4+cpu
        require(delta[26]+delta[27]<=d['data'][idx][0]-a['data'][idx][0]+1, 'enqueues')
        rows.append(delta)
    return [sum(col) for col in zip(*rows,strict=True)]


def read(folder,replica):
    def data(k):
        return json.loads((folder/(k+'.json')).read_text())
    receipt=data('complete')
    bins=receipt['binaries']
    require(receipt['replica']==replica and receipt['host']['cpus']==list(range(4)) and
            set(bins)==set(ALL) and len(set(bins.values()))==4, 'identity')
    manifest=(folder/'hashes').read_text().splitlines()
    for name,h in bins.items():
        require(manifest.count(f'{h}  bin/{name}/scx_lertick')==1,'binary')
    seq=receipt['seq']
    rows=[]
    for label,tag in order(replica):
        seq+=tag!='E'
        row=validate_window(folder,label,tag,seq,bins.get(tag),SECONDS)
        doc=data(label)
        if tag!='E':
            stats=[sum(doc['end']['stats']['data'][i][0]-doc['begin']['stats']['data'][i][0]
                       for i in range(4*n,4*n+4)) for n in range(9)]
            require(stats==row['stats'],'stats delta')
        if tag in PROBES:
            row['events']=unpack(data('counters-'+label),doc['begin']['stats'],doc['end']['stats'])
            require(sum(row['events'][:24])>0 and row['events'][26]>0, 'empty')
        rows.append(row)
    require({p.stem for p in folder.glob('counters-*.json')}==
            {'counters-'+k for k,t in order(replica) if t in PROBES},'counter set')
    require({p.name for p in folder.glob('*.samples.gz')}==
            {k+'.samples.gz' for k,t in order(replica)}, 'sample set')
    return rows


def selftest():
    for r in range(1,4):
        cases=list(order(r))
        require(len(dict(cases))==18 and all(set(t for _,t in cases[1+i:17:4])==set(ALL)
                                             and set(t for _,t in cases[1+4*i:5+4*i])==set(ALL)
                                             for i in range(4)), 'order')
    def table(n,w,k):
        return {'id':k,'data':[[0]*w for _ in range(n)]}
    a=table(36,1,3)
    d=table(36,1,3)
    x,y=table(4,48,6),table(4,48,6)
    for cpu in range(4):
        row=y['data'][cpu]
        row[2],row[14],row[16],row[21]=2,7,3,6
        row[24:28]=[9,3,12,1]
        row[28:32]=[997,232,1249,217]
        d['data'][4+cpu]=[14]
        d['data'][28+cpu]=[12]
        d['data'][32+cpu]=[3]
    fixture=[[a,x,copy.deepcopy(a)],[copy.deepcopy(d),y,d]]
    counts=unpack(fixture,a,d)
    require(counts[21]==24 and counts[26]==48 and counts[29]==928,'arithmetic')
    for i,value,err in ((14,-1,'shape'),(32,1,'invalid'),(23,1,'unknown'),
                        (24,6,'site'),(28,0,'clocks'),(27,5,'enqueues'),(25,6,'search')):
        bad=copy.deepcopy(fixture)
        bad[1][1]['data'][1][i]=value
        try:
            unpack(bad,a,d)
        except ValueError as e:
            require(str(e)==err,'unrelated failure')
        else:
            raise ValueError('mutant passed')
    bad=copy.deepcopy(fixture)
    bad[0][1]['data'][1][14]=8
    try:
        unpack(bad,a,d)
    except ValueError as e:
        require(str(e)=='invalid','unexpected negative delta cause')
    else:
        raise ValueError('missed decreasing counter')
    bad=copy.deepcopy(fixture)
    bad[1][0]['data'][33]=[6]
    bad[1][2]['data'][33]=[6]
    try:
        unpack(bad,a,bad[1][2])
    except ValueError as e:
        require(str(e)=='hit','wrong cause')
    else:
        raise ValueError('missed found mismatch')
    print('schedule, accounting and nine negative checks passed')


if __name__=='__main__':
    main,r=sys.argv[1:]
    if main=='run':
        collect(int(r))
    elif main=='read':
        print(json.dumps(read(Path('result'),int(r))))
    elif main=='selftest':
        selftest()
    else:
        raise ValueError(main)
