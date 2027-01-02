#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
mkdir -p result/replay
python3 -B - <<'PY'
from pathlib import Path
source = Path("result/direct.bpf.c").read_text()
for key, old, new in (
    ('bypass', 'found && !i && dsq == PREFERRED_DSQ(cpu)', 'found && false'),
    ('retry', 'found && !i && dsq == PREFERRED_DSQ(cpu)', 'found && dsq == PREFERRED_DSQ(cpu)'),
    ('late', '!time_after(p->scx.dsq_vtime, found->raw)', 'true'),
):
    if source.count(old) != 1:
        raise ValueError(key)
    Path('result/replay', key + '.bpf.c').write_text(source.replace(old, new))
PY
for tag in base direct bypass retry late; do
    dir=result/replay/"$tag"
    mkdir "$dir"
    case "$tag" in
        base) candidate=src/bpf/main.bpf.c ;;
        direct) candidate=result/direct.bpf.c ;;
        *) candidate=result/replay/"$tag".bpf.c ;;
    esac
    cp replay/{cw-check,preferred-order,wrong-long}.c native-fold4/four-order.c native-owner/oracle.c src/bpf/intf.h "$dir/"
    cp "$candidate" "$dir/main.bpf.c"
    python3 -I -B replay/cw-extract.py "$dir/main.bpf.c" "$dir" > "$dir/extract.log" 2>&1
    tests=()
    if [[ "$tag" != base ]]; then
        cp native-owner/{route.c,stub.h} "$dir/"
        sed -i '/^#include "cw-logic.h"/i #include "stub.h"' "$dir/cw-check.c"
        tests+=(route)
    fi
    if [[ "$tag" == base || "$tag" == direct ]]; then
        tests+=(cw-check preferred-order four-order oracle wrong-long)
    fi
    for test in "${tests[@]}"; do
        cc -std=gnu11 -Wall -Wextra -O2 "$dir/$test.c" -o "$dir/$test" 2>> "$dir/build.log"
        code=0
        "$dir/$test" > "$dir/$test.out" 2>&1 || code=$?
        echo "$tag $test $code" | tee -a result/replay/status
        case "$tag" in
            bypass|retry) test "$code" = 52; grep -q 'check 42 failed: consumed' "$dir/$test.out" ;;
            late) test "$code" = 51; grep -q 'check 41 failed: curr' "$dir/$test.out" ;;
            *) test "$code" = 0 ;;
        esac
    done
done
for test in cw-check preferred-order four-order oracle wrong-long; do
    cmp "result/replay/base/$test.out" "result/replay/direct/$test.out"
done
test "$(wc -l <result/replay/direct/wrong-long.out)" -eq 91
