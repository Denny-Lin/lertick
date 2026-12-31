# SPDX-License-Identifier: GPL-2.0-only
"""Validate paired windows, binaries and rebind receipts from the guests."""
from contextlib import redirect_stdout
from io import StringIO
import json
from math import expm1, log
from pathlib import Path
import re
from statistics import median
import sys

BASE, TRIAL, EEVDF = ARMS = ('base', 'dsqempty', 'E')
CODEGEN = 'codegen'
ORDER = '''E
base base base dsqempty dsqempty base dsqempty base base dsqempty
base base dsqempty base base dsqempty base dsqempty dsqempty base
base base base dsqempty dsqempty base base dsqempty dsqempty base E'''.split()
METRICS = ('TPS', 'busy_ticks_tx', 'system_ticks_tx', 'p99_us', 'p999_us', 'steal_ticks_tx')
DIGEST = r'[a-f0-9]{64}'
EVENTS = ('SELECT_CPU_FALLBACK', 'DISPATCH_LOCAL_DSQ_OFFLINE', 'DISPATCH_KEEP_LAST',
          'ENQ_SKIP_EXITING', 'ENQ_SKIP_MIGRATION_DISABLED', 'REFILL_SLICE_DFL',
          'BYPASS_DURATION', 'BYPASS_DISPATCH', 'BYPASS_ACTIVATE')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def one(pattern, text):
    found = re.findall(pattern, text, re.M)
    require(len(found) == 1, f'expected one {pattern!r}, got {len(found)}')
    return found[0]


def receipts(block, prefix):
    return [line for line in block.splitlines() if line.startswith(prefix + ' ')]


def success(serial, trial):
    lines = serial.splitlines()
    done = [i for i, line in enumerate(lines) if line.startswith('DONE ')]
    finished = [i for i, line in enumerate(lines) if line == 'SHARE-FINISHED']
    exits = [(i, line) for i, line in enumerate(lines) if line.startswith('GUEST-EXIT ')]
    require(done and len(finished) == len(exits) == 1 and
            done[-1] < finished[0] < exits[0][0] and exits[0][1] == 'GUEST-EXIT 0',
            'guest did not finish once after its last window')
    release = r'7\.0\.0-dsqempty' if trial == TRIAL else r'7\.0\.0-[0-9]+-generic'
    one(rf'^{release} x86_64$', serial)
    one(r'^GUEST-POSSIBLE 0-7$', serial)


def hashes(manifest, trial=TRIAL):
    digests = {tag: one(rf'^({DIGEST})  bin/{tag}/scx_lertick$', manifest)
               for tag in (BASE, trial)}
    require(len(set(digests.values())) == 2, 'identical loader binaries')
    return digests


def group_links(arm, block):
    actual = [re.fullmatch(r"GROUP-KFUNC dsqempty libbpf: extern \(func ksym\) "
                           r"'scx_bpf_lab_group_(register|empty)': resolved to vmlinux \[[0-9]+\]",
                           line) for line in receipts(block, 'GROUP-KFUNC')]
    expected = ['register', 'empty'] if arm == TRIAL else []
    require(all(actual) and [match[1] for match in actual] == expected,
            f'wrong kfunc receipts for {arm}')


def check_loader(arm, block, previous):
    events = [re.fullmatch(r'SCX_EV_([A-Z_]+) (\d+)', line)
              for line in block.splitlines() if line.startswith('SCX_EV_')]
    exits = re.findall(r'^EXIT: (.*)$', block, re.M)
    if arm == EEVDF:
        require(not events and not exits and not receipts(block, 'LOAD-SEQ') and
                not receipts(block, 'LOAD-SEQ-END'), 'unexpected EEVDF loader data')
        return previous
    require(all(events) and tuple(event[1] for event in events) == EVENTS and
            all(int(event[2]) < 2**64 for event in events), 'missing or invalid scheduler events')
    require(exits == ['unregistered from user space'], 'missing normal scheduler exit')
    initial, active = map(int, one(r'^LOAD-SEQ (\d+) (\d+)$', block))
    final = int(one(r'^LOAD-SEQ-END (\d+)$', block))
    require((previous is None or initial == previous) and initial + 1 == active == final,
            'wrong scheduler enable sequence')
    return active


def json_object(entries):
    result = dict(entries)
    require(len(result) == len(entries), 'duplicate stats JSON key')
    return result


