# SPDX-License-Identifier: GPL-2.0-only
"""Compare unchanged F and EEVDF directly on a four-vCPU runner."""
import argparse
import gzip
import json
import math
import os
from pathlib import Path
import re
import shutil
from statistics import median


F, E = 'base', 'E'
METRICS = {'tps': 1, 'p99': -1, 'p999': -1}
SECONDS = 30


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def pairs(replica):
    for block in range(3):
        forward = (replica + block) % 2 == 1
        first, second = (E, F) if forward else (F, E)
        yield first, first
        yield second, second
        for _ in range(2):
            yield first, second
            yield second, first


def windows(replica):
    return [(f'pg-{i:02d}-{arm}', arm)
            for i, arm in enumerate((arm for pair in pairs(replica) for arm in pair), 1)]


def capacity():
    require(os.sched_getaffinity(0) == set(range(4)), 'runner affinity must be CPUs 0–3')
    syscpu = Path('/sys/devices/system/cpu')
    for name in ('online', 'possible'):
        require((syscpu / name).read_text().strip() == '0-3', f'runner {name} CPUs')
    require(os.sched_getscheduler(0) == os.SCHED_OTHER, 'driver must have normal Linux policy')
    root = Path('/sys/fs/cgroup')
    records = Path('/proc/self/cgroup').read_text().splitlines()
    require(len(records) == 1 and records[0].startswith('0::/'), 'cgroup v2 process path')
    group = root / records[0][4:]
    require(group.is_relative_to(root) and group.is_dir(), 'missing runner cgroup')
    quotas = {}
    for parent in (group, *group.parents):
        if not parent.is_relative_to(root):
            break
        limit = parent / 'cpu.max'
        if limit.exists():
            amount, period = limit.read_text().split()
            require(amount == 'max' or int(amount) >= 4 * int(period), 'CPU quota below four')
            quotas[str(parent.relative_to(root))] = [amount, period]
    return dict(cpus=sorted(os.sched_getaffinity(0)), quotas=quotas,
                kernel=os.uname().release, architecture=os.uname().machine)


def raw_samples(pgroot, label, result):
    parts = sorted(pgroot.glob(label + '.*'))
    require(len(parts) == 4 and all(part.stat().st_size for part in parts), 'sample file count')
    stem = parts[0].name
    require(re.fullmatch(rf'{re.escape(label)}\.\d+', stem) and
            [part.name for part in parts] == [stem, *(f'{stem}.{i}' for i in (1, 2, 3))], 'sample file names')
    with gzip.open(result / (label + '.samples.gz'), 'xb', compresslevel=1) as output:
        for part in parts:
            with part.open('rb') as source:
                shutil.copyfileobj(source, output)


def do_run(replica):
    from run import get, measure, out, postgres, save, sha

    require(get('state') == 'disabled', 'existing sched_ext scheduler')
    accounting = Path('/proc/sys/kernel/bpf_stats_enabled')
    require(accounting.read_text().strip() == '0', 'BPF accounting enabled')
    host = capacity()
    binary = sha('bin/base/scx_lertick')
    started_seq = int(get('enable_seq'))
    with postgres('0-3', major=18) as (bench, pgroot, common):
        client = (bench, pgroot, [*common, '--exit-on-abort'])
        for label, arm in windows(replica):
            measure(arm, label, SECONDS, client)
            raw_samples(pgroot, label, out)
    require(get('state') == 'disabled' and accounting.read_text().strip() == '0', 'runner cleanup')
    require(capacity() == host, 'runner CPU configuration changed')
    require(int(get('enable_seq')) == started_seq + 18, 'unexpected scheduler reload')
    require(sha('bin/base/scx_lertick') == binary, 'F executable changed')
    save('complete', dict(host=host, replica=replica, started_seq=started_seq, binary=binary))


