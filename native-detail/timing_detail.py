# SPDX-License-Identifier: GPL-2.0-only
"""Generate a diagnostic copy of F for ordinary head reads and move routes."""
from pathlib import Path
import sys

from timing_copy import build as timing_copy


def replace(text, before, after, expected=1):
    if text.count(before) != expected:
        raise ValueError(f'unexpected source for {before!r}')
    return text.replace(before, after)


def scan(source):
    start = source.index('__noinline u64 earliest_allowed(')
    end = source.index('\n}', start) + 2
    code = replace(source[start:end], 'u64 *at)', 'u64 *at, bool last)')
    code = replace(code, '\tu64 queued;', '\tu64 queued, started = last ? 0 : sample_begin();')
    code = replace(code, '''			if (n < 0)
				return VTIME_UNSURE;
			if (!n)
				return 0;''', '''			if (n < 0) {
				if (!last)
					sample_end(6, started);
				return VTIME_UNSURE;
			}
			if (!n)
				goto empty;''')
    code = replace(code, '''	if (!p)
		return 0;
	/* @dsq''', '''	if (!p)
		goto empty;
	if (!last)
		sample_end(5, started);
	started = last ? 0 : sample_begin();
	/* @dsq''')
    code = replace(code, '		return VTIME_UNSURE;\n	if', '		goto unsure;\n	if', expected=2)
    code = replace(code, '''	return queued;''', '''	if (!last)
		sample_end(7, started);
	return queued;

empty:
	if (!last)
		sample_end(4, started);
	return 0;

unsure:
	if (!last)
		sample_end(8, started);
	return VTIME_UNSURE;''')
    source = source[:start] + code + source[end:]
    source = replace(source, 'earliest_allowed(dsq, cpu, &at)', 'earliest_allowed(dsq, cpu, &at, sc->last)', 2)
    return replace(source, 'earliest_allowed(dsq, cpu, &a)', 'earliest_allowed(dsq, cpu, &a, last)', 2)


def build(source):
    source = timing_copy(source)
    source = replace(source, 'slot &= 3;', 'slot &= 15;')
    source = replace(source, '''static __noinline int sample_end(u32 slot, u64 start)
{
	u64 elapsed = start ? bpf_ktime_get_ns() - start : 0;''',
                     '''static __noinline int record_sample(u32 slot, u64 start, u64 elapsed)
{''')
    close = '''		row->elapsed_ns[slot] += elapsed;
	}
	return 0;
}'''
    source = replace(source, close, close + '''

static __always_inline int sample_end(u32 slot, u64 start)
{
	return record_sample(slot, start, start ? bpf_ktime_get_ns() - start : 0);
}''')
    source = scan(source)
    return replace(source, '''		return scx_bpf_dsq_move(BPF_FOR_EACH_ITER, p,
					SCX_DSQ_LOCAL_ON | (u32)cpu, 0);''', '''		s32 origin = scx_bpf_task_cpu(p);
		u64 started = sample_begin();
		bool ok = scx_bpf_dsq_move(BPF_FOR_EACH_ITER, p,
					   SCX_DSQ_LOCAL_ON | (u32)cpu, 0);
		u64 elapsed = started ? bpf_ktime_get_ns() - started : 0;
		u32 slot = 12;

		if (ok) {
			s32 destination = scx_bpf_task_cpu(p);

			slot = destination != cpu ? 11 : origin == cpu ? 9 : 10;
		}
		record_sample(slot, started, elapsed);
		return ok;''')


if __name__ == '__main__':
    base, target = map(Path, sys.argv[1:])
    text = build(base.read_bytes())
    with target.open('x') as output:
        output.write(text)
