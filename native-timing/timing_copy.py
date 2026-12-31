# SPDX-License-Identifier: GPL-2.0-only
"""Wrap the unchanged scan and move implementations for sampled timing."""
import hashlib
from pathlib import Path
import sys


BASE = 'de552c3acc8bf143c64eebe98b71598ea794560786c3b19c4d5178fdd299f890'

RECORD = '''
struct native_cost {
	u64 calls[16];
	u64 samples[16];
	u64 elapsed_ns[16];
};

struct {
	__uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
	__uint(max_entries, 1);
	__type(key, u32);
	__type(value, struct native_cost);
} fc_cost SEC(".maps");

static __always_inline u64 sample_begin(void)
{
	return (bpf_get_prandom_u32() & 63) ? 0 : bpf_ktime_get_ns();
}

static __noinline int sample_end(u32 slot, u64 start)
{
	u64 elapsed = start ? bpf_ktime_get_ns() - start : 0;
	u32 zero = 0;
	struct native_cost *row = bpf_map_lookup_elem(&fc_cost, &zero);

	if (!row)
		return 0;
	/* Preserve the bound when Clang narrows a caller's C bool. */
	barrier_var(slot);
	slot &= 3;
	row->calls[slot]++;
	if (start) {
		row->samples[slot]++;
		row->elapsed_ns[slot] += elapsed;
	}
	return 0;
}
'''


def wrap(source, result, name, args, call, slot):
    header = f'__noinline {result} {name}({args})'
    if source.count(header) != 1:
        raise ValueError(f'unexpected definition of {name}')
    a = source.index(header)
    b = source.index('\n}', a) + 2
    original = source[a:b]
    renamed = original.replace(header, header.replace(f' {name}(', f' untimed_{name}('), 1)
    wrapper = f'''

{header}
{{
	u64 start = sample_begin();
	{result} result = untimed_{name}({call});

	sample_end({slot}, start);
	return result;
}}'''
    return source[:a] + renamed + wrapper + source[b:]


def build(source):
    if hashlib.sha256(source).hexdigest() != BASE:
        raise ValueError('F source digest mismatch')
    source = source.decode()
    if source.count('UEI_DEFINE(uei);') != 1:
        raise ValueError('missing probe insertion point')
    source = source.replace('UEI_DEFINE(uei);', 'UEI_DEFINE(uei);\n' + RECORD)
    source = wrap(source, 'u64', 'earliest_queue', 's32 cpu, u32 plist, u64 pk, bool last',
                  'cpu, plist, pk, last', 'last ? 1 : 0')
    return wrap(source, 'bool', 'move_found', 'u64 dsq, s32 cpu, u64 vtime',
                'dsq, cpu, vtime', 'result ? 2 : 3')


if __name__ == '__main__':
    base, target = map(Path, sys.argv[1:])
    with target.open('x') as output:
        output.write(build(base.read_bytes()))
