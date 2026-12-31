# SPDX-License-Identifier: GPL-2.0
"""One independently hosted run per candidate, architecture and repeat."""
import sys
import os
from pathlib import Path
from run import check, get, measure, postgres

check(len(sys.argv) in (3, 4), 'expected trial, replica, and optional duration')
trial, repetition = sys.argv[1:3]
duration_arg = sys.argv[3] if len(sys.argv) == 4 else '6'
check(duration_arg in ('6', '30'), 'invalid duration')
seconds = int(duration_arg)
check(trial in ('snapshot', 'prefwalk', 'wordloop', 'splitwalk', 'departed', 'foundarg', 'stackkey', 'shiftarg', 'chargearg', 'blockwalk', 'blockcall', 'barrierreg', 'mapreuse', 'priorcpu', 'maskedsync') and repetition in ('1', '2'),
      'invalid experiment')
check(os.sched_getaffinity(0) == set(range(4)), '4 vCPU required')
if trial in ("priorcpu", "maskedsync"):
    check(Path("/sys/devices/system/cpu/possible").read_text().strip() == "0-3",
          "native full mask must cover all possible CPUs")
print('RUNNER', trial, repetition, os.uname().machine, os.uname().release)
print('PG-SECONDS', seconds)
# EEVDF bookends, a first F/F comparison and four opposite-order pairs.
orders = ('E A A A B B A B A A B E', 'E A A B A A B A B B A E')
for width in (2, 4):
    order = orders[(int(repetition) - 1 + (width == 4)) % len(orders)].split()
    with postgres(f'0-{width-1}') as client:
        for i, arm in enumerate(order):
            tag = {'E': 'E', 'A': 'base', 'B': trial}[arm]
            measure(tag, f'pg{width-1}-{i:02d}-{tag}', seconds, client)
check(get('state') == 'disabled', 'cleanup')
print('FINISHED disabled')
