# SPDX-License-Identifier: GPL-2.0-only
"""Reduce hardware counts only when all CPU and clock receipts match."""
import csv
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'schedcost'))
from read import fixture, require, unique, windows

KINDS = ('user_cycles', 'user_instructions', 'kernel_cycles', 'kernel_instructions')
KEYS = [(cpu, event) for cpu in range(4) for event in KINDS]


def counts(block, phase, limit, minimum=1):
    prefix = f'PMU-{phase} '
    elapsed = int(unique(block, rf'^PMU-{phase}-WALL (\d+)$'))
    require(minimum <= elapsed <= limit, f'{phase}: hardware clock outside required window')
    keys, stats = [], []
    for line in block.splitlines():
        if line.startswith(prefix):
            cpu, name, *fields = line[len(prefix):].split()
            require(cpu.isdecimal() and len(fields) == 3 and
                    all(x.isdecimal() and int(x) < 2**64 for x in fields),
                    f'{phase}: invalid hardware counter fields')
            keys.append((int(cpu), name))
            stats.append(tuple(map(int, fields)))
    require(keys == KEYS, f'{phase}: duplicate, missing or reordered CPU events')
    usable = elapsed >= 1_000_000 and all(
        value > 0 and 0 < running <= enabled <= elapsed and
        enabled >= elapsed - elapsed // 50 and enabled - running <= enabled // 200
        for value, enabled, running in stats)
    totals = {event: sum(stats[pos][0] for pos, (_, name) in enumerate(keys) if name == event)
              for event in KINDS} if usable else {event: None for event in KINDS}
    return usable, elapsed, totals


def analyze(serial, replica, digest):
    boot, *blocks = re.split(r'^MEASURE ', serial, flags=re.M)
    model = unique(boot, r'^PMU-CPU-MODEL (\S.*)$')
    ready = unique(boot, r'^PMU-READY (available|unavailable)$')
    require(unique(boot, r'^KERNEL (.+)$') == '7.0.0-schedorigin x86_64', 'guest kernel')
    require(unique(boot, r'^F-BINARY ([a-f0-9]{64})  /arms/base/scx_lertick$') == digest,
            'wrong packaged executable')
    require(re.findall(r'^GUEST-EXIT (\d+)$', serial, re.M) == ['0'], 'guest exit')
    errors = [line for line in boot.splitlines() if line.startswith('PMU-OPEN-ERROR ')]
    if errors:
        require(len(errors) == 1 and not re.search('^PMU-PREFLIGHT', boot, re.M),
                'unexpected partial hardware preflight')
        parts = errors[0].split()
        require(len(parts) == 4 and parts[1].isdecimal() and parts[3].isdecimal()
                and (int(parts[1]), parts[2]) in KEYS and int(parts[3]) > 0,
                'invalid hardware open reference')
        preflight_ok = False
    else:
        preflight_ok, _, _ = counts(boot, 'PREFLIGHT', 60_000_000_000)
    require(preflight_ok == (ready == 'available'), 'hardware preflight contradicts readiness')
    if not preflight_ok:
        require(not blocks and 'COST-FINISHED' not in serial, 'work ran despite unavailable counters')
        return model, [], []

    workload = list(windows(serial, replica, digest))
    hardware = []
    for window, block in zip(workload, blocks, strict=True):
        require(not any(line.startswith('PMU-OPEN-ERROR ') for line in block.splitlines()),
                'hardware vanished during the workload')
        evidence, _, tail = block.partition('\nDONE ')
        require(not re.search(r'^PMU-', tail, re.M), 'hardware receipt outside measured load')
        if window['phase'] == 'clean':
            require(not re.search(r'^PMU-', evidence, re.M), 'hardware counter in clean window')
            continue
        count_wall = int(unique(evidence, r'^COUNT-WALL (\d+)$'))
        pg_seconds = window['transactions'] / window['tps']
        usable, elapsed, totals = counts(evidence, 'COUNT', count_wall,
                                          (pg_seconds - .025) * 1e9)
        hardware.append(dict(row=window['row'], arm=window['arm'], transactions=window['transactions'],
                             hardware_status='usable' if usable else 'invalid-coverage',
                             hardware_window_ns=elapsed, **totals))
    require(len(hardware) == 8, 'wrong number of hardware intervals')
    return model, workload, hardware


