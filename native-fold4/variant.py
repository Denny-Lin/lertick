# SPDX-License-Identifier: GPL-2.0-only
"""Generate a four-CPU ordinary scan without the numeric BPF iterator."""
import hashlib
from pathlib import Path
import sys


BASE = 'de552c3acc8bf143c64eebe98b71598ea794560786c3b19c4d5178fdd299f890'
ANCHOR = '''	if (fold_head(PREFERRED_DSQ(cpu), cpu, &best, &raw, &at, last, &whole))
		goto out;
	bpf_for(i, 0, cpus) {'''
FAST = '''	if (!last && cpus == 4 && (u32)cpu < 4) {
		/* Map 0, 1, 2 to the same ascending CPUs with @cpu removed. */
		if (fold_head(PREFERRED_DSQ(cpu == 0), cpu, &best,
			      &raw, &at, false, &whole) ||
		    fold_head(PREFERRED_DSQ(1 + (1 >= cpu)), cpu, &best,
			      &raw, &at, false, &whole))
			goto out;
		fold_head(PREFERRED_DSQ(2 + (2 >= cpu)), cpu, &best,
			  &raw, &at, false, &whole);
		goto out;
	}
'''


def build(base):
    if hashlib.sha256(base).hexdigest() != BASE:
        raise ValueError('F source identity')
    source = base.decode()
    if source.count(ANCHOR) != 1:
        raise ValueError('unexpected preferred scan')
    loop = '\tbpf_for(i, 0, cpus) {'
    return source.replace(ANCHOR, ANCHOR.replace(loop, FAST + loop))


if __name__ == '__main__':
    base, target = map(Path, sys.argv[1:])
    with target.open('x') as result:
        result.write(build(base.read_bytes()))
