# SPDX-License-Identifier: GPL-2.0-only
"""Measure native four-vCPU PostgreSQL with and without timing probes."""
from contextlib import contextmanager, nullcontext
import gzip
import json
import math
from pathlib import Path
import re
from statistics import median
import subprocess
import sys
import time

from compare import capacity, raw_samples, require


PG_SECONDS = 20
ARMS = {'FE': 'base', 'EE': 'E', 'FT': 'diag', 'ET': 'E'}
ORDER = ('FE EE ET FT', 'EE FT FE ET', 'FT ET EE FE', 'ET FE FT EE')
PHASES = ('wake', 'activate', 'pick')
F_STAGES = ('scan_regular', 'scan_last', 'move_success', 'move_failed')
FIELDS = ('entries', 'exits', 'sampled', 'kept', 'ns', 'switched', 'lost', 'success', 'nested')


def windows(replica):
    require(replica in (1, 2), 'unexpected runner replica')
    blocks = ORDER if replica == 1 else ORDER[::-1]
    yield from ((f'pg-{i:02d}-{arm}', arm) for i, arm in enumerate(' '.join(blocks).split(), 1))


def wait_line(path, process, expected):
    for _ in range(300):
        require(process.poll() is None, f'observer exited while waiting for {expected}')
        if expected in path.read_text().splitlines():
            return
        time.sleep(.01)
    raise ValueError(f'observer did not print {expected}')


@contextmanager
def observed(label, out):
    path = out / f'{label}.trace'
    with path.open('xb') as stdout, (out / f'{label}.trace.err').open('xb') as stderr:
        process = subprocess.Popen(['./observer', './trace.bpf.o'], stdin=subprocess.PIPE,
                                   stdout=stdout, stderr=stderr)
        try:
            wait_line(path, process, 'ready')

            @contextmanager
            def gate():
                process.stdin.write(b'start\n')
                process.stdin.flush()
                wait_line(path, process, 'started')
                yield
                process.stdin.write(b'stop\n')
                process.stdin.flush()

            yield gate
            require(process.wait(timeout=5) == 0, 'observer collection failed')
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            process.stdin.close()


def run(replica):
    from run import clocked, get, loaded, out, postgres, save, sha, snap

    host = capacity()
    accounting = Path('/proc/sys/kernel/bpf_stats_enabled')
    require(accounting.read_text().strip() == '0' and get('state') == 'disabled', 'runner busy')
    binaries = {tag: sha(f'bin/{tag}/scx_lertick') for tag in ('base', 'diag')}
    sequence = int(get('enable_seq'))
    with postgres('0-3', major=18) as (bench, data, args):
        common = (*args, '-n', '--exit-on-abort')
        for label, arm in windows(replica):
            tag = ARMS[arm]
            with loaded(tag, label) as (verify, info):
                bench(*common, '-T', '2')
                if tag != 'E':
                    require(info['sha'] == binaries[tag], 'loaded executable changed')
                verify()
                phase = observed(label, out) if arm.endswith('T') else nullcontext(nullcontext)
                with phase as gate:
                    before = snap(tag)
                    with gate():
                        pg, clock = clocked(lambda: bench(*common, '-T', str(PG_SECONDS), '-l',
                                                          '--sampling-rate=0.10', f'--log-prefix={label}'))
                    after = snap(tag)
                info['after'] = verify()
            raw_samples(data, label, out)
            save(label, dict(arm=arm, pg=pg, clock=clock, before=before, after=after, loader=info))
            print('WINDOW', label, flush=True)
    require(capacity() == host and int(get('enable_seq')) == sequence + 8 and
            get('state') == 'disabled' and accounting.read_text().strip() == '0', 'runner cleanup or reload')
    save('complete', dict(replica=replica, host=host, sequence=sequence, binaries=binaries))


