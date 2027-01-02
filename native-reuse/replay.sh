#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
mkdir result/replay
for tag in base reuse never hint offline; do
    dir=result/replay/"$tag"
    mkdir "$dir"
    if [[ $tag == base ]]; then
        cp src/bpf/main.bpf.c "$dir/main.bpf.c"
        cp replay/cw-check.c "$dir/"
    else
        cp "result/$tag.bpf.c" "$dir/main.bpf.c"
    fi
    python3 -I native-reuse/fixture.py "$dir"
    cp replay/{preferred-order,wrong-long}.c native-fold4/four-order.c native-owner/oracle.c \
        native-reuse/miss.c src/bpf/intf.h "$dir/"
    python3 -I -B replay/cw-extract.py "$dir/main.bpf.c" "$dir" > "$dir/extract.log" 2>&1
    tests=(cw-check preferred-order four-order oracle wrong-long miss-long)
    case "$tag" in
        base) ;;
        reuse) tests+=(miss) ;;
        *) tests=(miss) ;;
    esac
    for test in "${tests[@]}"; do
        cc -std=gnu11 -Wall -Wextra -O2 "$dir/$test.c" -o "$dir/$test" 2>> "$dir/build.log"
        rc=0
        "$dir/$test" > "$dir/$test.out" 2>&1 || rc=$?
        echo "$tag $test $rc" | tee -a result/replay/status
        case "$tag" in
            never) test "$rc" = 60; grep -q 'check 50 failed:' "$dir/$test.out" ;;
            hint) test "$rc" = 61; grep -q 'check 51 failed:' "$dir/$test.out" ;;
            offline) test "$rc" = 62; grep -q 'check 52 failed:' "$dir/$test.out" ;;
            *) test "$rc" = 0 ;;
        esac
    done
done
for test in cw-check preferred-order four-order oracle wrong-long; do
    cmp "result/replay/base/$test.out" "result/replay/reuse/$test.out"
done
test "$(wc -l <result/replay/reuse/wrong-long.out)" -eq 91
diff -u result/replay/{base,reuse}/cw-check.c > result/fixture.diff || test $? = 1
# 'other' (field 10) compares the chosen with the actual CPU. Only the
# chosen CPU is supposed to change in this prescribed dispatch order.
for tag in base reuse; do
    p=result/replay/$tag/miss-long.out
    test "$(wc -l <"$p")" -eq 91
    cut -d' ' -f1-9,11- "$p" > "$p.service"
done
cmp result/replay/{base,reuse}/miss-long.out.service
