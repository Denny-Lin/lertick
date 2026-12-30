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
    required = {'rawtracepoint:contention_begin', 'rawtracepoint:contention_end'}
    names = set(run(['bpftrace', '-l', 'rawtracepoint:contention_*']).splitlines())
    check(required <= names, 'contention tracepoints unavailable', sorted(names))
    Path('result/move.bt').write_text(Path('remote/move.bt').read_text())
    Path('result/slowpath.txt').write_text('rawtracepoint:contention_begin/end\n')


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
