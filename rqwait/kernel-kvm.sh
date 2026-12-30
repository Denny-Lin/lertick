#!/bin/bash
set -euo pipefail
test -c /dev/kvm
workload=${2:-pg}
profile=${3:-regular}
case "$workload:$profile" in
    pg:regular|hackbench:regular|pg:tail) ;;
    *) exit 2 ;;
esac
case "${1:?replica}" in
    1) order=(base base unlink unlink base unlink unlink base) ;;
    2) order=(unlink unlink base base unlink base base unlink) ;;
    *) exit 2 ;;
esac
(cd kernel-images && sha256sum -c SHA256SUMS)
test "$(cat kernel-images/release)" = 7.0.0-rqwait
mkdir -p rootfs/{etc,usr,bin,sys,dev,proc,root,tmp,var,run,arms,boot} result
cp /usr/bin/busybox rootfs/bin/
cp -r bin/base rootfs/arms/
cp --parents -L /usr/bin/bpftrace rootfs/
ldd bin/base/scx_lertick > result/ldd
ldd /usr/bin/bpftrace >> result/ldd
if test "$workload" = hackbench; then
    tool=$(command -v hackbench)
    cp -L "$tool" rootfs/bin/hackbench
    cmp "$tool" rootfs/bin/hackbench
    sha256sum "$tool" rootfs/bin/hackbench > result/hackbench-sha256
    ldd "$tool" >> result/ldd
fi
awk '{for (i=1;i<=NF;i++) if ($i ~ /^\//) print $i}' result/ldd | sort -u \
    | while read -r lib; do cp -L --parents "$lib" rootfs/; done
bash half8/pack.sh
cp rqwait/kernel-init rootfs/init
if test "$profile" = tail; then
    python3 rqwait/source-tail.py result/tail-move.bt
    cp result/tail-move.bt rootfs/remote-move.bt
else
    cp remote/move.bt rootfs/remote-move.bt
fi
cp kernel-images/config rootfs/boot/config-7.0.0-rqwait
cc -static -O2 -Wall -Wextra -pthread guest/share.c -o rootfs/bin/share
echo "base E" > rootfs/cases
chmod 755 rootfs/init
pack() {
    (cd rootfs && find . -print0 | cpio --null -o -H newc | gzip -1 > "../$1")
}
pack "$workload.cpio.gz"
cp guest/init rootfs/init
chmod 755 rootfs/init
pack service.cpio.gz
sha256sum "$workload.cpio.gz" service.cpio.gz > result/initrd
cp kernel-images/SHA256SUMS result/kernels
boot() {
    local phase=$1 number=$2 kernel=$3 image=$4 log="result/$1-$2-$3.log"
    sudo -n timeout 400 qemu-system-x86_64 -nodefaults -no-reboot -display none \
        -serial stdio -monitor none -nic none -accel kvm -cpu host -smp 8 -m 4096 \
        -kernel "kernel-images/$kernel" -initrd "$image" \
        -append "console=ttyS0,115200 quiet panic=1 nopvspin rqwait.kernel=$kernel rqwait.workload=$workload rqwait.profile=$profile" \
        | tr -d '\r' | tee "$log" | awk '/^RQWAIT-|^MOVE-|^tps = |^Time: |^WINDOW |^DONE |^SHARE-|^GUEST-|[Ii]nvalid|too large|error|Error|ERROR|WARNING|failed|panic|not found|denied/ {print; fflush()}'
    grep -qx SHARE-FINISHED "$log"
    grep -qx 'GUEST-EXIT 0' "$log"
    if test "$phase" = "$workload"; then
        grep -qx "RQWAIT-KERNEL $kernel" "$log"
        grep -qx "RQWAIT-WORKLOAD $workload" "$log"
        grep -qx "RQWAIT-PROFILE $profile" "$log"
        test "$(grep -c '^MOVE-DONE ' "$log")" -eq 4
    else
        test "$(grep -c '^WINDOW ' "$log")" -eq 32
        grep -qx 'DONE base' "$log"
        grep -qx 'DONE E' "$log"
        python3 guest/report.py "$log" --base-only > "result/service-$kernel.tsv"
        test "$(wc -l < "result/service-$kernel.tsv")" -eq 33
    fi
}
i=0
for tag in "${order[@]}"; do
    i=$((i+1))
    boot "$workload" "$i" "$tag" "$workload.cpio.gz"
done
for tag in "${order[0]}" "${order[2]}"; do
    boot service 0 "$tag" service.cpio.gz
done
