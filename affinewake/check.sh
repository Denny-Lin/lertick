#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
tag=${1:?arm}
base="replay-$tag/clean"
on=0
if test "$tag" = priorcpu; then on=1; fi
cc -std=gnu11 -O2 -DPRIORCPU="$on" -I"$base" affinewake/check.c -o affine-wake-check
./affine-wake-check | tee "result/$tag-affinity-rank.txt"
if test "$on" -eq 0; then exit; fi
cmp result/base-affinity-rank.txt result/priorcpu-affinity-rank.txt
mkdir affinity-faults
for fault in target mask online fork low-mask; do
    stub="affinity-faults/$fault"
    mkdir "$stub"
    cp "$base"/{cw-check.c,cw-logic.h,cw-types.h,intf.h} "$stub/"
    wanted=$(python3 - "$stub/cw-logic.h" "$fault" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
src = path.read_text()
old, new, code = {
    "target": ("return usable ? old : -1;", "return usable ? 2 : -1;", 61),
    "mask": ("if (slot_holds(s, p->cpus_ptr) != 1)",
             "if (false && slot_holds(s, p->cpus_ptr) != 1)", 62),
    "low-mask": ("if (slot_holds(s, p->cpus_ptr) != 1)",
                 "if (p->cpus_ptr->bits[0] && slot_holds(s, p->cpus_ptr) != 1)", 72),
    "online": ("return usable ? old : -1;", "return (usable || !usable) ? old : -1;", 63),
    "fork": ("if (!(flags & SCX_WAKE_TTWU) || (flags & SCX_WAKE_FORK) ||",
             "if (!(flags & SCX_WAKE_TTWU) ||", 64),
}[sys.argv[2]]
if src.count(old) != 1:
    raise ValueError(f"source marker {old!r}")
path.write_text(src.replace(old, new))
print(code)
PY
)
    cc -std=gnu11 -O2 -DPRIORCPU=1 -I"$stub" affinewake/check.c -o "$stub/check"
    status=0
    "$stub/check" > "$stub/stdout" 2> "result/affinity-fault-$fault.err" || status=$?
    test "$status" = "$wanted"
    grep -Fx "wake placement check $wanted failed" "result/affinity-fault-$fault.err"
done
