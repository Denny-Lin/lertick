# SPDX-License-Identifier: GPL-2.0-only
"""Measure detailed scan and move costs in paired native four-vCPU windows."""
import json
import math
from pathlib import Path
from statistics import median
import sys

from compare import capacity, raw_samples, require
from experiment import ARMS, PG_SECONDS, read_window, unique


STAGES = (
    'scan_regular', 'scan_last', 'move_found_success', 'move_found_failed',
    'lookup_empty', 'lookup_head', 'lookup_error', 'check_valid', 'check_unsure',
    'move_local', 'move_remote', 'move_other', 'move_kernel_failed',
)


def windows(replica):
    require(replica in (1, 2), 'unexpected runner replica')
    for pair in range(6):
        order = ('FE', 'FT') if (replica + pair) % 2 else ('FT', 'FE')
        for i, arm in enumerate(order):
            yield f'pg-{2 * pair + i + 1:02d}-{arm}', arm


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
                require(info['sha'] == binaries[tag], 'loaded executable changed')
                verify()
                before = snap(tag)
                pg, clock = clocked(lambda: bench(*common, '-T', str(PG_SECONDS), '-l',
                                                  '--sampling-rate=0.10', f'--log-prefix={label}'))
                after = snap(tag)
                info['after'] = verify()
            raw_samples(data, label, out)
            save(label, dict(arm=arm, pg=pg, clock=clock, before=before, after=after, loader=info))
            print('WINDOW', label, flush=True)
    require(capacity() == host and int(get('enable_seq')) == sequence + 12 and
            get('state') == 'disabled' and accounting.read_text().strip() == '0', 'runner cleanup or reload')
    save('complete', dict(replica=replica, host=host, sequence=sequence, binaries=binaries))


def read_cost(before, after, tx):
    require(before.keys() == after.keys() == {'stats', 'fc_cost'}, 'missing timing map')
    a, b = before['fc_cost'], after['fc_cost']
    require(a['id'] == b['id'] > 0 and len(a['data']) == len(b['data']) == 4, 'wrong timing map')
    sums = [0] * 48
    for x, y in zip(a['data'], b['data'], strict=True):
        require(len(x) == len(y) == len(sums), 'wrong timing row shape')
        for k, (first, last) in enumerate(zip(x, y, strict=True)):
            require(type(first) is type(last) is int and 0 <= first <= last < 2**64, 'wrong timing counters')
            sums[k] += last - first
    require(not any(v for k, v in enumerate(sums) if k % 16 >= len(STAGES)), 'unexpected timing slot')
    result = {}
    for i, stage in enumerate(STAGES):
        calls, samples, ns = sums[i], sums[16 + i], sums[32 + i]
        require(samples <= calls and bool(ns) == bool(samples), f'bad sample counts in {stage}')
        if samples >= 100:
            require(.005 * calls <= samples <= .03 * calls, f'bad sampling rate in {stage}')
        elapsed = 0 if not calls else ns / samples * calls / tx / 1000 if samples >= 100 else None
        result[stage] = dict(calls=calls, samples=samples, ns=ns,
                             calls_per_tx=calls / tx, elapsed_us_per_tx=elapsed)

    # Snapshots of different slots are not atomic, even on one CPU.
    count = {stage: row['calls'] for stage, row in result.items()}
    require(abs(count['lookup_head'] - count['check_valid'] - count['check_unsure']) <= 8,
            'head lookup and check totals disagree')
    require(abs(count['move_found_success'] - count['move_local'] -
                count['move_remote'] - count['move_other']) <= 8, 'successful move totals disagree')
    require(count['move_kernel_failed'] <= count['move_found_failed'] + 8,
            'kernel failures exceed all move failures')
    for name in ('scan_regular', 'lookup_empty', 'lookup_head', 'check_valid', 'move_local'):
        require(result[name]['samples'] >= 500, f'insufficient {name} timing samples')
    return result


def read(replica, path):
    done = json.loads((path / 'complete.json').read_text())
    require(done['replica'] == replica and done['host']['cpus'] == list(range(4)), 'wrong runner identity')
    manifest = (path / 'hashes').read_text()
    binaries = {tag: unique(rf'^([0-9a-f]{{64}})  bin/{tag}/scx_lertick$', manifest) for tag in ('base', 'diag')}
    require(done['binaries'] == binaries and len(set(binaries.values())) == 2, 'wrong build receipts')
    schedule = list(windows(replica))
    require({p.stem for p in path.glob('pg-*.json')} == {label for label, _ in schedule},
            'missing or extra windows')
    rows = [read_window(path, label, arm, done['sequence'] + i, binaries, read_cost, kernel_probes=False)
            for i, (label, arm) in enumerate(schedule, 1)]
    ratios = {metric: [] for metric in ('tps', 'p99', 'p999')}
    for first, second in zip(rows[::2], rows[1::2], strict=True):
        pair = {row['arm']: row for row in (first, second)}
        for metric, values in ratios.items():
            values.append(math.log(pair['FT'][metric] / pair['FE'][metric]))
    paired = {metric: dict(median_pct=100 * math.expm1(median(values)),
                           pair_pct=[100 * math.expm1(v) for v in values])
              for metric, values in ratios.items()}
    return dict(host=done['host'], rows=rows, probe_effect=paired)


def selftest():
    a = list(windows(1))
    b = list(windows(2))
    require(len(a) == len(b) == 12 and all(x[1] != y[1] for x, y in zip(a, b, strict=True)), 'bad pairing')
    counts = (64000, 0, 64000, 0, 64000, 64000, 0, 64000, 0, 32000, 32000, 0, 0)
    counters = [0] * 48
    for i, calls in enumerate(counts):
        counters[i], counters[16 + i], counters[32 + i] = calls, calls//64, calls//64 * (i + 1) * 100
    zero = [[0] * 48 for _ in range(4)]
    before = dict(stats={}, fc_cost=dict(id=1, data=zero))
    after = dict(stats={}, fc_cost=dict(id=1, data=[counters, *zero[1:]]))
    report = read_cost(before, after, 64000)
    require(report['lookup_empty']['elapsed_us_per_tx'] == .5 and
            report['move_local']['elapsed_us_per_tx'] == .5 and
            report['move_remote']['elapsed_us_per_tx'] == .55, 'incorrect breakdown')
    for slot, delta, expected in ((5, 10, 'lookup and check'), (9, 10, 'successful move'),
                                  (12, 10, 'kernel failures'), (15, 1, 'unexpected timing slot'),
                                  (16, 63000, 'bad sampling rate')):
        counters[slot] += delta
        try:
            read_cost(before, after, 64000)
        except ValueError as error:
            require(expected in str(error), 'wrong negative control check')
        else:
            raise ValueError('negative control unexpectedly passed')
        counters[slot] -= delta


if __name__ == '__main__':
    if sys.argv[1:] == ['selftest']:
        selftest()
    elif sys.argv[1] == 'run':
        run(int(sys.argv[2]))
    elif sys.argv[1] == 'read':
        print(json.dumps(read(int(sys.argv[2]), Path(sys.argv[3])), indent=2, sort_keys=True))
    else:
        raise ValueError('unknown mode')
