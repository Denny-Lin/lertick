# SPDX-License-Identifier: GPL-2.0
"""One independently hosted run per candidate, architecture and repeat."""
import sys
import os
from run import check, get, measure, postgres

trial, repetition = sys.argv[1:]
check(trial in ('snapshot', 'prefwalk', 'wordloop', 'splitwalk', 'departed', 'foundarg', 'stackkey', 'shiftarg', 'chargearg', 'blockwalk', 'blockcall', 'barrierreg', 'mapreuse') and repetition in ('1', '2'),
      'invalid experiment')
check(os.sched_getaffinity(0) == set(range(4)), '4 vCPU required')
print('RUNNER', trial, repetition, os.uname().machine, os.uname().release)
# EEVDF bookends, a first F/F comparison and four opposite-order pairs.
orders = ('E A A A B B A B A A B E', 'E A A B A A B A B B A E')
for width in (2, 4):
    order = orders[(int(repetition) - 1 + (width == 4)) % len(orders)].split()
    with postgres(f'0-{width-1}') as client:
        for i, arm in enumerate(order):
            tag = {'E': 'E', 'A': 'base', 'B': trial}[arm]
            measure(tag, f'pg{width-1}-{i:02d}-{tag}', 6, client)
check(get('state') == 'disabled', 'cleanup')
print('FINISHED disabled')
