#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
case "${1:?replica}" in
    1) replica=1; period=127 ;;
    2) replica=2; period=131 ;;
    *) exit 2 ;;
esac
test -c /dev/kvm
test ! -e rootfs
(cd kernel-images && sha256sum -c SHA256SUMS)
grep -Fxq 7.0.0-schedorigin kernel-images/release
mkdir -p rootfs/{etc,usr,bin,sys,dev,proc,root,tmp,var,run,arms/base,boot}
cp /usr/bin/busybox rootfs/bin/
cp bin/base/scx_lertick rootfs/arms/base/
pmu_flags=()
if test "${PMU_LAB:-}" = 1; then
    pmu_flags=(-DPMU_LAB)
    touch rootfs/pmu-lab
else
    printf '%s\n' "$period" > rootfs/origin-period
fi
cc -static -O2 -Wall -Wextra -Werror "${pmu_flags[@]}" schedcost/count.c -o rootfs/bin/sched-count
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
(cd rootfs; find . -print0 | cpio --null -o -H newc | gzip -1 > ../boot.cpio.gz)
sha256sum kernel-images/{kernel,config} boot.cpio.gz > result/kernel-image
sudo -n timeout --kill-after=10s 1000s qemu-system-x86_64 -nodefaults -no-reboot -display none \
    -serial stdio -monitor none -nic none -accel kvm -cpu host -smp 8 -m 4096 \
    -kernel kernel-images/kernel -initrd boot.cpio.gz \
    -append 'console=ttyS0,115200 quiet panic=1' 2>&1 |
    tr -d '\r' | tee result/serial.log |
    awk '/^PROFILE |^ORIGIN-PERIOD |^KERNEL |^MEASURE |^tps = |^DONE |^PMU-READY|^COST-FINISHED|^GUEST-EXIT|error|Error|ERROR|panic|failed|denied/ {print;fflush()}'
grep -Fxq "COUNTER-BINARY $counter_digest  /bin/sched-count" result/serial.log
grep -Fxq 'KERNEL 7.0.0-schedorigin x86_64' result/serial.log
digest=$(sha256sum bin/base/scx_lertick | cut -d' ' -f1)
if test "${PMU_LAB:-}" = 1; then
    python3 -B pmupg/read.py result/serial.log "$replica" "$digest" result
    exit 0
fi
python3 schedcost/read.py result/serial.log "$replica" "$digest" > result/windows.tsv
python3 schedorigin/audit.py result/serial.log "$replica" "$digest" > result/origin.tsv
python3 schedstage/read.py result/serial.log "$replica" "$digest" > result/callbacks.tsv
if test "${ORIGIN_EXTENSION:-stage}" = irqenvelope; then
    python3 irqenvelope/read.py result/serial.log "$replica" "$digest" > result/core.tsv
fi
cat result/callbacks.tsv
