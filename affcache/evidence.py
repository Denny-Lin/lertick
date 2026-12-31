# SPDX-License-Identifier: GPL-2.0-only
"""Check guest load receipts against the binaries built in this job."""
from pathlib import Path
import re
import sys

ARMS = ('base', 'affcache', 'E')
PG_ORDER = '''E
base base base affcache affcache base affcache base base affcache
base base affcache base base affcache base affcache affcache base
base base base affcache affcache base base affcache affcache base E'''.split()


def sha(path, label):
    pattern = rf'^([a-f0-9]{{64}})  {re.escape(label)}$'
    found = re.findall(pattern, path.read_text(), re.M)
    if len(found) != 1:
        raise ValueError(f'{path}: expected one digest for {label}')
    return found[0]


def receipts(block, tag):
    return [line for line in block.splitlines() if line.startswith(tag + ' ')]


def validate(pg, service):
    digests = {tag: sha(pg / 'hashes', f'bin/{tag}/scx_lertick') for tag in ARMS[:2]}
    if len(set(digests.values())) != 2:
        raise ValueError('the F and candidate executables are identical')
    pg_log = (pg / 'serial.log').read_text()
    head, *rows = re.split(r'^MEASURE ', pg_log, flags=re.M)
    if receipts(head, 'LIVE-BINARY'):
        raise ValueError('unexpected loader receipt before the first PostgreSQL window')
    for index, (row, arm) in enumerate(zip(rows, PG_ORDER, strict=True), 1):
        expected = [f'LIVE-BINARY {arm} {digests[arm]}'] if arm in digests else []
        if (not row.startswith(f'{index} {arm}\n') or
                receipts(row, 'LIVE-BINARY') != expected or receipts(row, 'DONE') != [f'DONE {arm}']):
            raise ValueError(f'PostgreSQL window {index}: wrong order or executable receipt')

    service_log = (service / 'serial.log').read_text()
    worker_sha = sha(service / 'rebind-binary', 'rootfs/bin/rebind')
    if receipts(service_log, 'AFFINITY-TEST-BINARY') != [f'AFFINITY-TEST-BINARY {worker_sha}  /bin/rebind']:
        raise ValueError('the guest affinity worker executable differs')
    *blocks, tail = re.split(r'^DONE ([^\n]+)$', service_log, flags=re.M)
    if receipts(tail, 'SERVICE-BINARY') or tuple(blocks[1::2]) != ARMS:
        raise ValueError('service arms are out of order or incomplete')
    for block, arm in zip(blocks[::2], ARMS, strict=True):
        expected = [f'SERVICE-BINARY {arm} {digests[arm]}'] if arm in digests else []
        if receipts(block, 'SERVICE-BINARY') != expected:
            raise ValueError(f'service {arm}: wrong executable receipt')


if __name__ == '__main__':
    pg, service = map(Path, sys.argv[1:])
    validate(pg, service)
    print('PostgreSQL and service loader hashes and affinity worker hash agree')
