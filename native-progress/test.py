# SPDX-License-Identifier: GPL-2.0-only
"""Use the existing untraced throughput, latency and service gates."""
import json
from pathlib import Path
import sys
import compare_fold as gate
from compare import capacity, raw_samples, require, validate_window

gate.TRIAL='progress'
gate.WIDTHS=(1,2,3,4)


def reference(label):
    from run import get, measure, out, postgres, save
    host=capacity()
    seq=int(get('enable_seq'))
    with postgres('0-3',major=18) as (client,pgdata,common):
        measure('E',label,gate.SECONDS,(client,pgdata,common+['--exit-on-abort']))
        raw_samples(pgdata,label,out)
    validate_window(out,label,'E',seq,None,gate.SECONDS)
    require(capacity()==host and get('state')=='disabled' and int(get('enable_seq'))==seq,'reference')
    save('receipt-'+label,dict(host=host,seq=seq))


def run(rep):
    reference('start-E')
    gate.run(rep)
    reference('end-E')


def read(rep):
    path=Path('result')
    summary=gate.read(path,rep)
    meta=json.loads((path/'complete.json').read_text())
    edges=[]
    for label,seq in [('start-E',meta['sequence']-2),('end-E',meta['sequence']+24)]:
        receipt=json.loads((path/('receipt-'+label+'.json')).read_text())
        require(receipt==dict(host=meta['host'],seq=seq),'bad reference')
        edges.append(validate_window(path,label,'E',seq,None,gate.SECONDS))
    for r in summary['rows']:
        record=json.loads((path/(r['label']+'.json')).read_text())
        a,b=record['begin']['stats']['data'],record['end']['stats']['data']
        expected=[sum(b[j][0]-a[j][0] for j in range(i,i+4)) for i in range(0,36,4)]
        require(r['stats']==expected, 'stat delta')
    return dict(summary,reference=edges)


if __name__=='__main__':
    mode,index=sys.argv[1:]
    rep=int(index)
    if mode=='run':
        run(rep)
    elif mode=='read':
        print(json.dumps(read(rep),indent=2))
    elif mode=='selftest':
        gate.selftest()
        for i in [1,2]:
            tags=[tag for _,tag in gate.schedule(i)]
            pairs=list(zip(tags[::2],tags[1::2],strict=True))
            require(all(pairs.count(p)==4 for p in [('base','progress'),('progress','base'),('base','base')]),
                    'unbalanced trial')
    else:
        raise ValueError(mode)
