# SPDX-License-Identifier: GPL-2.0
"""Time the same move stages on a hosted runner without a guest boot."""
import os
import re
from run import check, clocked, get, loaded, postgres, save, snap

check(os.sched_getaffinity(0) == set(range(4)), '4 vCPU required')
with postgres('0-1') as (client, _, args):
    for i, tag in enumerate(('base', 'phases', 'phases', 'base'), 1):
        label = f'{i}-{tag}'
        timing = 'diag' if tag == 'phases' else tag
        with loaded(tag, label) as (verify, identity):
            client(*args, '-n', '-T', '2')
            verify()
            begin = snap(timing)
            pg, clocks = clocked(lambda: client(*args, '-n', '-T', '8'))
            end = snap(timing)
            identity['after'] = verify()
        check('number of failed transactions: 0 (' in pg, label)
        tx = int(re.search(r'^number of transactions actually processed:\s*(\d+)', pg, re.M)[1])
        tps = float(re.search(r'^tps = ([0-9.]+)', pg, re.M)[1])
        check(tx > 0 and tps > 0, label)
        save(label, dict(label=label, tag=tag, tx=tx, tps=tps, identity=identity,
                         begin=begin, end=end, pg=pg, **clocks))
        print('STAGES', label, tx, tps, flush=True)
check(get('state') == 'disabled', 'cleanup')
