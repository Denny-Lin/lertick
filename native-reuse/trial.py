# SPDX-License-Identifier: GPL-2.0-only
"""A clean throughput gate and a separate wake-placement sanity check."""
import json
from pathlib import Path
import sys
import compare_fold as gate
from experiment import DURATION, capture, workload
from compare import capacity, require, raw_samples, validate_window
from tracecheck import roles, parse_trace

gate.TRIAL = 'reuse'
gate.WIDTHS = (1,2,3,4)


def layout(replica):
    require(replica in (1,2),'replica')
    pair=['base','reuse'] if replica==1 else ['reuse','base']
    for i,tag in enumerate(['E',*pair,*pair[::-1],'E']):
        yield f'check-{i}-{tag}',tag


def observe(replica):
    from run import get, measure, postgres, save, out, sha
    meta=json.loads((out/'complete.json').read_text())
    seq=meta['sequence']+24
    acct=Path('/proc/sys/kernel/bpf_stats_enabled')
    def ready():
        require(meta['replica']==replica and capacity()==meta['host'] and
                int(get('enable_seq'))==seq and get('state')=='disabled' and
                acct.read_text().strip()=='0' and all(sha(f'bin/{t}/scx_lertick')==b
                for t,b in meta['binaries'].items()), 'host changed')
    ready()
    with postgres('0-3',major=18) as (bench,root,common):
        require(common==workload(0)[:-1],'workload')
        for label,tag in layout(replica):
            def client(*args):
                if '-l' in args:
                    return capture(args,root,label,tag!='E',out)
                output=bench(*args)
                require('number of failed transactions: 0 (' in output,'warmup')
                return output
            measure(tag,label,DURATION,(client,root,workload(0)))
            raw_samples(root,label,out)
            seq+=tag!='E'
    ready()
    save('observer',dict(seq=seq,replica=replica))


def read(replica,folder):
    meta=json.loads((folder/'complete.json').read_text())
    seq=meta['sequence']+24
    rows=[]
    for label,tag in layout(replica):
        seq+=tag!='E'
        row=validate_window(folder,label,tag,seq,meta['binaries'].get(tag),DURATION)
        ids=json.loads((folder/('ids-'+label+'.json')).read_text())
        require(ids['before']==ids['after'] and ids['args']==workload(0)+[
            '-n','-T',str(DURATION),'-l','--sampling-rate=0.10','--log-prefix='+label], 'identity')
        members=roles(ids['before'],ids['pid'])
        if tag!='E':
            record=json.loads((folder/(label+'.trace')).read_text())
            row['roles']=parse_trace(record,members,ids['lo'],ids['hi'])
        rows.append(row)
    require(json.loads((folder/'observer.json').read_text())==dict(seq=seq,replica=replica)
            and {p.stem for p in folder.glob('*.trace')}=={k for k,t in layout(replica) if t!='E'},
            'observation receipt')
    return rows


if __name__=='__main__':
    mode,rep=sys.argv[1:]
    rep=int(rep)
    if mode=='selftest':
        gate.selftest()
        for n in (1,2):
            order=[t for k,t in layout(n)]
            require(order==order[::-1] and set(order[:3])=={'E','base','reuse'}
                    and order[0]=='E' and order[1]==('base' if n==1 else 'reuse'),'order')
    elif mode=='run':
        gate.run(rep)
    elif mode=='read':
        print(json.dumps(gate.read(Path('result'),rep),indent=2))
    elif mode=='observe':
        observe(rep)
    elif mode=='report':
        print(json.dumps(read(rep,Path('result')),indent=2))
    else:
        raise ValueError(mode)
