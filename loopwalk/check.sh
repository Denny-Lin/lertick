#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
mkdir result
cp src/bpf/main.bpf.c base.c
python3 bench/candidate.py loopwalk
original='(s32)bpf_loop(cpus, preferred_loop_step, &walk, 0) < 0'
test "$(grep -Fc "$original" loopwalk.c)" -eq 1
sed 's/bpf_loop(cpus, preferred_loop_step/bpf_loop(cpus - 1, preferred_loop_step/' loopwalk.c > short.c
sed 's/, \&walk, 0) < 0)/, \&walk, 0) < 0 \&\& false)/' loopwalk.c > fallback-off.c
test "$(grep -Fc 'bpf_loop(cpus - 1, preferred_loop_step, &walk, 0)' short.c)" -eq 1
test "$(grep -Fc "$original && false" fallback-off.c)" -eq 1
sha256sum base.c loopwalk.c short.c fallback-off.c > result/sources
check() {
    local tag=$1 file=$2 refuse=$3 wanted=$4 rc=0
    python3 repeat/check-preferred.py "$file" > preferred.h
    cc -std=gnu11 -O2 -Wall -Wextra -Werror -DLOOP_REFUSE="$refuse" -I. repeat/preferred.c -o preferred
    ./preferred > "result/$tag.out" 2> "result/$tag.err" || rc=$?
    printf '%s\n' "$rc" > "result/$tag.rc"
    test "$rc" -eq "$wanted"
    if test "$rc" -eq 0; then
        grep -Fx '49536 preferred scan cases' "result/$tag.out"
    else
        grep -Fx 'preferred read count' "result/$tag.err"
    fi
}
check base base.c 0 0
check callback loopwalk.c 0 0
check fallback loopwalk.c 1 0
check signed-fallback loopwalk.c 2 0
check short short.c 0 44
check fallback-off fallback-off.c 1 44
cmp result/base.out result/callback.out
cmp result/base.out result/fallback.out
cmp result/base.out result/signed-fallback.out