def save(path, table):
    fields = list(dict.fromkeys(key for row in table for key in row))
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fields, delimiter='\t', lineterminator='\n')
        writer.writeheader()
        writer.writerows(table)


def records(phase, elapsed):
    return ''.join(f'PMU-{phase} {cpu} {event} 1000000 {elapsed} {elapsed}\n'
                   for cpu, event in KEYS) + f'PMU-{phase}-WALL {elapsed}\n'


def selftest():
    digest = 'a' * 64
    for replica in (1, 2):
        boot, *blocks = re.split('^MEASURE ', fixture(replica, digest), flags=re.M)
        boot = boot.replace('KERNEL 7.0.0-lab', 'KERNEL 7.0.0-schedorigin')
        boot += 'PMU-CPU-MODEL fixture\n'
        ready = boot + records('PREFLIGHT', 100_000_000) + 'PMU-READY available\n'
        data = ready
        for block in blocks:
            if ' counted ' in block.splitlines()[0]:
                block = block.replace('\nDONE ', '\n' + records('COUNT', 30_000_000_000) + 'DONE ', 1)
            data += 'MEASURE ' + block
        _, work, hardware = analyze(data, replica, digest)
        require(len(work) == 16 and len(hardware) == 8 and
                all(row['kernel_instructions'] == 4_000_000 for row in hardware), 'total counts')
        bad_coverage = data.replace('PMU-COUNT 0 user_cycles 1000000 30000000000 30000000000',
                                    'PMU-COUNT 0 user_cycles 1000000 30000000000 20000000000', 1)
        _, _, changed = analyze(bad_coverage, replica, digest)
        require(changed[0]['hardware_status'] == 'invalid-coverage' and
                all(changed[0][event] is None for event in KINDS), 'coverage failure scored')
        unsupported = boot + 'PMU-OPEN-ERROR 0 user_cycles 2\nPMU-READY unavailable\nGUEST-EXIT 0\n'
        require(analyze(unsupported, replica, digest)[1:] == ([], []), 'unsupported PMU scored')
        first_count_wall = int(re.search(r'^COUNT-WALL (\d+)$', data, re.M)[1])
        for bad, message in ((data.replace('PMU-READY available', 'PMU-READY unavailable'),
                              'contradicts readiness'),
                             (data.replace('PMU-COUNT 0 user_cycles', 'PMU-COUNT 1 user_cycles', 1),
                              'duplicate, missing or reordered'),
                             (data.replace(records('COUNT', 30_000_000_000), records('COUNT', 1_000_000), 1),
                              'outside required window'),
                             (data.replace(records('COUNT', 30_000_000_000),
                                           records('COUNT', first_count_wall + 1), 1),
                              'outside required window')):
            try:
                analyze(bad, replica, digest)
            except ValueError as error:
                require(message in str(error), str(error))
            else:
                raise ValueError(f'negative control escaped: {message}')


if __name__ == '__main__':
    if sys.argv[1:] == ['--selftest']:
        selftest()
        print('Hardware counter reader controls passed')
    else:
        serial, replica, digest, dest = sys.argv[1:]
        output = Path(dest)
        model, summary, counters = analyze(Path(serial).read_text(), int(replica), digest)
        if not summary:
            print(f'PMU unavailable on {model}; no PostgreSQL windows')
        else:
            save(output / 'windows.tsv', summary)
            save(output / 'hardware.tsv', counters)
            print(f'{model}: {sum(r["hardware_status"] == "usable" for r in counters)}/8 usable hardware windows')
