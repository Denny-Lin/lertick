#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
mkdir result/replay
for tag in base surplus never margin age key any prior; do
    dir=result/replay/"$tag"
    mkdir "$dir"
    trial=1
    if [[ $tag == base ]]; then
        cp src/bpf/main.bpf.c "$dir/main.bpf.c"
        trial=0
    else
        cp "result/$tag.bpf.c" "$dir/main.bpf.c"
    fi
    cp replay/{cw-check,wrong-long}.c "$dir/"
    cp replay/{preferred-order,members}.c native-fold4/four-order.c native-owner/oracle.c \
        native-pairq/{groups,crowd}.c native-surplus/margin.c src/bpf/intf.h "$dir/"
    python3 -I -B replay/cw-extract.py "$dir/main.bpf.c" "$dir" > "$dir/extract.log" 2>&1
    tests=(margin)
    expect=0
    case "$tag" in
        base) tests+=(groups crowd cw-check members wrong-long preferred-order four-order oracle) ;;
        surplus) tests+=(groups crowd cw-check members wrong-long) ;;
        never) expect=80 ;;
        margin) expect=81 ;;
        age) expect=82 ;;
        key) expect=83 ;;
        any) expect=84 ;;
        prior) expect=85 ;;
        *) exit 1 ;;
    esac
    for test in "${tests[@]}"; do
        cc -std=gnu11 -Wall -Wextra -O2 -DSTEP=1 -DTRIAL="$trial" "$dir/$test.c" -o "$dir/$test" 2>> "$dir/build.log"
        rc=0
        "$dir/$test" > "$dir/$test.out" 2>&1 || rc=$?
        echo "$tag $test $rc" | tee -a result/replay/status
        if ((expect)); then
            test "$rc" = "$((10 + expect))"
            grep -q "check $expect failed:" "$dir/$test.out"
        else
            test "$rc" = 0
        fi
    done
done
for test in cw-check members wrong-long; do
    cmp "result/replay/base/$test.out" "result/replay/surplus/$test.out"
done
test "$(wc -l <result/replay/surplus/wrong-long.out)" -eq 91
paste result/replay/{base,surplus}/crowd.out | awk '
    NF != 20 || $2 != $12 || $4 != $14 || $16 / $18 < $6 / $8 - 0.03 || $20 > $10 + 4 {exit 1}
    END {if (NR != 4) exit 1}
'
