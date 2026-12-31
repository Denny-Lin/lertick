#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
headers=${1:?directory containing extracted candidate headers}
out=${2:?fresh destination for replay checks}
mkdir "$out"
cc -std=gnu11 -O2 -Wall -Wextra -I"$headers" dsqempty/replay.c -o "$out/replay"
"$out/replay" | tee "$out/clean.log"
for fault in skip-prev skip-active; do
    scratch="$out/$fault"
    mkdir "$scratch"
    cp "$headers"/*.h "$scratch/"
    python3 - "$scratch/cw-logic.h" "$fault" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
source = path.read_text()
original = 'scx_bpf_lab_group_empty(PREFERRED_DSQ(0), cpus))\n\t\tgoto out;'
if sys.argv[2] == 'skip-prev':
    changed = original.replace('goto out;', 'return;')
elif sys.argv[2] == 'skip-active':
    changed = original.replace('cpus))', 'cpus) + 1)')
else:
    raise ValueError(sys.argv[2])
assert source.count(original) == 1
path.write_text(source.replace(original, changed))
PY
    cc -std=gnu11 -O2 -I"$scratch" dsqempty/replay.c -o "$scratch/replay"
    rc=0
    "$scratch/replay" > "$scratch/result.log" 2>&1 || rc=$?
    case "$fault" in
        skip-prev) expected=62; pattern='check 52 failed: scan.dsq == SCX_DSQ_INVALID && scan.plist_seen' ;;
        skip-active) expected=63; pattern='check 53 failed: scan.dsq == PREFERRED_DSQ(0) && scan.unsure' ;;
    esac
    printf '%s %s\n' "$fault" "$rc"
    cat "$scratch/result.log"
    test "$rc" = "$expected"
    grep -Fx "$pattern" <(sed -E 's/^line [0-9]+ //' "$scratch/result.log")
done
