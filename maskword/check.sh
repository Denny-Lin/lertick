#!/bin/bash
set -euo pipefail
for tag in base maskword no-id-bound no-word-size no-width-bound; do
    fast=1
    case "$tag" in
        base) fast=0; headers=replay-base/clean; want=0 ;;
        maskword) headers=replay-maskword/clean; want=0 ;;
        no-id-bound) want=44 ;;
        no-word-size) want=45 ;;
        no-width-bound) want=46 ;;
    esac
    if [ "$want" != 0 ]; then
        headers="mask-$tag"
        mkdir "$headers"
        cp replay-maskword/clean/{intf.h,cw-loop-host.h} "$headers/"
        python3 - "$tag" "$headers" <<'PY'
import sys
from pathlib import Path

tag, out = sys.argv[1:]
src = Path("maskword.c").read_text()
old, new = {
    "no-id-bound": ("limit <= 64 && cpu < limit)", "limit <= 64)"),
    "no-word-size": ("bpf_core_field_size(mask->bits[0]) == sizeof(u64)", "true"),
    "no-width-bound": ("limit <= 64 && cpu < limit)", "cpu < limit)"),
}[tag]
assert src.count(old) == 1
(Path(out) / "main.bpf.c").write_text(src.replace(old, new))
PY
        python3 replay/cw-extract.py "$headers/main.bpf.c" "$headers"
    fi
    cc -std=gnu11 -O2 -Wall -Wextra -DFAST_WORD="$fast" -I"$headers" -Ireplay maskword/check.c -o mask-word
    rc=0
    ./mask-word > "result/mask-$tag.log" 2>&1 || rc=$?
    cat "result/mask-$tag.log"
    test "$rc" = "$want"
done
cmp result/mask-base.log result/mask-maskword.log
grep -Ex 'line [0-9]+ check 34 failed: head_on_cpu\(cpu, mask\) == allowed' result/mask-no-id-bound.log
grep -Ex 'line [0-9]+ check 35 failed: host_mask_tests == \(!FAST_WORD \|\| fallback\)' result/mask-no-word-size.log
grep -Ex 'line [0-9]+ check 36 failed: host_mask_tests == \(!FAST_WORD \|\| fallback\)' result/mask-no-width-bound.log