def check_stats(arm, block, seen):
    data = [line for line in block.splitlines() if line.startswith('{')]
    require(len(data) == (0 if arm == EEVDF else 2), 'missing or extra stats snapshot')
    if not data:
        return
    snapshots = []
    ids = []
    for line in data:
        obj = json.loads(line, object_pairs_hook=json_object)
        require(type(obj) is dict and tuple(obj) == ('stats',), 'wrong stats map')
        stats = obj['stats']
        require(type(stats) is dict and stats.keys() == {'id', 'data'}, 'wrong stats map fields')
        ident, rows = stats['id'], stats['data']
        require(type(ident) is int and 0 < ident < 2**32 and type(rows) is list and
                len(rows) == 9 * 8 and all(type(row) is list and len(row) == 1 and
                type(row[0]) is int and 0 <= row[0] < 2**64 for row in rows), 'invalid stats shape')
        ids.append(ident)
        snapshots.append([row[0] for row in rows])
    require(ids[0] == ids[1] and ids[0] not in seen, 'wrong or reused stats map ID')
    seen.add(ids[0])
    delta = [b - a for a, b in zip(*snapshots, strict=True)]
    require(all(v >= 0 for v in delta) and sum(delta[8:16]) > 0, 'invalid stats counter deltas')


def check_pg(serial, digests, seconds, mask, trial=TRIAL):
    success(serial, trial)
    require(one(r'^PG-SECONDS (\d+)$', serial) == str(seconds), 'wrong PG seconds')
    require(one(r'^PG-MASK (.+)$', serial) == mask and
            one(r'^Cpus_allowed_list:[ \t]+(.+)$', serial) == mask, 'wrong PG affinity')
    head, *blocks = re.split(r'^MEASURE ', serial, flags=re.M)
    require(not any(receipts(head, name) for name in ('LIVE-BINARY', 'GROUP-KFUNC', 'LOAD-SEQ', 'DONE')),
            'receipt before first window')
    rows = []
    seq = None
    seen_maps = set()
    order = (trial if arm == TRIAL else arm for arm in ORDER)
    for index, (block, arm) in enumerate(zip(blocks, order, strict=True), 1):
        require(block.startswith(f'{index} {arm}\n') and
                receipts(block, 'DONE') == [f'DONE {arm}'], f'wrong order in window {index}')
        expected = [f'LIVE-BINARY {arm} {digests[arm]}'] if arm in digests else []
        require(receipts(block, 'LIVE-BINARY') == expected, f'wrong binary in window {index}')
        group_links(arm, block)
        seq = check_loader(arm, block, seq)
        check_stats(arm, block, seen_maps)
        params = {'transaction type': '<builtin: select only>', 'scaling factor': '10',
                  'number of clients': '16', 'number of threads': '4', 'duration': f'{seconds} s'}
        for name, value in params.items():
            require(one(rf'^{name}:[ \t]+(.+)$', block) == value,
                    f'wrong {name} in window {index}')
        tx = int(one(r'^number of transactions actually processed:[ \t]+(\d+)$', block))
        tps = float(one(r'^tps = (\d+(?:\.\d+)?) ', block))
        failure = one(r'^number of failed transactions:[ \t]+(\d+) \(', block)
        samples, p99, p999 = map(int, one(r'^LATENCY (\d+) (\d+) (\d+)$', block))
        require(tx > 0 and tps > 0 and abs(tx / tps - seconds) < max(.6, seconds * .05) and
                failure == '0' and .08 * tx < samples < .12 * tx and 0 < p99 <= p999,
                f'inconsistent work or latency in window {index}')
        cpu = re.findall(r'^cpu +((?:\d+ +){9}\d+)$', block, flags=re.M)
        require(len(cpu) == 2, f'missing CPU records in window {index}')
        before, after = (list(map(int, record.split())) for record in cpu)
        change = [b - a for a, b in zip(before, after, strict=True)]
        busy = sum(change[i] for i in (0, 1, 2, 5, 6))
        require(all(change[i] >= 0 for i in (0, 1, 2, 3, 5, 6, 7)) and
                busy > 0 and change[2] > 0, f'invalid CPU records in window {index}')
        rows.append((arm, (tps, busy / tx, change[2] / tx, p99, p999, change[7] / tx)))
    return rows


def summarize(rows, trial):
    controls, pairs = [], []
    for (arm, a), (other, b) in zip(rows[1:-1:2], rows[2:-1:2], strict=True):
        if arm == other == BASE:
            controls.append((a, b))
        else:
            require({arm, other} == {BASE, trial}, 'invalid paired arms')
            pairs.append((a, b) if arm == BASE else (b, a))
    require(len(controls) == 3 and len(pairs) == 12, 'wrong paired counts')
    print('metric\tmedian_candidate_pct\tmax_abs_FF_pct\thigher_pairs\tlower_pairs\tties\tmedian_F\tmedian_candidate\tmedian_E_bookends')
    for i, metric in enumerate(METRICS[:-1]):
        changes = [log(c[i] / f[i]) for f, c in pairs]
        same = max(abs(log(b[i] / a[i])) for a, b in controls)
        higher = sum(value > 0 for value in changes)
        lower = sum(value < 0 for value in changes)
        print(metric, 100 * expm1(median(changes)), 100 * expm1(same),
              higher, lower, len(pairs) - higher - lower, median(f[i] for f, _ in pairs),
              median(c[i] for _, c in pairs), median((rows[0][1][i], rows[-1][1][i])), sep='\t')
    higher = sum(c[-1] > f[-1] for f, c in pairs)
    lower = sum(c[-1] < f[-1] for f, c in pairs)
    print('steal_ticks_tx', 'NA', 'NA', higher, lower, len(pairs) - higher - lower,
          median(f[-1] for f, _ in pairs), median(c[-1] for _, c in pairs),
          median((rows[0][1][-1], rows[-1][1][-1])), sep='\t')


