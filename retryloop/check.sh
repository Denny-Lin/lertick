#!/bin/bash
set -euo pipefail
for tag in base retryloop; do
    grep -Fq ' <lertick_dispatch>:' "result/$tag.dispatch"
done
for operation in new next destroy; do
    pattern="[[:space:]]R_BPF_64_32[[:space:]]+bpf_iter_num_${operation}$"
    grep -Eq "$pattern" result/base.dispatch
    if grep -Eq "$pattern" result/retryloop.dispatch; then
        echo "numeric iterator ${operation} still in the trial dispatch program" >&2
        exit 1
    fi
done

mkdir retry-short
cp replay-retryloop/clean/{intf.h,cw-loop-host.h} retry-short/
python3 - <<'PY'
from pathlib import Path

source = Path("replay-retryloop/clean/main.bpf.c").read_text()
old = "for (i = 0; i < DISPATCH_TRIES; i++)"
assert source.count(old) == 1
Path("retry-short/main.bpf.c").write_text(source.replace(
    old, "for (i = 0; i < DISPATCH_TRIES - 1; i++)"
))
PY
python3 replay/cw-extract.py retry-short/main.bpf.c retry-short

for tag in clean short; do
    case "$tag" in
        clean) headers=replay-retryloop/clean; expect=0 ;;
        short) headers=retry-short; expect=32 ;;
    esac
    cc -std=gnu11 -O2 -Wall -Wextra -I"$headers" -Ireplay retryloop/fail.c -o retry-case
    rc=0
    ./retry-case > "result/retry-$tag.log" 2>&1 || rc=$?
    printf '%s\n' "$rc" > "result/retry-$tag.rc"
    cat "result/retry-$tag.log"
    test "$rc" = "$expect"
done
grep -Fx 'done case_remote_fail' result/retry-clean.log
grep -Ex 'line [0-9]+ check 22 failed: refused == 1 && tries_1112\(\)' result/retry-short.log
