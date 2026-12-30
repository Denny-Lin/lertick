# SPDX-License-Identifier: GPL-2.0
"""Recover exactly one split column header in the archived run. No row edits."""
import hashlib
import subprocess
import sys
from pathlib import Path

def require(ok, message):
    if not ok:
        raise ValueError(message)

old = Path('previous/serial.log').read_bytes()
require(hashlib.sha256(old).hexdigest() ==
        '79af16bb3dcced554d52926f345e2374ecea5da5d417afee9cc3a9f842c15f2a', 'unexpected archive')
raw = old.decode()
broken = 'overshoot_ns f[  414.618634] reboot: Power down\nlags\n'
require(raw.count(broken)==1, 'not the recorded break')
fixed = raw.replace(broken,'overshoot_ns flags\n')
require(raw[raw.index(broken)+len(broken):] == fixed[fixed.rindex(' flags\n')+7:],
        'numeric rows changed')
out = Path('checked')
out.mkdir()
tmp = Path('validation-input.log')
def run(data):
    tmp.write_text(data)
    return subprocess.run([sys.executable, 'guest/report.py', str(tmp)],
                          capture_output=True, text=True, timeout=15)

good = run(fixed)
require(good.returncode==0,good.stderr)
table = good.stdout.splitlines()
require(len(table)==81,'not 80 rows')
require(table[:-1]==Path('previous/shares.tsv').read_text().splitlines(), 'first 79 rows')
require(table[-1].startswith('E\t8\tmixed\t24\t'), 'last group')
(out/'shares.tsv').write_text(good.stdout)
(out/'header-change.txt').write_text(repr(broken)+' -> '+repr('overshoot_ns flags\n')+'\n')
# Check the reader's exit status, including a failure on the very last block.
def bad(name, data, reason):
    p=run(data)
    require(p.returncode==1 and reason in p.stderr, (name,p.returncode,p.stderr[-300:]))
    print(name, 'rejected', reason)
bad('original interleaved shutdown',raw,'columns')
t=fixed.splitlines(keepends=True)
i=next(i for i,l in enumerate(t) if l.startswith('WINDOW E 8 mixed'))+3
bad('missing final worker',''.join(t[:i+23]+t[i+24:]),'zip()')
bad('extra worker',''.join(t[:i+24]+[t[i+23]]+t[i+24:]),'workers')
for name, field, value, error in [('zero service',20,'0','no progress'),
                                  ('wrong checkpoint',19,'1','checkpoint'),
                                  ('wrong nice',3,'6','invalid'),
                                  ('bad mask',4,'7','worker'),
                                  ('missed first',12,'3600000000','miss'),
                                  ('duplicate tid',1,t[i+1].split()[1],'duplicate')]:
    cols=t[i].split()
    require(cols[field]!=value,name)
    cols[field]=value
    bad(name,''.join(t[:i]+[' '.join(cols)+'\n']+t[i+1:]),error)
print('All 80 groups decoded. First 79 match. Nine negative checks passed.')
