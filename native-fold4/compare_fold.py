# SPDX-License-Identifier: GPL-2.0-only
"""Compare F and the four-CPU scan candidate without timing probes."""
import json
import math
from pathlib import Path
import re
from statistics import median
import sys
from tempfile import TemporaryDirectory

from compare import METRICS, capacity, raw_samples, require, validate_window


BASE, TRIAL = 'base', 'fold4'
SECONDS = 20
WIDTHS = (3, 4)
MODES = ('equal', 'mixed')
SERVICE_NS = 3600000000
SERVICE_COLUMNS = (
    'idx tid nice_set nice_read cpus aff_err nice_err ready_err clk_err state ready_ns wake_ns '
    'first_ns last_ns longest_ns tail_ns chunks ck_n ck_at_ns ck_chunks cpu_ns overshoot_ns flags'
)


def schedule(replica):
    require(replica in (1, 2), 'unexpected runner')
    for block in range(4):
        first, second = (BASE, TRIAL) if (replica + block) % 2 else (TRIAL, BASE)
        pairs = ((BASE, BASE), (first, second), (second, first))
        if (replica + block) % 2 == 0:
            pairs = pairs[1:] + pairs[:1]
        for i, tag in enumerate(arm for pair in pairs for arm in pair):
            yield f'pg-{6 * block + i + 1:02d}-{tag}', tag


def service_file(path, width, mode):
    lines = path.read_text().splitlines()
    count = 3 * width
    require(len(lines) == count + 2, 'wrong worker count')
    header = lines[0].split()
    fields = dict(item.split('=', 1) for item in header)
    cpus = ','.join(str(cpu) for cpu in (*range(width - 1), 3))
    require(len(fields) == len(header) and lines[1] == SERVICE_COLUMNS and
            fields['mode'] == mode and fields['cpus'] == cpus and
            all(int(fields[key]) == value for key, value in
                dict(k=width, workers=count, made=count, create_err=0, sleep_err=0,
                     main_cpus_kept=1, main0_err=0, main1_err=0, window_ns=SERVICE_NS).items()) and
            int(fields['end_ns']) - int(fields['start_ns']) == SERVICE_NS, 'invalid service window')
    scaled, tids, gaps = [], set(), []
    columns = lines[1].split()
    for idx, line in enumerate(lines[2:]):
        row = dict(zip(columns, line.split(), strict=True))
        nice = idx % 3 * 3 if mode == 'mixed' else 0
        require(row['flags'] == '-' and row['cpus'] == cpus and
                all(int(row[key]) == value for key, value in
                    dict(idx=idx, state=3, nice_set=nice, nice_read=nice, aff_err=0,
                         nice_err=0, ready_err=0, clk_err=0).items()), 'invalid worker')
        tid = int(row['tid'])
        require(tid > 0 and tid not in tids, 'duplicate or invalid worker')
        tids.add(tid)
        ready, wake, first, last, longest, tail = (int(row[f'{name}_ns'])
                                                   for name in ('ready', 'wake', 'first', 'last', 'longest', 'tail'))
        require(ready <= 0 <= wake <= first <= last < SERVICE_NS and tail == SERVICE_NS - last and
                0 <= longest < SERVICE_NS and int(row['ck_n']) > 0 and int(row['cpu_ns']) > 0 and
                0 < int(row['ck_at_ns']) < SERVICE_NS, 'worker made no measurable progress')
        scaled.append(int(row['cpu_ns']) / {0: 100, 3: 51, 6: 27}[nice])
        gaps.append(max(first, longest, tail) / 10**6)
    return dict(workers=count, ratio_pct=100 * min(scaled) / max(scaled), max_gap_ms=max(gaps))


def service_result(path):
    rows = {tag: {f'{width}-{mode}': service_file(path / f'service-{tag}-{width}-{mode}.txt', width, mode)
                  for width in WIDTHS for mode in MODES} for tag in (BASE, TRIAL)}
    for label, trial in rows[TRIAL].items():
        base = rows[BASE][label]
        require(trial['ratio_pct'] >= max(95, base['ratio_pct'] - 3) and
                trial['max_gap_ms'] <= min(150, 2 * base['max_gap_ms'] + 25), f'service screen: {label}')
    return rows


def run(replica):
    from run import get, loaded, measure, out, postgres, run as command, save, sha

    host = capacity()
    accounting = Path('/proc/sys/kernel/bpf_stats_enabled')
    require(accounting.read_text().strip() == '0' and get('state') == 'disabled', 'runner busy')
    binaries = {tag: sha(f'bin/{tag}/scx_lertick') for tag in (BASE, TRIAL)}
    order = (BASE, TRIAL) if replica == 1 else (TRIAL, BASE)
    for tag in order:
        with loaded(tag, f'service-{tag}') as (verify, info):
            require(info['sha'] == binaries[tag], 'service loader identity')
            for width in WIDTHS:
                for mode in MODES:
                    label = f'service-{tag}-{width}-{mode}'
                    command(['./share', str(width), mode, '500000000', str(SERVICE_NS),
                             str(out / f'{label}.txt')], timeout=15)
                    verify()
            info['after'] = verify()
        save(f'service-{tag}', info)
    service_result(out)
    sequence = int(get('enable_seq'))
    with postgres('0-3', major=18) as (bench, data, common):
        client = (bench, data, [*common, '--exit-on-abort'])
        for label, tag in schedule(replica):
            measure(tag, label, SECONDS, client)
            raw_samples(data, label, out)
    require(capacity() == host and int(get('enable_seq')) == sequence + 24 and
            get('state') == 'disabled' and accounting.read_text().strip() == '0', 'runner cleanup')
    save('complete', dict(host=host, sequence=sequence, replica=replica, binaries=binaries))


