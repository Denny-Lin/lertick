#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
clean=${1:?replay headers}
for mutant in miss-error miss-reread; do
    dir="peekcount-$mutant"
    mkdir "$dir"
    expected=$(python3 - "$mutant" "$dir" <<'PY'
from pathlib import Path
import sys

old, new, case = {
    "miss-error": ("if (n < 0)", "if (false)", 6),
    "miss-reread": ("if (!n)", "if (n >= 0)", 8),
}[sys.argv[1]]
src = Path("head.h").read_text()
if src.count(old) != 1:
    raise ValueError(f"unexpected source marker: {old}")
(Path(sys.argv[2]) / "head.h").write_text(src.replace(old, new, 1))
print(case)
PY
)
    cc -std=gnu11 -O2 -DOWNER=0 -DPEEKCOUNT=1 -I"$dir" -I"$clean" replay/heads.c -o "$dir/check"
    rc=0
    "$dir/check" > "$dir/stdout" 2> "result/$mutant.err" || rc=$?
    test "$rc" -eq "$((50+expected))"
    grep -Fx "head check case $expected" "result/$mutant.err"
done
