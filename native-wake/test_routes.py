# SPDX-License-Identifier: GPL-2.0-only
import copy
from routes import split
from compare import require


def item(tid, tg):
    a,b = [0]*64,[0]*64
    for i in (0,21,43,54,63,61):
        a[i] = 1
    b[21] = b[54] = 1
    wait = [7,0,0]+[0]*1280
    wait[3] = 4
    wait[103] = 3
    return dict(tid=tid,tgid=tg,client=10,route=a,late=b,unknown_run=1,unknown_late=1,
                known_cpu=6,target_change=4,run_change=4,net_change=4,wait=wait)


roles = {11:('pgbench',10),10:('pgbench',10),20:('postgres',20)}
good = dict(tasks=[item(11,10),item(20,20),item(10,10)])
r=split(good,roles,10)
require(r['pgbench']['route'][61]==2 and r['postgres']['late'][54]==1 and
        sum(r['pgbench']['route'])==12 and sum(r['postgres']['late'])==2, 'role totals')


def reject(reason,edit):
    data=copy.deepcopy(good)
    edit(data['tasks'][0])
    try:
        split(data,roles,10)
    except ValueError as exc:
        require(str(exc)==reason, 'unrelated rejection')
    else:
        raise ValueError('accepted '+reason)


for key in ('target_change','net_change','run_change'):
    reject('route '+key,lambda t:t.update({key:5}))
reject('route group',lambda t:t.update(client=11))
reject('route thread',lambda t:t.update(tid=55))
reject('route bounds',lambda t:t['route'].pop())
reject('route bounds',lambda t:t['route'].__setitem__(5,-1))
reject('route encoding',lambda t:t['late'].__setitem__(43,2))
reject('route encoding',lambda t:t['route'].__setitem__(1,1))
reject('route total',lambda t:t.update(unknown_late=2))
reject('route total',lambda t:t.update(known_cpu=5))
reject('route late',lambda t:t.update(unknown_late=0))
reject('sender history',lambda t:[a.__setitem__(37,a[21]) or a.__setitem__(21,0)
                                  for a in (t['route'],t['late'])])
print('joint path counts and 13 invalid receipts checked')
