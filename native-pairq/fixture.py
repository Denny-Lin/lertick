# SPDX-License-Identifier: GPL-2.0-only
"""Keep every original assertion. Relabel expected queue IDs for paired builds only."""
import sys
from pathlib import Path

dest = Path(sys.argv[1])
for name, routes in [('cw-check.c', [('3','2',1), ('1','0',1), ('cpu','(cpu / 2) * 2',2)]),
                     ('wrong-long.c', [('offer','(offer / 2) * 2',1)])]:
    s = (Path('replay')/name).read_text()
    if dest.name != 'base':
        for old,new,count in routes:
            token = 'PREFERRED_DSQ(' + old + ')'
            if s.count(token) != count:
                raise ValueError(token)
            s = s.replace(token, 'PREFERRED_DSQ(' + new + ')')
    (dest/name).write_text(s)