def validate_window(folder, label, arm, sequence, binary, seconds=SECONDS):
    payload = json.loads((folder / (label + '.json')).read_text())
    row, pg, loader = (payload[key] for key in ('row', 'pg', 'loader'))
    require(row['label'] == label and row['tag'] == arm and loader['seq'] == sequence, 'wrong window identity')
    require(len(re.findall(r'^pgbench \(18\.\d+(?:[. )])', pg, re.M)) == 1 and
            re.findall(r'^duration:\s+(\d+) s$', pg, re.M) == [str(seconds)] and
            re.findall(r'^transaction type: (.*)$', pg, re.M) == ['<builtin: select only>'] and
            re.findall(r'^number of clients:\s+(\d+)$', pg, re.M) == ['16'] and
            re.findall(r'^number of threads:\s+(\d+)$', pg, re.M) == ['4'] and
            re.findall(r'^scaling factor:\s+(\d+)$', pg, re.M) == ['10'] and
            re.findall(r'^number of failed transactions:\s+(\d+) ', pg, re.M) == ['0'], 'wrong workload or failed PG')
    require(re.findall(r'^number of transactions actually processed:\s+(\d+)$', pg, re.M) == [str(row['tx'])] and
            [float(v) for v in re.findall(r'^tps = (\d+(?:\.\d+)?) ', pg, re.M)] == [row['tps']] and
            row['tps'] > 0 and abs(row['tx'] / row['tps'] - seconds) < 1.5 and
            seconds - .2 <= row['wall'] <= seconds + 3, 'inconsistent transaction count or elapsed time')
    if arm != E:
        log = (folder / (label + '.loader')).read_text(errors='replace')
        require(loader['sha'] == binary and loader['before'] and loader['after'] and
                'EXIT: unregistered from user space' in log, 'F identity, unload or scheduler events')
        first, last = (payload[key]['stats'] for key in ('begin', 'end'))
        require(first['id'] == last['id'] > 0 and len(first['data']) == len(last['data']) == 36, 'wrong stats shape')
        for a, b in zip(first['data'], last['data'], strict=True):
            require(len(a) == len(b) == 1 and 0 <= a[0] <= b[0] < 2**64, 'decreasing scheduler counters')
        require(sum(b[0] - a[0] for a, b in zip(first['data'][4:8], last['data'][4:8])) > 0, 'no measured enqueue')
    else:
        require(not payload['begin'] and not payload['end'] and loader.get('after') is None, 'scheduler present for EEVDF')
    with gzip.open(folder / (label + '.samples.gz'), 'rb') as samples:
        durations = sorted(int(line.split()[2]) for line in samples)
    n = len(durations)
    require(.08 * row['tx'] < n < .12 * row['tx'] and row['samples'] == n and
            durations[0] >= 0 and
            [row['p99'], row['p999']] == [durations[math.ceil(q * n) - 1] for q in (.99, .999)] and
            row['p99'] > 0, 'latency receipt disagrees with raw samples')
    return row


def summarize(rows):
    result = {}
    for key, direction in METRICS.items():
        controls, comparisons, values = [], [], {F: [], E: []}
        for a, b in zip(rows[::2], rows[1::2], strict=True):
            if a['tag'] == b['tag']:
                controls.append(abs(math.log(a[key] / b[key])))
            else:
                f, e = (a, b) if a['tag'] == F else (b, a)
                comparisons.append(math.log(f[key] / e[key]))
                values[F].append(f[key])
                values[E].append(e[key])
        require(len(controls) == 6 and len(comparisons) == 12, 'wrong pair counts')
        delta, band = median(comparisons), max(controls)
        f_wins = sum(direction * d > 0 for d in comparisons)
        e_wins = sum(direction * d < 0 for d in comparisons)
        winner = ('F' if direction * delta > band and f_wins >= 10 else
                  'EEVDF' if direction * delta < -band and e_wins >= 10 else 'inconclusive')
        result[key] = dict(pct=100 * math.expm1(delta), band_pct=100 * math.expm1(band),
                           f_wins=f_wins, e_wins=e_wins, ties=12 - f_wins - e_wins,
                           median_F=median(values[F]), median_EEVDF=median(values[E]), winner=winner)
    return result


def read(folder, replica):
    complete = json.loads((folder / 'complete.json').read_text())
    require(complete['replica'] == replica and complete['host']['cpus'] == list(range(4)), 'wrong runner identity')
    binary = complete['binary']
    receipt = (folder / 'hashes').read_text()
    require(re.findall(r'^([0-9a-f]{64})  bin/base/scx_lertick$', receipt, re.M) == [binary], 'wrong build SHA')
    order = windows(replica)
    require({p.stem for p in folder.glob('pg-*.json')} == {label for label, _ in order}, 'missing or extra window')
    sequence, rows = complete['started_seq'], []
    for label, arm in order:
        sequence += arm == F
        rows.append(validate_window(folder, label, arm, sequence, binary))
    return dict(host=complete['host'], replica=replica, metrics=summarize(rows))


def selftest():
    for replica in (1, 2):
        order = list(pairs(replica))
        counts = {pair: order.count(pair) for pair in order}
        require(counts == {(F, E): 6, (E, F): 6, (F, F): 3, (E, E): 3}, 'pair order')
        rows = [dict(tag=arm, tps=100 if arm == F else 80, p99=3 if arm == F else 2, p999=4)
                for _, arm in windows(replica)]
        m = summarize(rows)
        require(m['tps']['winner'] == 'F' and abs(m['tps']['pct'] - 25) < 1e-9 and
                m['p99']['winner'] == 'EEVDF' and m['p999']['ties'] == 12 and
                m['p999']['winner'] == 'inconclusive', 'direction and ties')
        rows[0]['tps'] *= 3
        require(summarize(rows)['tps']['winner'] == 'inconclusive', 'same-arm noise')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('run', 'read', 'selftest'))
    parser.add_argument('replica', type=int, choices=(1, 2), nargs='?')
    parser.add_argument('--result', type=Path, default=Path('result'))
    cmd = parser.parse_args()
    if cmd.mode == 'selftest':
        selftest()
    elif cmd.replica is None:
        parser.error('replica required')
    elif cmd.mode == 'run':
        do_run(cmd.replica)
    else:
        print(json.dumps(read(cmd.result, cmd.replica), indent=2, sort_keys=True))
