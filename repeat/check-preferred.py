# SPDX-License-Identifier: GPL-2.0
"""Extract the types and function bodies used by the preferred scan test."""
import sys
from pathlib import Path

p = Path(sys.argv[1]).read_text()
markers = ('struct scan {', 'static __always_inline void weigh_head(',
           'static __always_inline bool fold_head(')
if 'struct preferred_heads {' in p:
    markers += ('struct preferred_heads {', '__noinline int preferred_block(')
if 'struct preferred_loop {' in p:
    markers += ('struct preferred_loop {', 'static long preferred_loop_step(')
markers += ('static __always_inline void weigh_all(',)
for marker in markers:
    if p.count(marker) != 1:
        raise ValueError(marker)
    start = p.index(marker)
    end = p.index('\n}', start) + 2
    print(p[start:end] + (';' if marker.startswith('struct ') else ''))
