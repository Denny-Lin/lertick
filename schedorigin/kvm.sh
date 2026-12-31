#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
case "${1:?replica}" in
    1) replica=1; period=127; modes=(free pinned) ;;
    2) replica=2; period=131; modes=(pinned free) ;;
    *) exit 2 ;;
esac
test -c /dev/kvm
test ! -e rootfs
(cd kernel-images && sha256sum -c SHA256SUMS)
grep -Fxq 7.0.0-schedorigin kernel-images/release
mkdir -p rootfs/{etc,usr,bin,sys,dev,proc,root,tmp,var,run,arms/base,boot}
cp /usr/bin/busybox rootfs/bin/
cp bin/base/scx_lertick rootfs/arms/base/
cc -static -O2 -Wall -Wextra -Werror schedcost/count.c -o rootfs/bin/sched-count
sha256sum rootfs/bin/sched-count > result/counter-binary
counter_digest=$(cut -d' ' -f1 result/counter-binary)
ldd bin/base/scx_lertick > result/ldd-F
if grep -q 'not found' result/ldd-F; then
    cat result/ldd-F
    exit 2
fi
awk '{for (i=1;i<=NF;i++) if ($i ~ /^\//) print $i}' result/ldd-F |
    sort -u | while read -r lib; do cp -L --parents "$lib" rootfs/; done
bash half8/pack.sh
cp schedcost/init rootfs/init
chmod 755 rootfs/init
cp kernel-images/config rootfs/boot/config-7.0.0-schedorigin
printf '%s\n' "$replica" > rootfs/replica
printf '%s\n' "$period" > rootfs/origin-period
(cd rootfs; find . -print0 | cpio --null -o -H newc | gzip -1 > ../boot.cpio.gz)
sha256sum kernel-images/{kernel,config} boot.cpio.gz > result/kernel-image
digest=$(sha256sum bin/base/scx_lertick | cut -d' ' -f1)
printf '%s\n' "${modes[@]}" > result/boot-order
for mode in "${modes[@]}"; do
    dir="result/$mode"
    mkdir "$dir"
    echo "HOST-AFFINITY $mode"
    sha256sum -c result/kernel-image
    sudo -n timeout --kill-after=10s 1000s python3 schedlock/boot.py "$mode" "$dir/host-affinity.json" \
        qemu-system-x86_64 -nodefaults -no-reboot -display none \
        -serial stdio -monitor none -nic none -accel kvm -cpu host -smp 8 -m 4096 \
        -kernel kernel-images/kernel -initrd boot.cpio.gz \
        -append 'console=ttyS0,115200 quiet panic=1' 2>&1 |
        tr -d '\r' | tee "$dir/serial.log" |
        awk '/^PROFILE |^ORIGIN-PERIOD |^KERNEL |^MEASURE |^tps = |^DONE |^COST-FINISHED|^GUEST-EXIT|error|Error|ERROR|panic|failed|denied/ {print;fflush()}'
    grep -Fxq "COUNTER-BINARY $counter_digest  /bin/sched-count" "$dir/serial.log"
    grep -Fxq 'KERNEL 7.0.0-schedorigin x86_64' "$dir/serial.log"
    test -s "$dir/host-affinity.json"
    if ! grep -Fxq 'GUEST-EXIT 0' "$dir/serial.log"; then
        echo "Guest did not complete mode=$mode" >&2
        grep -E '^(GUEST-EXIT |LOADER-)' "$dir/serial.log" >&2 || true
        exit 3
    fi
    python3 schedcost/read.py "$dir/serial.log" "$replica" "$digest" > "$dir/windows.tsv"
    python3 schedorigin/audit.py "$dir/serial.log" "$replica" "$digest" > "$dir/origin.tsv"
    python3 schedroute/read.py "$dir/serial.log" "$replica" "$digest" > "$dir/routes.tsv"
    python3 schedlock/read.py "$dir/serial.log" "$replica" "$digest" > "$dir/locks.tsv"
done
python3 schedlock/boot.py --check-pair result/{free,pinned}/host-affinity.json
