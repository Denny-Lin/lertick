# SPDX-License-Identifier: GPL-2.0-only
"""Read paired EEVDF boots with one verified feature difference."""
import csv
from pathlib import Path
import re
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'schedcost'))
from read import fixture, require, snapshots, trace_counts, unique, workload

FILTERS = {'fair_enqueue_delayed': 'enqueue_flags & 32', 'fair_enqueue_wakeup': 'enqueue_flags & 1'}
PROBE = 'p:lertick_delay/fair_enqueue enqueue_task_fair enqueue_flags=$arg3:u32'
FEATURE = 'DELAY_DEQUEUE'
ORDER = {1: ('on', 'off', 'off', 'on'), 2: ('off', 'on', 'on', 'off')}


def parse_boot(serial, mode, digest):
    boot, *blocks = re.split(r'^MEASURE ', serial, flags=re.M)
    require(len(blocks) == 3, 'wrong number of windows')
    hz, seq = map(int, unique(boot, rf'^DELAY-MODE {mode} (\d+) (\d+)$'))
    require(hz > 0, 'clock tick rate')
    require(unique(boot, r'^KERNEL (.+)$') == '7.0.0-schedorigin x86_64', 'guest kernel')
    require(unique(boot, r'^COUNTER-BINARY ([a-f0-9]{64})  /bin/sched-count$') == digest,
            'counter binary mismatch')
    require(unique(boot, r'^Cpus_allowed_list:\s+(.+)$') == '0-3' and
            unique(boot, r'^PG-CGROUP (.+)$') == '0::/pg', 'PG affinity or accounting cgroup')
    defaults = unique(boot, r'^FEATURE-DEFAULT (.+)$').split()
    chosen = unique(boot, r'^FEATURE-TARGET (.+)$').split()
    require(len(defaults) == len(set(defaults)) and
            defaults.count(FEATURE) == 1 and 'NO_' + FEATURE not in defaults, 'feature defaults')
    expected = [tok if mode == 'on' or tok != FEATURE else 'NO_' + FEATURE for tok in defaults]
    require(chosen == expected, 'wrong feature or another feature changed')
    require(re.findall(r'^GUEST-EXIT (\d+)$', serial, re.M) == ['0'] and
            serial.count('DELAY-FINISHED\nGUEST-EXIT 0\n') == 1, 'guest exit')
    require(not re.search(r'^(?:LIVE-BINARY|BPF|EVENT|LOAD-SEQ) ', serial, re.M),
            'scheduler loader or stats record in EEVDF guest')

    for index, (phase, block) in enumerate(zip(('clean', 'clean', 'counted'), blocks, strict=True), 1):
        label = f'{index} {phase} {mode}'
        require(block.startswith(label + '\n'), 'window order')
        require(unique(block, r'^WORKLOAD (.+)$') == workload(phase, index), 'workload arguments')
        require(unique(block, r'^duration: (\d+) s$') == '30' and
                unique(block, r'^number of failed transactions: (\d+) \(') == '0', 'window runtime or failures')
        require(unique(block, r'^DONE (.+)$') == f'{label} {seq}', 'changed sched_ext sequence or missing completion')
        tx = int(unique(block, r'^number of transactions actually processed: (\d+)$'))
        tps = float(unique(block, r'^tps = (\d+\.\d+) '))
        require(tx > 0 and tps > 0 and abs(tx / tps - 30) < 1.5, 'invalid transaction denominator')
        start, end = map(int, unique(block, r'^WINDOW-WALL (\d+) (\d+)$'))
        elapsed = end - start
        sec = tx / tps
        require(start > 0 and (sec - .025) * 1e9 <= elapsed <= (sec + 1.5) * 1e9, 'clock bracket')
        samples, p99, p999 = map(int, unique(block, r'^LATENCY (\d+) (\d+) (\d+)$'))
        require(.08 * tx < samples < .12 * tx and 0 < p99 <= p999, 'latency samples')
        cpu, before, after = snapshots(block, hz, tx)
        if phase == 'counted':
            require(unique(block, r'^TRACE-ENTRY (.+)$') == PROBE, 'probe identity')
            hits, misses = map(int, unique(block, r'^TRACE-PROFILE (\d+) (\d+)$'))
            require(hits > 0 and misses == 0, 'entry probe missing calls')
            filtered = 0
            for event, expression in FILTERS.items():
                require(unique(block, rf'^FILTER {event} (.+)$') == expression, 'wakeup probe filter')
                collected = re.findall(rf'^COUNT \d+ {event} (\d+) \d+ \d+$', block, re.M)
                filtered += sum(map(int, collected))
            require(filtered <= hits, 'filtered counts exceed probe hits')
        else:
            require(not re.search(r'^TRACE-(?:ENTRY|PROFILE) ', block, re.M), 'entry probe in timing window')
        counters = trace_counts(block, phase, tx, before, after, sec, elapsed, FILTERS)
        yield dict(mode=mode, row=index, phase=phase, transactions=tx, tps=tps,
                   p99_us=p99, p999_us=p999, window_ns=elapsed, **cpu, **counters)


