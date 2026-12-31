#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
set -euo pipefail
case "${1:?replica}" in 1|2) replica=$1 ;; *) exit 2 ;; esac
test -c /dev/kvm
test ! -e rootfs
mkdir -p rootfs/{etc,usr,bin,sys,dev,proc,root,tmp,var,run,arms/base}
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
printf '%s\n' "$replica" > rootfs/replica
pkg=$(apt-cache depends linux-image-generic | awk '/Depends: linux-image-7.*-generic$/ && !v++ {print $2}')
[[ "$pkg" == linux-image-7.*-generic ]]
release=${pkg#linux-image-}
apt-get download "$pkg"
dpkg-deb -x "$pkg"_*.deb linux
config="linux/boot/config-$release"
kernel="linux/boot/vmlinuz-$release"
if ! test -r "$config"; then
    modules="linux-modules-$release"
    apt-get download "$modules"
    dpkg-deb -x "$modules"_*.deb linux
fi
test -s "$kernel"
test -s "$config"
mkdir -p rootfs/boot
cp "$config" rootfs/boot/
cmp "$config" "rootfs/boot/config-$release"
( cd rootfs; find . -print0 | cpio --null -o -H newc | gzip -1 > ../boot.cpio.gz )
sha256sum "$kernel" "$config" boot.cpio.gz > result/kernel-image
sudo -n timeout --kill-after=10s 1000s qemu-system-x86_64 -nodefaults -no-reboot -display none \
    -serial stdio -monitor none -nic none -accel kvm -cpu host -smp 8 -m 4096 \
    -kernel "$kernel" -initrd boot.cpio.gz \
    -append 'console=ttyS0,115200 quiet panic=1' 2>&1 |
    tr -d '\r' | tee result/serial.log |
    awk '/^PROFILE |^KERNEL |^MEASURE |^tps = |^DONE |^COST-FINISHED|^GUEST-EXIT|error|Error|ERROR|panic|failed|denied/ {print;fflush()}'
grep -Fxq "COUNTER-BINARY $counter_digest  /bin/sched-count" result/serial.log
python3 schedcost/read.py result/serial.log "$replica" "$(sha256sum bin/base/scx_lertick | cut -d' ' -f1)" \
    > result/windows.tsv
cat result/windows.tsv
