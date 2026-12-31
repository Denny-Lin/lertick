#!/bin/bash
set -euo pipefail
for tag in base affcache raw wide enqueue; do
    expected=0
    case "$tag" in
        base|affcache) headers="replay-$tag/clean" ;;
        raw|wide|enqueue)
            headers="affcache-$tag-fixture"
            mkdir "$headers"
            cp replay-affcache/clean/{intf.h,cw-types.h,cw-logic.h,cw-loop-host.h} "$headers/"
            python3 - "$tag" "$headers/cw-logic.h" <<'PY'
from pathlib import Path
import sys

kind, name = sys.argv[1:]
path = Path(name)
before, after = {
    'raw': ('mask = READ_ONCE(p->cpus_ptr->bits[0]);',
            'mask = READ_ONCE(p->cpus_ptr->bits[0]) & 15;'),
    'wide': ('return n && n <= 64 &&', 'return n && n <= 65 &&'),
    'enqueue': ('list_of(p, cpu, tctx, true, &alone)',
                'list_of(p, cpu, NULL, true, &alone)'),
}[kind]
source = path.read_text()
assert source.count(before) == 1
path.write_text(source.replace(before, after))
PY
            case "$tag" in raw) expected=61 ;; wide) expected=62 ;; enqueue) expected=64 ;; esac ;;
    esac
    cc -std=gnu11 -O2 -Wall -Wextra -I"$headers" -Ireplay affcache/order.c -o affcache-order
    rc=0
    ./affcache-order > "result/affcache-$tag.log" 2>&1 || rc=$?
    cat "result/affcache-$tag.log"
    printf '%s\n' "$rc" > "result/affcache-$tag.rc"
    test "$rc" = "$expected"
    case "$tag" in
        raw) grep -Eq 'check 51 failed: id == 19' "result/affcache-$tag.log" ;;
        wide) grep -Eq 'check 52 failed: lookup\(p, true, &alone\) == 4' "result/affcache-$tag.log" ;;
        enqueue) grep -Eq 'check 54 failed: host_slot_count == fast_probes' "result/affcache-$tag.log" ;;
        *) grep -Fxq 'affinity memo lookup and fallback cases passed' "result/affcache-$tag.log" ;;
    esac
done
