# SPDX-License-Identifier: GPL-2.0-only
from copy import deepcopy
from itertools import permutations
from study import decode,layout,require,TAGS

for rep in (1,2):
    pairs=list(layout(rep))
    tags=[t for _,t in pairs]
    require(len(dict(pairs))==len(tags)==18 and set(zip(*[iter(tags)]*3))==set(permutations(TAGS)),'balance')

m={1:('pgbench',1),2:('pgbench',1),3:('postgres',3)}
tasks=[dict(tid=i,tgid=g,index=1,pending=100000000,errors=0,
            bins=[[10,10,20000,0,2000],[11,10,30000,0,3000],[80,80,8000000,80,100000],
                  [0,0,0,0,0]]) for i,(_,g) in m.items()]

def parse(rows):
    return decode(dict(start=10,stop=8000000010,id=17,tasks=rows),m,0,8000000011)

a=parse(tasks)
require(a['pgbench'][1]==[22,20,60000,0,3000] and
        a['postgres'][2]==[80,80,8000000,80,100000],'sum and peak')
def invalid(rows,why):
    try:
        parse(rows)
    except ValueError as e:
        require(str(e)==why, 'wrong error')
    else:
        raise AssertionError(why)

invalid(tasks[:-1],'task missing')
invalid(tasks+tasks[:1],'unknown TID')
for key,value,why in [('errors',1,'bad record'),('tgid',3,'bad record'),('index',2,'wake balance'),
                      ('pending',0,'wake balance'),('pending',5,'pending'),('pending',100,'thread totals')]:
    invalid([dict(tasks[0],**{key:value})]+tasks[1:],why)
for i,val in [(2,7999999),(3,81),(3,0),(4,99999),(4,110000)]:
    rows=deepcopy(tasks)
    rows[0]['bins'][2][i]=val
    invalid(rows,'wait totals')
