# SPDX-License-Identifier: GPL-2.0-only
"""Check that both loaders differ only by the recorded BPF compiler options."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from clang import COMPILER, final_args, is_lertick_bpf, selected, temporary_paths


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def validate(receipt, arm, variant, cargo_out, temp, source, raw_digest):
    require(receipt.keys() == {'arm', 'variant', 'compiler', 'original', 'actual',
                               'temporary', 'headers', 'clang_sha', 'status', 'source'},
            'wrong compile receipt fields')
    require((receipt['arm'], receipt['variant'], receipt['compiler'], receipt['source'],
             receipt['temporary'], receipt['status']) == (arm, variant, COMPILER, str(source), str(temp), 0),
            'wrong compile receipt identity')
    original, actual = receipt['original'], receipt['actual']
    require(is_lertick_bpf(original) and actual == final_args(original, arm, variant),
            'unexpected effective BPF flags')
    require(receipt['clang_sha'] == raw_digest, 'wrong raw Clang object digest')
    output_pos, includes = temporary_paths(original, temp)
    headers = receipt['headers']
    require(len(headers) == len(includes) and all(headers), 'missing vendored header digests')
    out_prefix = re.compile(rf'^(-I|-isystem|-iquote)?{re.escape(str(cargo_out))}(?=/|$)')
    canonical = [out_prefix.sub(lambda match: (match[1] or '') + '<cargo-out>', arg)
                 for arg in original]
    canonical[output_pos] = '<clang-object>'
    for pos in includes:
        canonical[pos] = '<vendor-headers>'
    return {'command': canonical, 'headers': headers}


def validate_build(out, tag, variant):
    messages = [json.loads(line) for line in (out / f'{tag}.cargo.jsonl').read_text().splitlines()]
    executable = Path('scx/target/release/scx_lertick').resolve(strict=True)
    artifacts = [m for m in messages if m.get('reason') == 'compiler-artifact' and
                 m.get('executable') and Path(m['executable']).resolve() == executable and
                 m['target']['name'] == 'scx_lertick' and m['target']['kind'] == ['bin']]
    require(len(artifacts) == 1 and artifacts[0]['fresh'] is False, 'loader was not rebuilt')
    scripts = [m for m in messages if m.get('reason') == 'build-script-executed' and
               m.get('package_id') == artifacts[0]['package_id']]
    require(len(scripts) == 1, 'missing or ambiguous BPF build path')
    obj = (Path(scripts[0]['out_dir']) / 'bpf.bpf.o').resolve(strict=True)
    saved = out / f'{tag}.bpf.o'
    require(obj.is_relative_to(Path('scx').resolve()) and obj.read_bytes() == saved.read_bytes(),
            'saved object differs from Cargo output')
    binary = (Path('bin') / tag / 'scx_lertick').read_bytes()
    require(saved.stat().st_size > 0 and saved.read_bytes() in binary,
            'recorded BPF object is absent from the saved loader')
    raw = (out / f'{tag}.clang.bpf.o').read_bytes()
    require(raw.startswith(b'\x7fELF'), 'the raw compiler output is not ELF')
    temp = (Path('scratch/tmp') / tag).resolve(strict=True)
    source = Path('scx/scheds/experimental/scx_lertick/src/bpf/main.bpf.c').resolve(strict=True)
    receipt = json.loads((out / f'{tag}.flags.json').read_text())
    return validate(receipt, tag, variant, obj.parent, temp, source, sha256(raw).hexdigest())


def selftest():
    base, trial = Path('/fixture/base'), Path('/fixture/codegen')
    source = Path('/fixture/src/main.bpf.c')
    digest = 'a' * 64
    def example(arm, temp):
        args = ['-I', str(temp / '.tmpY/bpf/src'), '-target', 'bpf', '-O2',
                '-c', str(source), '-o', str(temp / '.tmpX/main.bpf.c')]
        return dict(arm=arm, variant='Os', compiler=COMPILER, original=args,
                    actual=final_args(args, arm, 'Os'), temporary=str(temp),
                    headers=[[['bpf/bpf.h', 'b' * 64]]], clang_sha=digest,
                    status=0, source=str(source))
    f, candidate = example('base', base), example('codegen', trial)
    out = Path('/fixture/cargo-out')
    require(validate(f, 'base', 'Os', out, base, source, digest) ==
            validate(candidate, 'codegen', 'Os', out, trial, source, digest), 'temporary path normalization')
    for bad, path, expected in (
        (dict(candidate, compiler='/usr/bin/clang'), trial, 'wrong compile receipt identity'),
        (dict(candidate, actual=candidate['original']), trial, 'unexpected effective BPF flags'),
        (dict(candidate, clang_sha='c' * 64), trial, 'wrong raw Clang object digest'),
        (dict(candidate, headers=[]), trial, 'missing vendored header digests'),
        (candidate, base, 'wrong compile receipt identity'),
    ):
        try:
            validate(bad, 'codegen', 'Os', out, path, source, digest)
        except ValueError as error:
            require(str(error) == expected, f'compile control hit the wrong guard: {error}')
        else:
            raise ValueError(f'compile control passed: {expected}')
    print('compiler receipt controls passed')


if __name__ == '__main__':
    if sys.argv[1:] == ['--selftest']:
        selftest()
    else:
        out, variant, tag = sys.argv[1:]
        require(variant in selected(), 'not a drawn compiler configuration')
        require(tag in ('base', 'codegen'), 'unknown compile arm')
        print(json.dumps(validate_build(Path(out), tag, variant)))