def read_trace(body, wall, tx):
    lines = body.splitlines()
    require(len(lines) == 18 and lines[3:5] == ['ready', 'started'], 'observer protocol')
    active = {}
    for phase, line in zip(PHASES, lines[:3], strict=True):
        match = re.fullmatch(rf'phase {phase} (0|1)', line)
        require(match, 'wrong observer phase flags')
        active[phase] = match[1] == '1'
    interval = re.fullmatch(r'interval_ns (\d+)', lines[5])
    require(active['wake'] and interval and abs(int(interval[1]) / 10**9 - wall) < .50, 'observer bracket')
    results = {}
    for i, phase in enumerate(PHASES):
        rows = []
        for cpu, line in enumerate(lines[6 + i*4:10 + i*4]):
            match = re.fullmatch(rf'row {phase} {cpu} ((?:\d+ ){{8}}\d+)', line)
            require(match, 'wrong observer phase or CPU')
            rows.append(list(map(int, match[1].split())))
        totals = dict(zip(FIELDS, map(sum, zip(*rows, strict=True)), strict=True))
        if not active[phase]:
            require(not any(totals.values()), 'inactive observer produced data')
            results[phase] = dict(totals, available=False, reason='not attached')
            continue
        n, exits, sample, keep, ns, switched, lost, ok, nested = totals.values()
        require(abs(n - exits) <= max(8, .01*n) and
                keep + switched + lost <= sample <= n and sample - keep <= max(4, .02*sample) and
                ok <= exits and nested <= n and bool(ns) == bool(keep), f'incomplete {phase} samples {totals}')
        if n <= 1000 or keep < 100:
            require(phase != 'wake', 'insufficient wake timings')
            results[phase] = dict(totals, available=False, reason='insufficient samples')
            continue
        require(.005*n <= sample <= .03*n, f'unexpected {phase} sampling fraction')
        results[phase] = dict(totals, available=True, calls_per_tx=n/tx, elapsed_us_per_tx=ns/keep*n/tx/1000)
    return results


def read_cost(before, after, tx):
    require(before.keys() == after.keys() == {'stats', 'fc_cost'}, 'missing timing map')
    a, b = before['fc_cost'], after['fc_cost']
    require(a['id'] == b['id'] > 0 and len(a['data']) == len(b['data']) == 4, 'wrong timing map')
    differences = []
    for x, y in zip(a['data'], b['data'], strict=True):
        require(len(x) == len(y) == 48 and all(0 <= first <= last < 2**64
                for first, last in zip(x, y, strict=True)), 'wrong timing counters')
        differences.append([last-first for first, last in zip(x, y, strict=True)])
    sums = list(map(sum, zip(*differences, strict=True)))
    require(not any(sums[k] for k in range(48) if k % 16 >= 4), 'unexpected BPF timing bucket')
    result = {}
    for i, stage in enumerate(F_STAGES):
        calls, samples, ns = sums[i], sums[16+i], sums[32+i]
        require(0 <= samples <= calls and (ns > 0) == (samples > 0), 'invalid sampled BPF interval')
        boundary = 0 if not calls else ns/samples*calls/tx/1000 if samples >= 100 else None
        result[stage] = dict(calls=calls, samples=samples, ns=ns, calls_per_tx=calls/tx, elapsed_us_per_tx=boundary)
    for family, stages in (('scan_total', F_STAGES[:2]), ('move_total', F_STAGES[2:])):
        calls, samples, ns = (sum(result[stage][field] for stage in stages)
                              for field in ('calls', 'samples', 'ns'))
        require(samples >= 500 and .005*calls <= samples <= .03*calls, 'invalid scan or move sampling fraction')
        values = [result[stage]['elapsed_us_per_tx'] for stage in stages]
        total = sum(values) if None not in values else ns/samples*calls/tx/1000
        result[family] = dict(calls=calls, samples=samples, ns=ns, calls_per_tx=calls/tx,
                              elapsed_us_per_tx=total, method='pooled' if None in values else 'stratified')
    return result


def unique(pattern, body):
    values = re.findall(pattern, body, re.M)
    require(len(values) == 1, f'missing or duplicate {pattern}')
    return values[0]