def check_service(serial, digests, rebind_manifest, trial=TRIAL):
    success(serial, trial)
    worker = one(rf'^({DIGEST})  rootfs/bin/rebind$', rebind_manifest)
    require(receipts(serial, 'AFFINITY-TEST-BINARY') == [f'AFFINITY-TEST-BINARY {worker}  /bin/rebind'],
            'wrong affinity worker binary')
    *blocks, tail = re.split(r'^DONE ([^\n]+)$', serial, flags=re.M)
    arms = (BASE, trial, EEVDF)
    require(tuple(blocks[1::2]) == arms and not any(receipts(tail, name) for name in
            ('SERVICE-BINARY', 'GROUP-KFUNC', 'REBIND', 'REBIND-WORKER', 'REBIND-DONE')),
            'incomplete service arms or extra receipt')
    seq = None
    for arm, block in zip(arms, blocks[::2], strict=True):
        expected = [f'SERVICE-BINARY {arm} {digests[arm]}'] if arm in digests else []
        require(receipts(block, 'SERVICE-BINARY') == expected, f'wrong service binary for {arm}')
        group_links(arm, block)
        seq = check_loader(arm, block, seq)
        events = re.findall(r'^REBIND(?:-WORKER|-DONE)? [^\n]+$', block, re.M)
        workers = [f'REBIND-WORKER {i} 448' for i in range(4)]
        require(events == [f'REBIND {arm}', *workers, f'REBIND-DONE {arm}'],
                f'incomplete rebind receipt for {arm}')


