# SPDX-License-Identifier: GPL-2.0-only
"""Only the trial replay's placement expectations change."""
from pathlib import Path
import sys

def replace_once(s,before,after):
    if s.count(before)!=1:
        raise ValueError(before)
    return s.replace(before,after)

folder=Path(sys.argv[1])
s=Path('replay/cw-check.c').read_text()
for old,new in [
    ('sync_wake(w, 0, p, seq[i].nv) == 0);',
     'sync_wake(w, 0, p, seq[i].nv) == (seq[i].arm == ARM_ALT ? 1 : 0));'),
    ('sync_wake(w, 0, p, nv) == 0);',
     'sync_wake(w, 0, p, nv) == (seq[6+i].arm == ARM_ALT ? 1 : 0));'),
    ('sync_wake(w, 0, p, 106) == 0);','sync_wake(w, 0, p, 106) == 1);'),
    ('sync_wake(w, 0, p, 111) == 0 && tried','sync_wake(w, 0, p, 111) == 1 && tried'),
    ('{ 102, -1, 0 },\t\t\t/* event 5','{ 102, -1, 1 },\t\t\t/* event 5'),
    ('{ 104, -1, 0 },\t\t\t/* event 9','{ 104, -1, 3 },\t\t\t/* event 9'),
    ('if (cpu == 0) {\n\t\t\t/* busy CPU 0:', 'if (wrong_in[e].idle < 0) {\n\t\t\t/* no idle offer:'),
]:
    s=replace_once(s,old,new)
if folder.name!='base':
    (folder/'cw-check.c').write_text('/* Trial: an idle miss picks the existing CPU. Events 5 and 9 keep the original dispatch order. */\n'+s)

def miss_cycle(trial):
    text=Path('replay/wrong-long.c').read_text()
    text=replace_once(text,'host_idle = end;', 'host_idle = -1;')
    if trial:
        text=replace_once(text,'offer = sync_wake', 's32 old = t->cpu;\n\t\t\toffer = sync_wake')
    text=replace_once(text,'offer == (tried ? end : 0)',
                      'offer == (tried ? old : 0)' if trial else 'offer == 0')
    text=replace_once(text,'idle += tried;', 'changes += offer != 0;\n\t\t\tidle += tried;')
    text=replace_once(text,'int offer = -1;', 'int offer = -1, changes = 0;')
    return replace_once(text,'CHECK_ID(CK_SETUP, !host_errors && !host_dfl_calls);',
        'CHECK_ID(CK_SETUP, !host_errors && !host_dfl_calls);\n'
        '\tCHECK_ID(63, host_gets == host_puts);\n'
        '\tif (first && mode == LERTICK_SELECT_LEARN)\n'
        '\t\tCHECK_ID(64, changes == ' + ('2051' if trial else '0') + ');')

(folder/'miss-long.c').write_text(miss_cycle(folder.name=='reuse'))
