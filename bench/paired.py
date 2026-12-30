# SPDX-License-Identifier: GPL-2.0
from run import *

trial=Path('bench/arm').read_text().strip()
check(os.sched_getaffinity(0)==set(range(4)), '4 vCPU required')
print('PAIRING',trial,os.uname().machine,os.uname().release)
# Four adjacent opposite-order pairs, two extra baseline copies, native bookends.
order='E A A A B B A B A A B E'.split()
for cores in ['0-1','0-3']:
    with postgres(cores) as client:
        for i,arm in enumerate(order):
            tag={'E':'E','A':'base','B':trial}[arm]
            measure(tag,f'pg{cores[-1]}-{i:02d}-{tag}',6,client)
print('FINISHED',get('state'))
