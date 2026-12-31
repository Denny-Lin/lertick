#!/bin/bash
set -euo pipefail
for tag in base remotetie no-ring ignore-age rotate-read overwrite-above; do
    ring=1
    case "$tag" in
        base) ring=0; headers=replay-base/clean; want=0 ;;
        remotetie) headers=replay-remotetie/clean; want=0 ;;
        no-ring) want=42 ;;
        ignore-age) want=48 ;;
        rotate-read) want=41 ;;
        overwrite-above) want=52 ;;
    esac
    if [ "$want" != 0 ]; then
        headers="tie-$tag"
        mkdir "$headers"
        cp replay-remotetie/clean/{intf.h,cw-loop-host.h} "$headers/"
        python3 - "$tag" "$headers" <<'PY'
from pathlib import Path
import sys

tag, directory = sys.argv[1:]
source = Path("remotetie.c").read_text()
old, new = {
    "no-ring": ("a == *at && (u32)*best", "false && (u32)*best"),
    "ignore-age": ("a == *at && (u32)*best", "(u32)*best"),
    "rotate-read": (
        "if (i != (u32)cpu &&\n\t\t    fold_head(PREFERRED_DSQ(i),",
        "if ((i + 1) % cpus != (u32)cpu &&\n\t\t    fold_head(PREFERRED_DSQ((i + 1) % cpus),",
    ),
    "overwrite-above": ("a == *at && (u32)*best < (u32)cpu &&", "a == *at &&"),
}[tag]
assert source.count(old) == 1
(Path(directory) / "main.bpf.c").write_text(source.replace(old, new))
PY
        python3 replay/cw-extract.py "$headers/main.bpf.c" "$headers"
    fi
    cc -std=gnu11 -O2 -Wall -Wextra -DRING="$ring" -I"$headers" -Ireplay remotetie/order.c -o tie-order
    rc=0
    ./tie-order > "result/tie-$tag.log" 2>&1 || rc=$?
    cat "result/tie-$tag.log"
    test "$rc" = "$want"
done
cmp result/tie-base.log result/tie-remotetie.log
grep -Ex 'line [0-9]+ check 32 failed: got == winner && host_found.raw == TIE_KEY' result/tie-no-ring.log
grep -Ex 'line [0-9]+ check 38 failed: choose\(1, false\) == PREFERRED_DSQ\(0\)' result/tie-ignore-age.log
grep -Ex 'line [0-9]+ check 31 failed: !memcmp\(host_heads, expected, length \* sizeof\(\*expected\)\)' result/tie-rotate-read.log
grep -Ex 'line [0-9]+ check 42 failed: choose\(1, false\) == winner' result/tie-overwrite-above.log
