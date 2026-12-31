#!/bin/bash
set -euo pipefail
case "${1:?replica}" in
    1) order=(4 8) ;;
    2) order=(8 4) ;;
    *) exit 2 ;;
esac
printf '%s\n' "${order[@]}" | tee result/width-order
for width in "${order[@]}"; do
    dir="width-$width"
    mkdir -p "$dir/result"
    paths=(bin half8 schedcost schedorigin schedroute snap kernel-images)
    if [ "${ROUTE_WITH_LOCKS:-0}" = 1 ]; then
        paths+=(schedlock)
    fi
    for path in "${paths[@]}"; do
        ln -s "../$path" "$dir/$path"
    done
    (
        cd "$dir"
        bash schedorigin/kvm.sh "$1" "$width"
    )
done