def read_window(path, label, arm, sequence, binaries, cost_reader=read_cost, kernel_probes=True):
    data = json.loads((path / f'{label}.json').read_text())
    pg, load, clock = (data[key] for key in ('pg', 'loader', 'clock'))
    require(data['arm'] == arm and load['seq'] == sequence, 'window identity')
    tag = ARMS[arm]
    if tag != 'E':
        require(load['sha'] == binaries[tag] and load['before'] and load['after'] and
                'EXIT: unregistered from user space' in (path / f'{label}.loader').read_text(errors='replace'),
                'benchmark loader identity or exit')
        a, b = (data[key]['stats'] for key in ('before', 'after'))
        require(a['id'] == b['id'] > 0 and len(a['data']) == len(b['data']) == 36, 'scheduler stats shape')
        require(all(len(x) == len(y) == 1 and 0 <= x[0] <= y[0] < 2**64
                    for x, y in zip(a['data'], b['data'], strict=True)) and
                sum(y[0] - x[0] for x, y in zip(a['data'][4:8], b['data'][4:8], strict=True)) > 0,
                'invalid scheduler stats interval')
    else:
        require(not data['before'] and not data['after'] and load['after'] is None, 'EEVDF loaded another scheduler')
    require(len(re.findall(r'^pgbench \(18\.\d+(?:[. )])', pg, re.M)) == 1, 'unexpected PostgreSQL major')
    for field, expected in (('duration', f'{PG_SECONDS} s'), ('transaction type', '<builtin: select only>'),
                            ('scaling factor', '10'), ('number of clients', '16'), ('number of threads', '4')):
        require(unique(rf'^{field}:\s+(.+)$', pg) == expected, f'wrong {field}')
    tx = int(unique(r'^number of transactions actually processed:\s+(\d+)$', pg))
    tps = float(unique(r'^tps = (\d+(?:\.\d+)?) ', pg))
    require(unique(r'^number of failed transactions:\s+(\d+) ', pg) == '0' and tx > 0 and
            tps > 0 and abs(tx/tps-PG_SECONDS) < 1.5, 'bad PostgreSQL result')
    with gzip.open(path / f'{label}.samples.gz', 'rb') as stream:
        samples = sorted(int(line.split()[2]) for line in stream)
    require(.08*tx < len(samples) < .12*tx and samples[0] >= 0, 'invalid latency sample')
    wall = clock['wall']
    require(PG_SECONDS-.2 <= wall <= PG_SECONDS+3 and clock['hz'] > 0 and len(clock['a']) == len(clock['b']) == 8,
            'inconsistent window clock or CPU accounting')
    diff = [b-a for a, b in zip(clock['a'], clock['b'], strict=True)]
    require(all(diff[k] >= 0 for k in (0, 1, 2, 3, 5, 6, 7)), 'decreasing CPU accounting')
    scale = 10**6/(clock['hz']*tx)
    result = dict(arm=arm, tx=tx, tps=tps, p99=samples[math.ceil(.99*len(samples))-1],
                  p999=samples[math.ceil(.999*len(samples))-1], system_us=diff[2]*scale,
                  steal_us=diff[7]*scale)
    require(result['p99'] > 0, 'invalid latency quantile')
    if kernel_probes and arm.endswith('T'):
        result['kernel'] = read_trace((path / f'{label}.trace').read_text(), wall, tx)
    if arm == 'FT':
        result['f'] = cost_reader(data['before'], data['after'], tx)
    return result


