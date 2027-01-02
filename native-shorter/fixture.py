# SPDX-License-Identifier: GPL-2.0-only
"""Mock depth hints only during the selection call in pressure sequences."""
from pathlib import Path
import sys

def one(s,a,b):
    if s.count(a)!=1:
        raise ValueError(a)
    return s.replace(a,b)

folder=Path(sys.argv[1])
s=Path('replay/cw-check.c').read_text()
header='static s32 scx_bpf_dsq_nr_queued(u64 id)\n{'
s=one(s,header,'static int fake_depth;\n'+header+'''
	if (fake_depth == -1 && id == PREFERRED_DSQ(2))
		return -2;
	if (fake_depth == -2 && id == PREFERRED_DSQ(0))
		return -2;
	if (fake_depth == 1 && (id >> 32) == 2)
		return id == PREFERRED_DSQ(0) ? 1 : 0;''')
(folder/'cw-check.c').write_text(s)

# Run the same forced misses with fixed old-CPU and handling-CPU hints.
# All actual queue reads outside the wake choice still see the real members.
for pressure in (0,1):
    text=Path('replay/wrong-long.c').read_text()
    text=one(text,'host_idle = end;', 'host_idle = -1;')
    text=one(text,'offer = sync_wake(w, 0, t, count);',
             f'''s32 old = t->cpu; (void)old;
			fake_depth = {pressure};
			offer = sync_wake(w, 0, t, count);
			fake_depth = 0;''')
    trial=pressure and folder.name=='shorter'
    text=one(text,'offer == (tried ? end : 0)', 'offer == (tried ? old : 0)' if trial else 'offer == 0')
    text=one(text,'idle += tried;', 'changes += offer != 0;\n\t\t\tidle += tried;')
    text=one(text,'int offer = -1;', 'int offer = -1, changes = 0;')
    text=one(text,'CHECK_ID(CK_SETUP, !host_errors && !host_dfl_calls);',
        'CHECK_ID(CK_SETUP, !host_errors && !host_dfl_calls);\n'
        '\tCHECK_ID(63, host_gets == host_puts);\n'
        '\tif (first && mode == LERTICK_SELECT_LEARN)\n'
        '\t\tCHECK_ID(64, changes == ' + ('2051' if trial else '0') + ');')
    (folder/f'miss{pressure}.c').write_text(text)
