#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
case "${1:?replica}" in
    1) replica=1; period=127 ;;
    2) replica=2; period=131 ;;
    *) exit 2 ;;
esac
workload=${2:-pg}
case "$workload" in pg|hackbench) ;; *) exit 2 ;; esac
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
if test "$workload" = pg; then
    bash half8/pack.sh
else
    cp --parents -L /usr/bin/{hackbench,setpriv} rootfs/
    cp snap rootfs/bin/
    for exe in /usr/bin/{hackbench,setpriv} ./snap; do
        ldd "$exe"
    done | tee result/ldd-hackbench |
        awk '{for (i=1;i<=NF;i++) if ($i ~ /^\//) print $i}' | sort -u |
        while read -r lib; do cp --parents -L "$lib" rootfs/; done
    if grep -q 'not found' result/ldd-hackbench; then exit 2; fi
    sha256sum /usr/bin/hackbench > result/hackbench-binary
    printf '%s\n' "$workload" > rootfs/workload
fi
cp schedcost/init rootfs/init
chmod 755 rootfs/init
cp kernel-images/config rootfs/boot/config-7.0.0-schedorigin
printf '%s\n' "$replica" > rootfs/replica
printf '%s\n' "$period" > rootfs/origin-period
(cd rootfs; find . -print0 | cpio --null -o -H newc | gzip -1 > ../boot.cpio.gz)
sha256sum kernel-images/{kernel,config} boot.cpio.gz > result/kernel-image
sudo -n timeout --kill-after=10s 1000s qemu-system-x86_64 -nodefaults -no-reboot -display none \
    -serial stdio -monitor none -nic none -accel kvm -cpu host -smp 8 -m 4096 \
    -kernel kernel-images/kernel -initrd boot.cpio.gz \
    -append 'console=ttyS0,115200 quiet panic=1' 2>&1 |
    tr -d '\r' | tee result/serial.log |
    awk '/^PROFILE |^ORIGIN-PERIOD |^KERNEL |^MEASURE |^tps = |^Time: |^DONE |^COST-FINISHED|^GUEST-EXIT|error|Error|ERROR|panic|failed|denied/ {print;fflush()}'
grep -Fxq "COUNTER-BINARY $counter_digest  /bin/sched-count" result/serial.log
grep -Fxq 'KERNEL 7.0.0-schedorigin x86_64' result/serial.log
digest=$(sha256sum bin/base/scx_lertick | cut -d' ' -f1)
if test "$workload" = hackbench; then
    hb_digest=$(cut -d' ' -f1 result/hackbench-binary)
    python3 schedhb/read.py result/serial.log "$replica" "$digest" "$hb_digest" result
    exit 0
fi
python3 schedcost/read.py result/serial.log "$replica" "$digest" > result/windows.tsv
python3 schedorigin/audit.py result/serial.log "$replica" "$digest" > result/origin.tsv
python3 schedroute/read.py result/serial.log "$replica" "$digest" > result/routes.tsv
python3 schedlock/read.py result/serial.log "$replica" "$digest" > result/locks.tsv
python3 schedmiss/read.py result/serial.log "$replica" "$digest" > result/misses.tsv
wc -l result/{locks,misses}.tsv