def selftest():
    f, candidate, worker = '1' * 64, '2' * 64, '3' * 64
    digests = hashes(f'{f}  bin/base/scx_lertick\n{candidate}  bin/dsqempty/scx_lertick\n')
    links = ''.join(f"GROUP-KFUNC dsqempty libbpf: extern (func ksym) 'scx_bpf_lab_group_{op}': "
                    f'resolved to vmlinux [42]\n' for op in ('register', 'empty'))
    head = '7.0.0-dsqempty x86_64\nGUEST-POSSIBLE 0-7\n'
    tail = 'SHARE-FINISHED\nGUEST-EXIT 0\n'
    events = ''.join(f'SCX_EV_{name} 0\n' for name in EVENTS)
    counters0 = [[0] for _ in range(72)]
    counters1 = [[int(i == 8)] for i in range(72)]

    def stats_row(index, counters):
        return json.dumps({'stats': {'id': index, 'data': counters}}) + '\n'

    measurement = '''cpu  0 0 0 100 0 0 0 0 0 0
cpu  10 0 2 102 0 0 0 0 0 0
transaction type: <builtin: select only>
scaling factor: 10
number of clients: 16
number of threads: 4
duration: 30 s
number of transactions actually processed: 30000
number of failed transactions: 0 (0.000%)
tps = 1000.0 (without initial connection time)
LATENCY 3000 200 333
'''
    serial = head + 'PG-SECONDS 30\nPG-MASK 0-3\nCpus_allowed_list:\t0-3\n'
    order = 'E' 'AAABBABAAB' 'AABAABABBA' 'AAABBAABBA' 'E'
    seq = 0
    for index, name in enumerate(order, 1):
        arm = {'A': BASE, 'B': TRIAL, 'E': EEVDF}[name]
        serial += f'MEASURE {index} {arm}\n'
        if arm in digests:
            serial += f'LIVE-BINARY {arm} {digests[arm]}\n'
            serial += f'LOAD-SEQ {seq} {seq + 1}\n'
            seq += 1
        if arm == TRIAL:
            serial += links
        if arm in digests:
            serial += stats_row(index, counters0) + stats_row(index, counters1)
        serial += measurement
        if arm in digests:
            serial += events + f'LOAD-SEQ-END {seq}\nEXIT: unregistered from user space\n'
        serial += f'DONE {arm}\n'
    serial += tail
    rows = check_pg(serial, digests, 30, '0-3')
    require(len(rows) == 32 and sum(arm == TRIAL for arm, _ in rows) == 12 and
            rows[1][1] == (1000, 12 / 30000, 2 / 30000, 200, 333, 0), 'fixture metrics')
    output = StringIO()
    with redirect_stdout(output):
        summarize(rows, TRIAL)
    require(one(r'^p99_us\t[0-9.]+\t[0-9.]+\t(\d+\t\d+\t\d+)\t', output.getvalue()) == '0\t0\t12',
            'identical tails must be ties')
    for previous, replacement, reason in (
        ('MEASURE 2 base', 'MEASURE 2 dsqempty', 'wrong order'),
        (f'LIVE-BINARY base {f}', f'LIVE-BINARY base {candidate}', 'wrong binary'),
        (links, '', 'wrong kfunc'),
        ('LATENCY 3000 200 333', 'LATENCY 3000 333 200', 'inconsistent work'),
        ('Cpus_allowed_list:\t0-3', 'Cpus_allowed_list:\t0-7', 'wrong PG affinity'),
        ('duration: 30 s', 'duration: 4 s', 'wrong duration'),
        ('LOAD-SEQ-END 1\n', 'LOAD-SEQ-END 2\n', 'wrong scheduler enable sequence'),
        ('EXIT: unregistered from user space', 'EXIT: watchdog', 'missing normal scheduler exit'),
        ('SCX_EV_BYPASS_DISPATCH 0\n', '', 'missing or invalid scheduler events'),
        (stats_row(2, counters0), '', 'missing or extra stats'),
        (stats_row(2, counters0), stats_row(1, counters0), 'wrong or reused stats map ID'),
        (stats_row(2, counters0), stats_row(2, counters1), 'invalid stats counter deltas'),
        ('MEASURE 1 E\n', 'MEASURE 1 E\n' + stats_row(1, counters0), 'missing or extra stats'),
        ('cpu  0 0 0 100 0 0 0 0 0 0', 'cpu  0 0 0 100 0 0 0 0', 'missing CPU records'),
        ('DONE E\n' + tail, tail + 'DONE E\n', 'guest did not finish once'),
    ):
        mutated = serial.replace(previous, replacement, 1)
        require(mutated != serial, 'unused mutation')
        try:
            check_pg(mutated, digests, 30, '0-3')
        except ValueError as exc:
            require(reason in str(exc), f'mutation hit wrong guard: {exc}')
        else:
            raise ValueError(f'reader accepted {reason}')

    service = head + f'AFFINITY-TEST-BINARY {worker}  /bin/rebind\n'
    seq = 0
    for arm in ARMS:
        if arm in digests:
            service += f'SERVICE-BINARY {arm} {digests[arm]}\n'
            service += f'LOAD-SEQ {seq} {seq + 1}\n'
            seq += 1
        if arm == TRIAL:
            service += links
        service += f'REBIND {arm}\n'
        service += ''.join(f'REBIND-WORKER {i} 448\n' for i in range(4))
        service += f'REBIND-DONE {arm}\n'
        if arm in digests:
            service += events + f'LOAD-SEQ-END {seq}\nEXIT: unregistered from user space\n'
        service += f'DONE {arm}\n'
    service += tail
    rebind = f'{worker}  rootfs/bin/rebind\n'
    check_service(service, digests, rebind)
    codegen_manifest = f'{f}  bin/base/scx_lertick\n{candidate}  bin/codegen/scx_lertick\n'
    codegen_digests = hashes(codegen_manifest, CODEGEN)
    def codegen_log(log):
        return log.replace(links, '').replace('7.0.0-dsqempty', '7.0.0-56-generic').replace(TRIAL, CODEGEN)
    require(len(check_pg(codegen_log(serial), codegen_digests, 30, '0-3', CODEGEN)) == 32,
            'codegen fixture window count')
    check_service(codegen_log(service), codegen_digests, rebind, CODEGEN)
    try:
        check_service(service.replace('REBIND-WORKER 3 448', 'REBIND-WORKER 3 447', 1), digests, rebind)
    except ValueError as exc:
        require('incomplete rebind' in str(exc), f'mutation hit wrong guard: {exc}')
    else:
        raise ValueError('reader accepted a missing rebind check')


if __name__ == '__main__':
    if sys.argv[1:] == ['--selftest']:
        selftest()
        print('guest reader selftest and sixteen controls passed')
        sys.exit(0)
    mode, serial_path, hash_path, *args = sys.argv[1:]
    trial = CODEGEN if mode.endswith('-codegen') else TRIAL
    mode = mode.removesuffix('-codegen')
    serial = Path(serial_path).read_text()
    digests = hashes(Path(hash_path).read_text(), trial)
    if mode == 'pg':
        seconds, mask = args
        summarize(check_pg(serial, digests, int(seconds), mask, trial), trial)
    else:
        require(mode == 'service', 'unknown reader mode')
        rebind_path, = args
        check_service(serial, digests, Path(rebind_path).read_text(), trial)
        print('service loader hashes, kfuncs and rebind receipts verified')
