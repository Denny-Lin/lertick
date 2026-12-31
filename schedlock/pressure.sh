#!/bin/bash
set -euo pipefail
case "${1:?replica}" in
    1) modes=(idle busy) ;;
    2) modes=(busy idle) ;;
    *) exit 2 ;;
esac
printf '%s\n' "${modes[@]}" > result/background-order
digest=$(sha256sum bin/base/scx_lertick | cut -d' ' -f1)
for mode in "${modes[@]}"; do
    mkdir "$mode" "$mode/result"
    for path in bin half8 schedcost schedorigin schedroute schedlock snap kernel-images; do
        ln -s "../$path" "$mode/$path"
    done
    (
        cd "$mode"
        SCX_BENCH_BACKGROUND="$mode" ROUTE_WITH_LOCKS=1 bash schedorigin/kvm.sh "$1" 4
        python3 schedlock/pressure.py result/serial.log "$1" "$digest" "$mode" result
        test "$(wc -l < result/burners.tsv)" -eq 17
        test "$(wc -l < result/locks-by-emitter.tsv)" -eq 577
        test -s result/locks.tsv
    )
done
