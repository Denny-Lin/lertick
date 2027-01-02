# SPDX-License-Identifier: GPL-2.0-only
from copy import deepcopy
from experiment import layout, target, session_query
from tracecheck import roles, parse_trace, upper
from compare import require


def invalid(f, reason):
    try:
        f()
    except ValueError as error:
        require(str(error)==reason, 'wrong rejection')
        return
    raise ValueError('accepted '+reason)


def dist(us):
    counts=[0]*1280
    counts[us]=100
    return [100,us*100000,us*1000,*counts]


sql=session_query('wsat-1-2-Ft')
require("pid <> pg_backend_pid()" in sql and "application_name = 'wsat-1-2-Ft'" in sql,'session query')
ids={'pgbench':[[i,1,700] for i in range(1,5)],'postgres':[[i,i,800] for i in range(5,21)]}
membership=roles(ids,1)
tasks=[]
for pid,(role,tgid) in membership.items():
    wait=40 if role=='pgbench' else 10
    tasks.append(dict(tid=pid,tgid=tgid,starts=101,wakes=101,running=1,boundary=0,
                      ins=120,outs=120,bad=0,misses=0,waking=0,ready=0,
                      target_change=25,run_change=3,net_change=26,known_cpu=99,
                      activate=dist(3), wait=dist(wait),total=dist(3+wait)))


def read(rows):
    return parse_trace(dict(start=1000,stop=8000001000,tasks=rows),membership,1,8100000000)


r=read(tasks)
require(r['pgbench']['count']==400 and r['postgres']['count']==1600 and
        r['pgbench']['wait']['p99_lt_us']==41 and r['postgres']['wait']['mean_us']==10 and
        r['pgbench']['total']['mean_us']==43,'split roles')
require(upper([989,10,1],1000,990)==2 and upper([990,9,1],1000,990)==1 and
        upper([990,9,1],1000,999)==2 and upper([0]*1024+[1],1,990)==1040,'quantiles')
invalid(lambda: upper([0]*1279+[1],1,999),'quantile overflow')
invalid(lambda: read(tasks[1:]),'missing worker')
invalid(lambda: read(tasks+[tasks[0]]),'unknown or repeated task')
invalid(lambda: roles(dict(ids,pgbench=ids['pgbench'][:3]),1),'wrong worker count')
for k,bad,reason in [('bad',1,'switch mismatch'),('misses',1,'switch mismatch'),
                     ('tgid',20,'wrong thread group'),('ins',150,'switch mismatch'),
                     ('starts',100,'waking balance'),('running',2,'completed waits'),
                     ('target_change',100,'completed waits'),('wait',dist(41),'elapsed time balance')]:
    invalid(lambda:read([dict(tasks[0],**{k:bad})]+tasks[1:]),reason)
bad=deepcopy(tasks)
bad[2]['wait'][3]+=1
invalid(lambda:read(bad),'histogram count or range')
bad=deepcopy(tasks)
bad[2]['wait'][1]//=2
invalid(lambda:read(bad),'histogram sum')
edges=deepcopy(tasks)
edges[0].update(starts=102,wakes=102,ready=4000,waking=3000)
edges[1].update(starts=102,waking=4000)
edges[2].update(wakes=102,boundary=1)
require(read(edges)['pgbench']['pending']==1 and read(edges)['pgbench']['pending_start']==1,'edge censoring')
edges[0]['ready']=2800
invalid(lambda: read(edges),'edge timestamp')
edges[0]['ready']=9000000000
invalid(lambda: read(edges),'edge timestamp')
bad=deepcopy(tasks)
bad[0]['wait'][2]=41000
invalid(lambda:read(bad),'peak or duration')
for rep in (1,2):
    windows=list(layout(rep,'sat'))
    require(len(set(k for k,_,_ in windows))==16,'duplicate labels')
    for i in range(4):
        require(len(set((t,b) for _,t,b in windows[4*i:4*i+4]))==4,'unbalanced block')
        require(len(set((t,b) for _,t,b in windows[i::4]))==4,'unbalanced order')
    rows=[dict(tps=1000 if on else 40000 if t=='base' else 60000,tag=t,trace=on)
          for _,t,on in windows]
    require(target(rows)==30000,'observer affected calibration')
print('role validation, time bounds, paired order and rate checks passed')
