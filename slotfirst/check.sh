#!/bin/bash
set -euo pipefail
for tag in base slotfirst restart missing; do
    case "$tag" in
        base|slotfirst) headers="replay-$tag/clean"; expect=0 ;;
        restart) headers=probe-restart; expect=41 ;;
        missing) headers=probe-missing; expect=40 ;;
    esac
    if [ "$expect" != 0 ]; then
        mkdir "$headers"
        cp replay-slotfirst/clean/{intf.h,cw-loop-host.h} "$headers/"
        python3 - "$tag" "$headers" <<'PY'
import sys
from pathlib import Path

source = Path("replay-slotfirst/clean/main.bpf.c").read_text()
tag, destination = sys.argv[1:]
old, new = {
    "restart": ("bpf_for(i, 1, LIST_SLOTS)", "bpf_for(i, 0, LIST_SLOTS)"),
    "missing": ("if (eq < 0)\n\t\treturn 0;", "if (eq < 0)\n\t\treturn -1;"),
}[tag]
assert source.count(old) == 1
(Path(destination) / "main.bpf.c").write_text(source.replace(old, new))
PY
        python3 replay/cw-extract.py "$headers/main.bpf.c" "$headers"
    fi
    cc -std=gnu11 -O2 -Wall -Wextra -I"$headers" -Ireplay slotfirst/order.c -o slot-order
    rc=0
    ./slot-order > "result/slot-$tag.log" 2>&1 || rc=$?
    printf '%s\n' "$rc" > "result/slot-$tag.rc"
    cat "result/slot-$tag.log"
    test "$rc" = "$expect"
done
grep -Fx 'slot probes, publication and wraparound agree' result/slot-base.log
cmp result/slot-base.log result/slot-slotfirst.log
grep -Ex 'line [0-9]+ check 31 failed: host_slot_count == probe_count' result/slot-restart.log
grep -Ex 'line [0-9]+ check 30 failed: id == expected' result/slot-missing.log
