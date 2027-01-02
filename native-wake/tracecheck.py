# SPDX-License-Identifier: GPL-2.0-only
from compare import require

PHASES = ('activate','wait','total')
COUNTS = ('starts wakes running boundary ins outs misses bad waking ready '
          'target_change run_change net_change known_cpu').split()


def roles(ids, leader):
    require(set(ids) == {'pgbench','postgres'} and type(leader) is int and leader > 0, 'role keys')
    membership = {}
    for role,n in [('pgbench',4),('postgres',16)]:
        require(len(ids[role]) == n, 'wrong worker count')
        for pid,tgid,born in ids[role]:
            require(all(type(x) is int and x > 0 for x in (pid,tgid,born)) and pid not in membership and
                    tgid == (leader if role == 'pgbench' else pid), 'wrong worker identity')
            membership[pid] = (role,tgid)
    require(membership.get(leader) == ('pgbench',leader), 'leader missing')
    return membership


def upper(bins, n, q):
    need = (n*q+999)//1000
    for i,c in enumerate(bins):
        need -= c
        if need <= 0:
            require(i < 1279, 'quantile overflow')
            return i+1 if i < 1024 else 1024+(i-1023)*16
    raise ValueError('short histogram')


def parse_trace(report,membership,lo,hi):
    start,end=report['start'],report['stop']
    require(lo <= start < end <= hi and 8 <= (end-start)/1e9 < 8.5, 'observer time')
    remaining = membership.copy()
    result = {'postgres':[], 'pgbench':[]}
    for t in report['tasks']:
        require(t['tid'] in remaining,'unknown or repeated task')
        role,tgid=remaining.pop(t['tid'])
        require(t['tgid'] == tgid,'wrong thread group')
        require(all(type(t[k]) is int and t[k]>=0 for k in COUNTS),'malformed counter')
        require(not t['bad'] and not t['misses'] and abs(t['ins']-t['outs']) <= 1,'switch mismatch')
        require(all(not t[k] or start <= t[k] <= end for k in ('waking','ready')) and
                (not t['ready'] or 0 < t['waking'] <= t['ready']), 'edge timestamp')
        open_wait = int(bool(t['ready']))
        require(t['boundary'] <= 1 and (not open_wait or t['waking']) and
                t['starts']+t['boundary'] == t['wakes']+int(bool(t['waking']) and not open_wait),
                'waking balance')
        n=t['wakes']-t['running']-t['boundary']-open_wait
        require(100 <= n <= t['ins'] and 0 <= n-t['known_cpu'] <= 1 and
                max(t['net_change'],t['target_change']) <= t['known_cpu'] and
                t['run_change'] <= n, 'completed waits')
        for key in PHASES:
            count,ns,peak,*bins = t[key]
            require(len(bins)==1280 and all(type(x) is int and x>=0 for x in t[key]) and
                    count==n==sum(bins) and 0<peak<=ns<=n*peak and peak<=end-start,
                    'histogram count or range')
            us = peak//1000
            highest = us if us < 1024 else min(1279,1024+(us-1024)//16)
            require(bins[highest] and not any(bins[highest+1:]) and ns <= end-start,'peak or duration')
            lower = sum((i if i<1024 else 1024+(i-1024)*16)*b for i,b in enumerate(bins))
            ceiling = lower+sum(bins[:1024])+16*sum(bins[1024:])
            require(lower*1000 <= ns and (bins[-1] or ns < ceiling*1000),'histogram sum')
        require(t['total'][1] == t['activate'][1] + t['wait'][1], 'elapsed time balance')
        result[role].append(t)
    require(not remaining,'missing worker')
    for role,rows in result.items():
        n=sum(t['total'][0] for t in rows)
        summary = {k:sum(t[k] for t in rows) for k in COUNTS if k not in ('ready','waking')}
        summary.update(count=n, pending=sum(bool(t['ready']) for t in rows),
                       pending_start=sum(bool(t['waking']) and not t['ready'] for t in rows),
                       per_second=n*1e9/(end-start))
        for key in PHASES:
            bins=list(map(sum,zip(*(t[key][3:] for t in rows),strict=True)))
            summary[key]=dict(mean_us=sum(t[key][1] for t in rows)/n/1000,
                p50_lt_us=upper(bins,n,500), p99_lt_us=upper(bins,n,990), p999_lt_us=upper(bins,n,999),
                max_us=max(t[key][2] for t in rows)/1000, ge100us=sum(bins[100:]))
        result[role]=summary
    return result