def summarize(rows):
    metrics = {}
    for key, direction in METRICS.items():
        controls, ratios = [], []
        for first, second in zip(rows[::2], rows[1::2], strict=True):
            if first['tag'] == second['tag'] == BASE:
                controls.append(abs(math.log(first[key] / second[key])))
                continue
            pair = {row['tag']: row[key] for row in (first, second)}
            require(pair.keys() == {BASE, TRIAL}, 'unexpected comparison pair')
            ratios.append(math.log(pair[TRIAL] / pair[BASE]))
        require(len(controls) == 4 and len(ratios) == 8, 'wrong comparison count')
        result, noise = median(ratios), max(controls)
        wins = sum(direction * ratio > 0 for ratio in ratios)
        metrics[key] = dict(median_pct=100*math.expm1(result), aa_pct=100*math.expm1(noise),
                            wins=wins, pass_gate=wins >= 7 and direction * result > noise,
                            pair_pct=[100*math.expm1(r) for r in ratios])
    return metrics


def read(path, replica):
    complete = json.loads((path / 'complete.json').read_text())
    require(complete['replica'] == replica and complete['host']['cpus'] == list(range(4)), 'wrong runner')
    manifest = (path / 'hashes').read_text()
    binaries = complete['binaries']
    require(binaries.keys() == {BASE, TRIAL} and len(set(binaries.values())) == 2, 'wrong executables')
    for tag, binary in binaries.items():
        require(re.findall(rf'^([0-9a-f]{{64}})  bin/{tag}/scx_lertick$', manifest, re.M) == [binary],
                'wrong build receipts')
        info = json.loads((path / f'service-{tag}.json').read_text())
        service_order = (BASE, TRIAL) if replica == 1 else (TRIAL, BASE)
        require(info['sha'] == binary and info['before'] and info['after'] and
                info['seq'] == complete['sequence'] - 1 + service_order.index(tag) and
                'EXIT: unregistered from user space' in (path / f'service-{tag}.loader').read_text(),
                'wrong service loader receipts')
    require({p.stem for p in path.glob('pg-*.json')} == {label for label, _ in schedule(replica)},
            'missing or extra windows')
    rows = [validate_window(path, label, tag, complete['sequence'] + i, binaries[tag], SECONDS)
            for i, (label, tag) in enumerate(schedule(replica), 1)]
    metrics = summarize(rows)
    return dict(host=complete['host'], rows=rows, service=service_result(path), metrics=metrics,
                advance=all(metric['pass_gate'] for metric in metrics.values()))


def selftest():
    pairs = list(schedule(1))
    require(len(pairs) == 24 and len({label for label, _ in pairs}) == 24 and
            [pair[1] for pair in pairs].count(TRIAL) == 8, 'bad layout')
    rows = [dict(tag=tag, tps=105 if tag == TRIAL else 100, p99=95 if tag == TRIAL else 100, p999=100)
            for _, tag in pairs]
    metrics = summarize(rows)
    require(metrics['tps']['pass_gate'] and metrics['p99']['pass_gate'] and
            not metrics['p999']['pass_gate'], 'wrong direction or ties')
    rows[0]['tps'] = 110
    require(not summarize(rows)['tps']['pass_gate'], 'ignored F/F noise')
    with TemporaryDirectory() as scratch:
        path = Path(scratch) / 'share'
        mask = '0,1,3'
        start = 100
        header = (f'k=3 mode=equal workers=9 made=9 cpus={mask} create_err=0 sleep_err=0 '
                  f'main_cpus_kept=1 main0_err=0 main1_err=0 window_ns={SERVICE_NS} '
                  f'start_ns={start} end_ns={SERVICE_NS + start}')
        workers = [f'{i} {i+1} 0 0 {mask} 0 0 0 0 3 -1 0 1 {SERVICE_NS-2} 4 2 2 1 1 1 10 0 -'
                   for i in range(9)]
        receipt = '\n'.join([header, SERVICE_COLUMNS, *workers])
        path.write_text(receipt)
        checked = service_file(path, 3, 'equal')
        require(checked == dict(workers=9, ratio_pct=100, max_gap_ms=.000004), 'service arithmetic')
        for invalid, expected in ((receipt.replace('8 9 0 0', '8 8 0 0'), 'duplicate or invalid worker'),
                                  (receipt.replace(' 10 0 -', ' 0 0 -', 1), 'no measurable progress'),
                                  (receipt.replace('cpus=0,1,3', 'cpus=0,1,2'), 'invalid service window')):
            path.write_text(invalid)
            try:
                service_file(path, 3, 'equal')
            except ValueError as error:
                require(expected in str(error), 'wrong service rejection')
            else:
                raise ValueError('invalid service record passed')


if __name__ == '__main__':
    if sys.argv[1:] == ['selftest']:
        selftest()
    elif sys.argv[1] == 'run':
        run(int(sys.argv[2]))
    elif sys.argv[1] == 'read':
        print(json.dumps(read(Path(sys.argv[3]), int(sys.argv[2])), indent=2, sort_keys=True))
    else:
        raise ValueError('unknown mode')
