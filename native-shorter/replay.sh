#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
mkdir result/replay
for tag in base shorter ignore equal badcount off; do
    dir=result/replay/"$tag"
    mkdir "$dir"
    if [[ $tag == base ]]; then
        cp src/bpf/main.bpf.c "$dir/main.bpf.c"
    else
        cp "result/$tag.bpf.c" "$dir/main.bpf.c"
    fi
    python3 -I native-shorter/fixture.py "$dir"
    cp replay/{preferred-order,wrong-long}.c native-fold4/four-order.c native-owner/oracle.c \
        native-shorter/hints.c src/bpf/intf.h "$dir/"
    python3 -I -B replay/cw-extract.py "$dir/main.bpf.c" "$dir" > "$dir/extract.log" 2>&1
    tests=(cw-check preferred-order four-order oracle wrong-long miss0 miss1)
    expect=0
    case "$tag" in
        base) ;;
        shorter) tests+=(hints) ;;
        ignore) tests=(hints); expect=70 ;;
        equal) tests=(hints); expect=71 ;;
        badcount) tests=(hints); expect=72 ;;
        off) tests=(hints); expect=73 ;;
        *) exit 1 ;;
    esac
    for test in "${tests[@]}"; do
        cc -std=gnu11 -Wall -Wextra -O2 "$dir/$test.c" -o "$dir/$test" 2>> "$dir/build.log"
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
for test in cw-check preferred-order four-order oracle wrong-long miss0; do
    cmp "result/replay/base/$test.out" "result/replay/shorter/$test.out"
done
for tag in base shorter; do
    for test in wrong-long miss0 miss1; do
        p=result/replay/$tag/$test.out
        test "$(wc -l <"$p")" -eq 91
    done
    # Column ten is the selected versus actual CPU mismatch count.
    p=result/replay/$tag/miss1.out
    cut -d' ' -f1-9,11- "$p" > "$p.service"
done
cmp result/replay/{base,shorter}/miss1.out.service
if cmp -s result/replay/{base,shorter}/miss1.out; then exit 1; fi