def summary(data):
    timing = ('tps', 'busy_us_tx', 'system_us_tx', 'p99_us', 'p999_us')
    counts = ('sched_wakeup_tx', 'fair_enqueue_delayed_tx', 'fair_enqueue_wakeup_tx', 'sched_switch_tx')
    print('pair\tboot_a\tboot_b\tphase\tmetric\tmode_a\tmode_b\tvalue_a\tvalue_b\tb_minus_a')
    for pair, (a, b) in enumerate(((0, 1), (2, 3), (1, 2)), 1):
        for phase, names in (('clean', timing), ('counted', counts)):
            for name in names:
                first = median(row[name] for row in data[a] if row['phase'] == phase)
                second = median(row[name] for row in data[b] if row['phase'] == phase)
                print(pair, a + 1, b + 1, phase, name, data[a][0]['mode'], data[b][0]['mode'],
                      first, second, second - first, sep='\t')


def selftest():
    digest = 'a' * 64
    _, *rows = re.split(r'^MEASURE ', fixture(1, digest), flags=re.M)
    head = '''KERNEL 7.0.0-schedorigin x86_64
Cpus_allowed_list:\t0-3
PG-CGROUP 0::/pg
DELAY-MODE off 100 50
FEATURE-DEFAULT FEATURE_A DELAY_DEQUEUE FEATURE_B
FEATURE-TARGET FEATURE_A NO_DELAY_DEQUEUE FEATURE_B
'''
    serial = head + f'COUNTER-BINARY {digest}  /bin/sched-count\n'
    for row, original in enumerate((2, 3, 9), 1):
        before = rows[original - 1]
        phase = 'clean' if row < 3 else 'counted'
        before = before.replace(f'{original} {phase} E', f'{row} {phase} off')
        before = before.replace(f'lat-{original}', f'lat-{row}')
        before = re.sub(r'^LOAD-SEQ .*\n', '', before, flags=re.M)
        before = re.sub(r'^DONE .*$', f'DONE {row} {phase} off 50', before, flags=re.M)
        if phase == 'counted':
            raw, enabled, running = unique(before, r'^COUNT 0 sched_switch (\d+) (\d+) (\d+)$')
            extra = [f'TRACE-ENTRY {PROBE}', f'TRACE-PROFILE {16 * int(raw)} 0']
            for event, expr in FILTERS.items():
                extra.append(f'FILTER {event} {expr}')
                extra.extend(f'COUNT {cpu} {event} {raw} {enabled} {running}' for cpu in range(8))
            before = before.replace('\nDONE ', '\n' + '\n'.join(extra) + '\nDONE ', 1)
        serial += 'MEASURE ' + before
    serial += 'DELAY-FINISHED\nGUEST-EXIT 0\n'
    output = list(parse_boot(serial, 'off', digest))
    require(len(output) == 3 and 'fair_enqueue_delayed_tx' in output[-1], 'reader fixture')
    profile = re.search(r'^TRACE-PROFILE (\d+) 0$', serial, re.M)
    line = profile[0]
    for bad, reason in ((serial.replace('NO_DELAY_DEQUEUE FEATURE_B', 'NO_DELAY_DEQUEUE NO_FEATURE_B'),
                         'another feature changed'),
                        (serial.replace('enqueue_flags & 32', 'enqueue_flags & 16'), 'wakeup probe filter'),
                        (serial.replace(line, line[:-1] + '1'), 'entry probe missing calls'),
                        (serial.replace(line + '\n', ''), 'TRACE-PROFILE'),
                        (serial.replace(line, f'TRACE-PROFILE {int(profile[1]) - 1} 0'),
                         'filtered counts exceed probe hits'),
                        (serial.replace('COUNT 7 fair_enqueue_delayed ', 'COUNT 6 fair_enqueue_delayed '),
                         'duplicate COUNT')):
        try:
            list(parse_boot(bad, 'off', digest))
        except ValueError as error:
            require(reason in str(error), str(error))
        else:
            raise ValueError(f'negative control passed: {reason}')


if __name__ == '__main__':
    if sys.argv[1:] == ['--selftest']:
        selftest()
        print('Delayed dequeue reader controls passed')
    else:
        raw_replica, folder = sys.argv[1:]
        root = Path(folder)
        digest = unique((root / 'count-sha256').read_text(), r'^([a-f0-9]{64})  rootfs/bin/sched-count$')
        data = [list(parse_boot((root / f'boot-{i}.log').read_text(), mode, digest))
                for i, mode in enumerate(ORDER[int(raw_replica)], 1)]
        rows = [dict(boot=i, **row) for i, boot in enumerate(data, 1) for row in boot]
        fields = list(dict.fromkeys(k for row in rows for k in row))
        with (root / 'windows.tsv').open('w', newline='') as output:
            writer = csv.DictWriter(output, fields, delimiter='\t', lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
        summary(data)
