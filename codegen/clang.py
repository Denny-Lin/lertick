#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Apply exactly one recorded option set to the actual Lertick BPF compile."""
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import subprocess
import sys

OPTIONS = {
    'O1': ('-O1',),
    'O3': ('-O3',),
    'Os': ('-Os',),
    'Oz': ('-Oz',),
    'O2-nounroll': ('-O2', '-fno-unroll-loops'),
    'O3-nounroll': ('-O3', '-fno-unroll-loops'),
}
SEED = 20261231
COMPILER = '/usr/bin/clang-20'
OPTIMIZATION = {'-O0', '-O1', '-O2', '-O3', '-Os', '-Oz', '-Og', '-Ofast'}


def selected():
    return random.Random(SEED).sample(list(OPTIONS), 3)


def is_lertick_bpf(args, source=None):
    targets = ('bpf', 'bpfel', 'bpfeb')
    target = any(a in ('-target', '--target') and b in targets for a, b in zip(args, args[1:]))
    target |= any(arg in {f'--target={value}' for value in targets} for arg in args)
    candidates = [Path(arg) for arg in args if Path(arg).name == 'main.bpf.c']
    return target and '-c' in args and any(source is None or candidate.resolve() == source
                                         for candidate in candidates)


def final_args(args, arm, candidate):
    if not is_lertick_bpf(args):
        return args
    levels = [arg for arg in args if arg in OPTIMIZATION]
    if not levels or levels[-1] != '-O2' or any(arg in ('-funroll-loops', '-fno-unroll-loops') for arg in args):
        raise ValueError('the baseline compile flags changed')
    if arm == 'base':
        return args
    if arm != 'codegen' or candidate not in selected():
        raise ValueError('unknown compiler arm')
    return [*args, *OPTIONS[candidate]]


def temporary_paths(args, root):
    if args.count('-o') != 1 or args.index('-o') == len(args) - 1:
        raise ValueError('missing or ambiguous raw object output')
    output_pos = args.index('-o') + 1
    output = Path(args[output_pos])
    path = output.relative_to(root)
    if len(path.parts) != 2 or not path.parts[0].startswith('.tmp') or path.name != 'main.bpf.c':
        raise ValueError('unexpected raw object output in pinned libbpf-cargo')
    headers = []
    for i, arg in enumerate(args[:-1]):
        if arg != '-I':
            continue
        possible = Path(args[i + 1])
        if not possible.is_relative_to(root):
            continue
        parts = possible.relative_to(root).parts
        if len(parts) != 3 or not parts[0].startswith('.tmp') or parts[1:] != ('bpf', 'src'):
            raise ValueError('unexpected temporary header path in pinned libbpf-cargo')
        headers.append(i + 1)
    if len(headers) > 1:
        raise ValueError('ambiguous temporary libbpf headers')
    return output_pos, headers


def header_manifest(directory):
    return [[str(path.relative_to(directory)), sha256(path.read_bytes()).hexdigest()]
            for path in sorted(directory.rglob('*')) if path.is_file()]


def selftest():
    assert selected() == ['Os', 'O3-nounroll', 'O1']
    args = ['-target', 'bpf', '-g', '-O2', '-c', 'src/bpf/main.bpf.c', '-o', 'bpf.bpf.o']
    assert final_args(args, 'base', 'Os') == args
    assert final_args(args, 'codegen', 'O3-nounroll') == args + ['-O3', '-fno-unroll-loops']
    assert final_args(['-v', '-E', '-'], 'codegen', 'O1') == ['-v', '-E', '-']
    assert final_args(['-target', 'bpf', '-c', 'other.bpf.c'], 'codegen', 'O1') == ['-target', 'bpf', '-c', 'other.bpf.c']
    for wrong, variant in ((args + ['-O3'], 'Os'), (args, 'Oz')):
        try:
            final_args(wrong, 'codegen', variant)
        except ValueError:
            continue
        raise ValueError('wrong compiler configuration passed')
    print('draw, compile scope and wrong flag controls passed')


def main():
    args = sys.argv[1:]
    executable = Path(sys.argv[0]).name
    if executable == 'clang.py' and args == ['--selftest']:
        selftest()
        return
    if executable == 'clang.py' and args == ['--draw']:
        print('\n'.join(selected()))
        return
    arm = {'clang-base': 'base', 'clang-codegen': 'codegen'}[executable]
    trial = os.environ['LERTICK_CODEGEN_VARIANT']
    source = Path(os.environ['LERTICK_CODEGEN_SOURCE']).resolve()
    if not is_lertick_bpf(args, source):
        os.execv(COMPILER, [COMPILER, *args])
    final = final_args(args, arm, trial)
    temp = Path(os.environ['TMPDIR'])
    output, includes = temporary_paths(args, temp)
    headers = [header_manifest(Path(args[i])) for i in includes]
    if not all(headers):
        raise ValueError('empty vendored libbpf headers')
    path = Path(os.environ['LERTICK_CODEGEN_RECEIPT'])
    with path.open('x') as receipt:
        status = subprocess.run([COMPILER, *final], check=False).returncode
        digest = None
        if status == 0:
            raw = Path(args[output]).read_bytes()
            with path.with_name(f'{arm}.clang.bpf.o').open('xb') as saved:
                saved.write(raw)
            digest = sha256(raw).hexdigest()
        json.dump({'arm': arm, 'variant': trial, 'compiler': COMPILER, 'original': args,
                   'actual': final, 'temporary': str(temp), 'headers': headers,
                   'clang_sha': digest, 'status': status, 'source': str(source)}, receipt)
        receipt.write('\n')
    sys.exit(status if status >= 0 else 128 - status)


if __name__ == '__main__':
    main()
