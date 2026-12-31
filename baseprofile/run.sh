#!/bin/bash
set -euo pipefail
replica=${1:?runner replica}
dpkg-query -L linux-perf > result/perf-package-files
perf=
while IFS= read -r path; do
    if [[ "$path" == */perf && -x "$path" ]] && readelf -h "$path" >/dev/null 2>&1; then
        perf=$path
        break
    fi
done < result/perf-package-files
if [[ -z "$perf" ]]; then
    echo 'No executable perf ELF in the linux-perf package' >&2
    exit 1
fi
printf '%s\n' "$perf" > result/perf-package-executable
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
if grep -q 'not found' result/perf-ldd; then
    echo 'Missing perf shared library' >&2
    exit 1
fi
awk '{for (i=1;i<=NF;i++) if ($i ~ /^\//) print $i}' result/perf-ldd |
    sort -u | while read -r lib; do
        cp -L --parents "$lib" "$stage/rootfs/"
    done
(
    cd "$stage"
    PIN8_SECONDS=30 bash pin8/kvm.sh base E
)
