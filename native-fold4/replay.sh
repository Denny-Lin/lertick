#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
mkdir -p result/replay
python3 -B - <<'PY'
from pathlib import Path

src = Path("result/fold4.bpf.c").read_text()
old = "PREFERRED_DSQ(2 + (2 >= cpu))"
if src.count(old) != 1:
    raise SystemExit("wrong mutation target")
Path("result/replay/skip-third.bpf.c").write_text(src.replace(old, "PREFERRED_DSQ(1 + (1 >= cpu))"))
PY
for tag in base fold4 skip-third; do
    dir=result/replay/"$tag"
    mkdir "$dir"
    case "$tag" in
        base) candidate=src/bpf/main.bpf.c ;;
        fold4) candidate=result/fold4.bpf.c ;;
        skip-third) candidate=result/replay/skip-third.bpf.c ;;
    esac
    cp replay/{cw-check,preferred-order}.c native-fold4/four-order.c src/bpf/intf.h "$dir/"
    cp "$candidate" "$dir/main.bpf.c"
    python3 -I -B replay/cw-extract.py "$dir/main.bpf.c" "$dir" > "$dir/extract.log" 2>&1
    for test in cw-check preferred-order four-order; do
        cc -std=gnu11 -Wall -Wextra -O2 "$dir/$test.c" -o "$dir/$test" 2>> "$dir/build.log"
        if [[ "$tag" != skip-third ]]; then
            "$dir/$test" | tee "$dir/$test.out"
        elif [[ "$test" == four-order ]]; then
            code=0
            "$dir/$test" > "$dir/$test.out" 2>&1 || code=$?
            test "$code" -eq 48
            grep -q '^read order: width=4 ' "$dir/$test.out"
        fi
    done
done
for test in cw-check preferred-order four-order; do
    cmp "result/replay/base/$test.out" "result/replay/fold4/$test.out"
done
