# SPDX-License-Identifier: GPL-2.0
"""Compare remote calls with the departure guard off and on on one runner."""
from pathlib import Path
import re

from profile import spec, trace
from run import check, clocked, get, loaded, postgres, save, snap

spec()
script = Path('result/move.bt')
src = script.read_text()
needle = '@changed_at_entry[cpu, $ok] += (int64)(@left[cpu]);'
check(src.count(needle) == 1, 'trace source')
src = src.replace(needle, needle + '''
		if (@left[cpu]) {
			@left_ns[cpu, $ok] += (int64)$total;
		}''')
script.write_text(src)
with postgres('0-1') as (client, _, args):
    for i, arm in enumerate(('base', 'departed', 'departed', 'base'), 1):
        label = f'{i}-{arm}'
        with loaded(arm, label) as (verify, identity):
            client(*args, '-n', '-T', '2')
            verify()
            begin = snap(arm)
            with trace(label):
                output, clocks = clocked(lambda: client(*args, '-n', '-T', '6'))
                identity['after'] = verify()
            end = snap(arm)
        check('number of failed transactions: 0 (' in output, label)
        n = int(re.search(r'^number of transactions actually processed:\s*(\d+)', output, re.M)[1])
        tps = float(re.search(r'^tps = ([0-9.]+)', output, re.M)[1])
        check(n > 0 and tps > 0, label)
        save(label, dict(label=label, arm=arm, identity=identity, tx=n, tps=tps,
                         begin=begin, end=end, pg=output, **clocks))
        print('DEPARTURE', label, n, tps, flush=True)
check(get('state') == 'disabled', 'cleanup')
