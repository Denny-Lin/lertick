#!/bin/bash
# Always run with an unused result directory name in fc-validation.
set -euo pipefail
export LC_ALL=C
out=long-${1:?}
[[ $out =~ ^long-[a-z0-9]+$ ]] || exit 2
mkdir "$out"
cp replay/wrong-long.c "$out"/
for v in clean x-shift-first x-skip-remote-pref; do
    src=replay-$1/$v
    (cd "$src" && shasum --quiet -a 256 --check SHA256SUMS)
    cmp "$src/cw-check.c" replay/cw-check.c
    cc -std=gnu11 -O2 -Wall -Wextra -I"$src" "$out/wrong-long.c" -o "$out/$v" > "$out/$v.build" 2>&1
    rc=0
    "$out/$v" > "$out/$v.out" 2>"$out/$v.err" || rc=$?
    echo "$rc" > "$out/$v.rc"
    echo "$v $rc"
    case "$v" in
        clean) test "$rc" = 0; test "$(wc -l < "$out/$v.out")" -eq 91;;
        x-shift-first) test "$rc" = 31; grep 'check 21 failed: sl->votes' "$out/$v.err";;
        x-skip-remote-pref) test "$rc" = 27; grep 'check 17 failed: t->on >= 0' "$out/$v.err";;
    esac
done
# Repeat the valid case with UB and memory instrumentation.
cc -std=gnu11 -O1 -g -fno-omit-frame-pointer -fsanitize=address,undefined -fno-sanitize-recover=all -Ireplay-$1/clean "$out/wrong-long.c" -o "$out/san" > "$out/san.build" 2>&1
"$out/san" > "$out/san.out" 2>"$out/san.err"
cmp "$out/san.out" "$out/clean.out"
(cd "$out" && shasum -a 256 *.rc *.err *.out wrong-long.c > SHA256SUMS)
echo 'long replay checked'
