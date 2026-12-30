# SPDX-License-Identifier: GPL-2.0
"""Inspect the generated little-endian BPF .text, rather than the C stub."""
import sys
from pathlib import Path


def counts(source):
    if not source or len(source) % 8:
        raise ValueError("invalid BPF code section")
    # BPF_STX | BPF_ATOMIC | BPF_DW with immediate BPF_OR | BPF_FETCH.
    fetch = 0
    unordered = 0
    for i in range(0, len(source), 8):
        if source[i] != 0xDB:
            continue
        op = int.from_bytes(source[i + 4:i + 8], "little")
        fetch += op == 0x41
        unordered += op == 0x40
    return fetch, unordered


def equal_barriers(base, variant):
    original = counts(base)
    changed = counts(variant)
    # There are at least four ordered ORs: find, progress pair, and two
    # head checks. Do not accept an added non-fetch OR in the trial.
    if original[0] < 4 or changed != original:
        raise ValueError(f"ordered OR counts differ: {original} vs {changed}")
    print("ordered OR counts:", original, changed)


base = Path(sys.argv[1]).read_bytes()
trial = Path(sys.argv[2]).read_bytes()
if sys.argv[3:] == ["--mutate"]:
    bad = bytearray(trial)
    i = next(i for i in range(0, len(bad), 8)
             if bad[i] == 0xDB and bad[i + 4:i + 8] == bytes([0x41, 0, 0, 0]))
    bad[i + 4] = 0x40
    try:
        equal_barriers(base, bad)
    except ValueError as error:
        if not str(error).startswith("ordered OR counts differ"):
            raise
        print("rejected planted non-fetch OR:", error)
    else:
        raise ValueError("mutation passed")
elif len(sys.argv) == 3:
    equal_barriers(base, trial)
else:
    raise SystemExit("expected baseline .text, trial .text, and optional --mutate")