def read(replica, path):
    completion = json.loads((path / 'complete.json').read_text())
    require(completion['replica'] == replica and completion['host']['cpus'] == list(range(4)), 'wrong runner')
    manifest = (path / 'hashes').read_text()
    binaries = {tag: unique(rf'^([0-9a-f]{{64}})  bin/{tag}/scx_lertick$', manifest) for tag in ('base', 'diag')}
    require(completion['binaries'] == binaries and len(set(binaries.values())) == 2, 'wrong build receipts')
    require({p.stem for p in path.glob('pg-*.json')} == {label for label, _ in windows(replica)},
            'missing or extra windows')
    seq = completion['sequence']
    rows = []
    for label, arm in windows(replica):
        seq += ARMS[arm] != 'E'
        rows.append(read_window(path, label, arm, seq, binaries))
    medians = {arm: {field: median(r[field] for r in rows if r['arm'] == arm)
                     for field in ('tps', 'p99', 'p999', 'system_us', 'steal_us')} for arm in ARMS}
    paired = {}
    for first, second in (('FE', 'EE'), ('FT', 'FE'), ('ET', 'EE')):
        deltas = {key: [] for key in ('tps', 'p99', 'p999')}
        for i in range(0, len(rows), 4):
            block = {r['arm']: r for r in rows[i:i+4]}
            for key, values in deltas.items():
                values.append(math.log(block[first][key] / block[second][key]))
        paired[f'{first}/{second}'] = {key: {'median_pct': 100*math.expm1(median(values)),
                                             'block_pct': [100*math.expm1(v) for v in values]}
                                      for key, values in deltas.items()}
    observed_rows = [r for r in rows if r['arm'].endswith('T')]
    common_phases = [phase for phase in PHASES if all(r['kernel'][phase]['available'] for r in observed_rows)]
    return dict(host=completion['host'], rows=rows, medians=medians, paired=paired, common_phases=common_phases)


def selftest():
    for replica in (1, 2):
        order = [arm for _, arm in windows(replica)]
        require(len(order) == 16 and all(order.count(arm) == 4 for arm in ARMS), 'bad layout')
    body = 'phase wake 1\nphase activate 0\nphase pick 0\nready\nstarted\ninterval_ns 20000200000\n'
    for phase in PHASES:
        for cpu in range(4):
            values = '6400 6400 100 100 10000 0 0 6000 0' if phase == 'wake' else '0 0 0 0 0 0 0 0 0'
            body += f'row {phase} {cpu} {values}\n'
    require(read_trace(body, 20, 25600)['wake']['elapsed_us_per_tx'] == .1, 'bad rate')
    require(read_trace(body.replace('phase pick 0', 'phase pick 1'), 20, 25600)
            ['pick']['reason'] == 'insufficient samples', 'unexercised optional probe')
    for mutation in (body.replace('row wake 1', 'row wake 0'), body.replace('6400 6400 100 100', '6400 6400 100 90'),
                     body.replace('20000200000', '22000200000'),
                     body.replace('6400 6400 100 100', '6400 6400 6400 6400')):
        try:
            read_trace(mutation, 20, 25600)
        except ValueError:
            continue
        raise ValueError('invalid observer control passed')
    counters = [0]*48
    for i, (calls, sample, ns) in enumerate(((128000, 2000, 400000), (640, 10, 1000),
                                             (64000, 1000, 600000), (6400, 100, 10000))):
        counters[i], counters[16+i], counters[32+i] = calls, sample, ns
    start = dict(stats={}, fc_cost=dict(id=1, data=[[0]*48 for _ in range(4)]))
    end = dict(stats={}, fc_cost=dict(id=1, data=[counters, *start['fc_cost']['data'][1:]]))
    cost = read_cost(start, end, 64000)
    require(cost['scan_total']['method'] == 'pooled' and cost['scan_last']['elapsed_us_per_tx'] is None and
            cost['move_total']['method'] == 'stratified' and
            math.isclose(cost['move_total']['elapsed_us_per_tx'], .61), 'incorrect F stage reduction')


if __name__ == '__main__':
    if sys.argv[1:] == ['selftest']:
        selftest()
    else:
        cmd, value = sys.argv[1:3]
        if cmd == 'run':
            run(int(value))
        elif cmd == 'read':
            print(json.dumps(read(int(value), Path(sys.argv[3])), indent=2, sort_keys=True))
        else:
            raise ValueError('unknown mode')
