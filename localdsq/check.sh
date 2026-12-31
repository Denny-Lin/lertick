#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
tag=${1:?arm}
base="replay-$tag/clean"
variant=0
if test "$tag" = localdsq; then variant=1; fi
cc -std=gnu11 -O2 -DLOCALDSQ="$variant" -I"$base" localdsq/check.c -o local-dsq-check
./local-dsq-check | tee "result/$tag-dsq-check.txt"
if test "$variant" -eq 0; then exit; fi
mkdir local-dsq-faults
for faulty in true false; do
    out="local-dsq-faults/$faulty"
    mkdir "$out"
    cp "$base"/{cw-check.c,cw-logic.h,cw-types.h,intf.h} "$out/"
    python3 - "$out/cw-logic.h" "$faulty" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
src = path.read_text()
old = "(u32)cpu == bpf_get_smp_processor_id() ?"
if src.count(old) != 1:
    raise ValueError("destination test")
path.write_text(src.replace(old, sys.argv[2] + " ?"))
PY
    cc -std=gnu11 -O2 -DLOCALDSQ=1 -I"$out" localdsq/check.c -o "$out/check"
    code=0
    "$out/check" > "$out/stdout" 2> "result/force-local-$faulty.err" || code=$?
    wanted=74
    if test "$faulty" = true; then wanted=75; fi
    test "$code" -eq "$wanted"
    grep -Fx "local DSQ check $wanted failed" "result/force-local-$faulty.err"
done
