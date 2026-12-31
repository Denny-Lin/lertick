#!/bin/bash
set -euo pipefail
case "${1:?replica}" in
    1) widths=(4 8) ;;
    2) widths=(8 4) ;;
    *) exit 2 ;;
esac
digest=$(sha256sum bin/base/scx_lertick | cut -d' ' -f1)
printf '%s\n' "${widths[@]}" > result/width-order
for cpus in "${widths[@]}"; do
    dir="cpus-$cpus"
    mkdir "$dir"
    for path in bin pin8 guest half8 schedcost schedselect snap kernel-images; do
        ln -s "../$path" "$dir/$path"
    done
    (
        cd "$dir"
        PIN8_GUEST_CPUS="$cpus" bash pin8/kvm.sh base current E
        python3 schedselect/read.py result/serial.log "$digest" 30 --offered --cpus "$cpus" \
            > result/windows.tsv
        test "$(wc -l < result/windows.tsv)" -eq 33
    )
done
