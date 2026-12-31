#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
replica=${1:?replica}
case "$replica" in
    1) order=(on off off on) ;;
    2) order=(off on on off) ;;
    *) exit 2 ;;
esac
test -c /dev/kvm
test ! -e rootfs
mkdir -p rootfs/{etc,usr,bin,sys,dev,proc,root,tmp,var,run}
cp /usr/bin/busybox rootfs/bin/
HALF8_SNAP=0 bash half8/pack.sh
install -m755 delaypg/init rootfs/init
cc -DDELAY_LAB -static -O2 -Wall -Wextra -Werror schedcost/count.c -o rootfs/bin/sched-count
sha256sum rootfs/bin/sched-count > result/count-sha256
(cd rootfs && find . -print0 | cpio --null -o -H newc | gzip -1) > boot.cpio.gz
sha256sum boot.cpio.gz > result/initramfs-sha256
for index in "${!order[@]}"; do
    mode=${order[$index]}
    row=$((index + 1))
    sudo -n timeout --kill-after=5s 190s qemu-system-x86_64 \
      -nodefaults -no-reboot -display none -serial stdio -monitor none -nic none \
      -accel kvm -cpu host -smp 8 -m 4096 -kernel kernel-images/kernel -initrd boot.cpio.gz \
      -append "console=ttyS0,115200 quiet panic=1 delay_lab=$mode" 2>&1 |
      tr -d '\r' | tee "result/boot-$row.log" |
      awk '/^KERNEL |^DELAY-|^MEASURE |^tps = |^LATENCY |^DONE |^GUEST-EXIT|[Ee]rror|failed|panic/ {print;fflush()}'
    grep -Fxq 'GUEST-EXIT 0' "result/boot-$row.log"
done
python3 -B delaypg/read.py "$replica" result | tee result/pairs.tsv
