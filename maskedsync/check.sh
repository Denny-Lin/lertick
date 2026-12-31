#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
tag=${1:?arm}
case "$tag" in
    base) on=0 ;;
    maskedsync) on=1 ;;
    *) exit 2 ;;
esac
base="replay-$tag/clean"
cc -std=gnu11 -O2 -DMASKEDSYNC="$on" -I"$base" maskedsync/check.c -o masked-wake-check
./masked-wake-check | tee "result/$tag-mask-rank.txt"
if test "$on" -eq 0; then exit; fi
cmp result/base-mask-rank.txt result/maskedsync-mask-rank.txt
mkdir mask-sync-faults
for fault in keep-sync clear-extra skip-fork skip-mask skip-same skip-waker narrow; do
    stub="mask-sync-faults/$fault"
    mkdir "$stub"
    cp "$base"/{cw-check.c,cw-logic.h,cw-types.h,intf.h} "$stub/"
    wanted=$(python3 - "$stub/cw-logic.h" "$fault" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
src = path.read_text()
old, new, code = {
    "keep-sync": ("wake_flags &= ~(u64)SCX_WAKE_SYNC;", "wake_flags &= ~0ULL;", 81),
    "clear-extra": ("wake_flags &= ~(u64)SCX_WAKE_SYNC;",
                    "wake_flags &= ~(SCX_WAKE_SYNC | (1ULL << 39));", 81),
    "skip-fork": ("flags & (SCX_WAKE_TTWU | SCX_WAKE_SYNC | SCX_WAKE_FORK)",
                  "flags & (SCX_WAKE_TTWU | SCX_WAKE_SYNC)", 82),
    "skip-mask": ("return slot_holds(s, p->cpus_ptr) == 1;", "return true;", 85),
    "skip-same": ("this == (u32)scx_bpf_task_cpu(p)", "false", 87),
    "skip-waker": ("!bpf_cpumask_test_cpu(this, p->cpus_ptr))", "false)", 86),
    "narrow": ("return slot_holds(s, p->cpus_ptr) == 1;",
               "return !p->cpus_ptr->bits[0] || slot_holds(s, p->cpus_ptr) == 1;", 93),
}[sys.argv[2]]
if src.count(old) != 1:
    raise ValueError(f"source marker {old!r}")
path.write_text(src.replace(old, new))
print(code)
PY
)
    cc -std=gnu11 -O2 -DMASKEDSYNC=1 -I"$stub" maskedsync/check.c -o "$stub/check"
    status=0
    "$stub/check" > "$stub/stdout" 2> "result/mask-sync-fault-$fault.err" || status=$?
    test "$status" = "$wanted"
    grep -Fx "default wake flags check $wanted failed" "result/mask-sync-fault-$fault.err"
done
