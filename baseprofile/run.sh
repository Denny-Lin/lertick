#!/bin/bash
set -euo pipefail
replica=${1:?runner replica}
perf=$(find -L /usr/lib/linux-tools -mindepth 2 -maxdepth 2 -type f -name perf | sort -V | tail -1)
test -x "$perf"
"$perf" version | tee result/host-perf-version
sha256sum "$perf" > result/perf-sha256
stage=$PWD/profile-run
python3 baseprofile/prepare.py "$stage" "$replica"
for path in guest half8 bin snap; do
    ln -s "$PWD/$path" "$stage/$path"
done
mkdir -p "$stage/rootfs/bin"
cp -L "$perf" "$stage/rootfs/bin/guest-perf"
cc -static -Wall -Wextra -Werror -O2 baseprofile/clock.c -o "$stage/rootfs/bin/profile-clock"
ldd "$perf" | tee result/perf-ldd
! grep -q 'not found' result/perf-ldd
awk '{for (i=1;i<=NF;i++) if ($i ~ /^\//) print $i}' result/perf-ldd |
    sort -u | while read -r lib; do
        cp -L --parents "$lib" "$stage/rootfs/"
    done
(
    cd "$stage"
    PIN8_SECONDS=30 bash pin8/kvm.sh base E
)
