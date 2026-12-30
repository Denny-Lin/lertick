# SPDX-License-Identifier: GPL-2.0
"""Read one kernel profile per short F window on the GitHub runner."""
import contextlib
import os
from pathlib import Path
import re
import signal
import subprocess
import time

from run import check, clocked, get, loaded, postgres, run, save


def spec():
    release = os.uname().release
    check(release.startswith('7.0.'), 'tracer reviewed against Linux 7.0', release)
    names = {
        'queued_spin_lock_slowpath', 'native_queued_spin_lock_slowpath',
        '__pv_queued_spin_lock_slowpath',
    }
    calls = {}
    seen = set()
    for line in Path('/proc/kallsyms').read_text().splitlines():
        address, _, name, *_ = line.split()
        seen.add(name)
        if name in names:
            calls.setdefault(address, name)
    check({'scx_bpf_dsq_move', 'raw_spin_rq_lock_nested'} <= seen,
          'required kernel symbols missing')
    check('0'*16 not in calls, 'hidden lock addresses')
    traceable = set(run(['bpftrace', '-l', 'fentry:*queued_spin_lock_slowpath']).splitlines())
    calls = {addr: name for addr, name in calls.items() if 'fentry:'+name in traceable}
    source = Path('remote/move.bt').read_text()
    if calls:
        source = source.replace('__LOCK_ENTRY__', ','.join('fentry:'+n for n in calls.values()))
        source = source.replace('__LOCK_EXIT__', ','.join('fexit:'+n for n in calls.values()))
    else:
        start = source.index('/* SLOW_START */')
        end = source.index('/* SLOW_END */') + len('/* SLOW_END */')
        source = source[:start]+source[end:]
        for name in ('dsq_start', 'dsq', 'ndsq'):
            source = re.sub(r'^\s*(?:clear\(@'+name+r'\)|delete\(@'+name+r'\[cpu\]\));\n',
                            '', source, flags=re.M)
            source = source.replace('@'+name+'[cpu]', '0')
    Path('result/move.bt').write_text(source)
    Path('result/slowpath.txt').write_text(' '.join(calls.values())+'\n')
    print('SLOWPATH', *calls.values(), flush=True)


@contextlib.contextmanager
def trace(label):
    tracepath = Path('result')/(label+'.trace.jsonl')
    with tracepath.open('xb') as out, (tracepath.parent/(label+'.trace.err')).open('xb') as err:
        p = subprocess.Popen(['stdbuf', '-oL', 'bpftrace', '-q', '-f', 'json',
                              'result/move.bt'], stdout=out, stderr=err)
        try:
            for _ in range(150):
                if b'REMOTE-READY' in tracepath.read_bytes():
                    break
                check(p.poll() is None, 'trace exited', label)
                time.sleep(.1)
            else:
                raise RuntimeError('trace readiness timeout '+label)
            yield
        finally:
            if p.poll() is None:
                p.send_signal(signal.SIGINT)
            try:
                rc = p.wait(timeout=20)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
                raise
            check(rc == 0, 'trace exit', label, rc)


def row(bench, tag, label, args):
    is_profile = tag == 'T'
    with loaded('base', label) as (verify, identity):
        bench(*args, '-n', '-T', '2')
        verify()
        with trace(label) if is_profile else contextlib.nullcontext():
            output, clocks = clocked(lambda: bench(*args, '-n', '-T', '6'))
            verify()
        identity['after'] = verify()
    check('number of failed transactions: 0 (' in output, label, 'pg error')
    n = int(re.search(r'^number of transactions actually processed:\s*(\d+)', output, re.M)[1])
    tps = float(re.search(r'^tps = ([0-9.]+)', output, re.M)[1])
    check(n>0 and tps>0, 'no transactions', label)
    save(label, dict(label=label, tag=tag, identity=identity,
                     tx=n, tps=tps, **clocks, pg=output))
    print('PROFILE', label, n, tps, flush=True)


if __name__ == '__main__':
    check(os.sched_getaffinity(0) == set(range(4)), '4 vCPU required')
    spec()
    for width, order in ((2, 'FTTF'), (4, 'TFFT')):
        with postgres(f'0-{width-1}') as (client, _, pgargs):
            for i, tag in enumerate(order):
                row(client, tag, f'pg{width-1}-{i:02d}-{tag}', pgargs)
    check(get('state') == 'disabled', 'cleanup')
