# SPDX-License-Identifier: GPL-2.0-only
"""Read joint CPU paths. Validate every thread before pooling by role."""
from compare import require

GROUPS = ('unknown', 'first', 'same', 'changed')
PATHS = {0:'stay', 3:'return', 5:'follow', 6:'redirect', 7:'third'}


def split(receipt,membership,client):
    remain = membership.copy()
    out = {k:{'route':[0]*64, 'late':[0]*64} for k in ('postgres','pgbench')}
    for t in receipt['tasks']:
        require(t['tid'] in remain, 'route thread')
        role,tgid = remain.pop(t['tid'])
        require(t['tgid']==tgid and t['client']==client and
                (client==tgid)==(role=='pgbench'), 'route group')
        a,b = t['route'],t['late']
        others = [t['unknown_run'],t['unknown_late']]
        require(len(a)==len(b)==64 and all(type(n) is int and n>=0 for n in a+b+others),
                'route bounds')
        require(all(y<=x and (not x or i%8 in PATHS) for i,(x,y) in enumerate(zip(a,b))),
                'route encoding')
        require(sum(a)==t['known_cpu'] and max(others)<=t['wait'][0]-sum(a), 'route total')
        require(sum(a[16:32])<=1+sum(a[:16]) and
                (not sum(a[32:]) or sum(a[16:32])), 'sender history')
        for bit,name,extra in [(1,'target_change',0),(2,'run_change',others[0]),(4,'net_change',0)]:
            require(sum(x for i,x in enumerate(a) if i & bit)+extra==t[name], 'route '+name)
        require(sum(b)+others[1]==sum(t['wait'][103:]), 'route late')
        for key in ('route','late'):
            for i,x in enumerate(t[key]):
                out[role][key][i]+=x
    require(not remain, 'missing route thread')
    return out
