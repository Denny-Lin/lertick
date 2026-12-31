#!/bin/bash
set -euo pipefail
test -c /dev/kvm
seconds=${PIN8_SECONDS:-6}
cpus=${PIN8_CPUS:-4}
case "$cpus:$*" in
    4:*|'8:base dsqempty E') ;;
    *) exit 2 ;;
esac
case "$seconds" in
    6) timeout_seconds=750 ;;
    30) timeout_seconds=1450 ;;
    *) exit 2 ;;
esac
# Use a packaged guest kernel without installing or replacing the host kernel.
mkdir -p rootfs/{etc,usr,bin,sys,dev,proc,root,tmp,var,run,arms} result
cp /usr/bin/busybox rootfs/bin/
cp guest/init rootfs/init
chmod 755 rootfs/init
cc -static -O2 -Wall -Wextra -pthread guest/share.c -o rootfs/bin/share
echo "$*" > rootfs/cases
printf '%s\n' "$seconds" > rootfs/pg-seconds
for tag in "$@"; do
    [[ $tag != E ]] || continue
    exe=bin/$tag/scx_lertick
    cp -r "bin/$tag" rootfs/arms/
    ldd "$exe" | tee "result/ldd-$tag"
    while read -r lib; do
        cp -L --parents "$lib" rootfs/
    done < <(awk '{for (i=1;i<=NF;i++) if ($i ~ /^\//) print $i}' "result/ldd-$tag")
done

bash half8/pack.sh
cp pin8/init rootfs/init
chmod 755 rootfs/init
mkdir -p rootfs/boot
if test "$*" = 'base dsqempty E'; then
    printf '%s\n' "$cpus" > rootfs/pg-cpus
    kernel=kernel-images/kernel
    cp dsqempty/kfunc.sh rootfs/bin/verify-group
    (cd kernel-images && sha256sum -c SHA256SUMS)
    grep -Fxq 7.0.0-dsqempty kernel-images/release
    cp kernel-images/config rootfs/boot/config-7.0.0-dsqempty
elif test "$*" = 'base peekcount E'; then
    kernel=kernel-images/kernel
    cp peekcount/kfunc.sh rootfs/bin/verify-peekcount
    (cd kernel-images && sha256sum -c SHA256SUMS)
    grep -Fxq 7.0.0-peekcount kernel-images/release
    cp kernel-images/config rootfs/boot/config-7.0.0-peekcount
else
    if test "$*" = 'base codegen E'; then printf '%s\n' "$cpus" > rootfs/pg-cpus; fi
    pkg=$(apt-cache depends linux-image-generic | awk '/Depends: linux-image-7.*-generic$/ && !v++ {print $2}')
    [[ "$pkg" == linux-image-7.*-generic ]]
    apt-get download "$pkg"
    dpkg-deb -x "$pkg"_*.deb linux
    if ! test -e linux/boot/config-"${pkg#linux-image-}"; then
        mods=linux-modules-${pkg#linux-image-}
        apt-get download "$mods"
        dpkg-deb -x "$mods"_*.deb linux
    fi
    images=(linux/boot/vmlinuz*)
    test "${#images[@]}" -eq 1
    kernel=${images[0]}
    cp linux/boot/config-* rootfs/boot/
fi
( cd rootfs; find . -print0 | cpio --null -o -H newc | gzip -1 > ../boot.cpio.gz )
sha256sum "$kernel" boot.cpio.gz | tee result/kernel
# Use only the guest's initramfs. No disks, network or host directories.
sudo -n timeout "$timeout_seconds" qemu-system-x86_64 -nodefaults -no-reboot -display none \
    -serial stdio -monitor none -nic none -accel kvm -cpu host -smp 8 -m 4096 \
    -kernel "$kernel" -initrd boot.cpio.gz \
    -append 'console=ttyS0,115200 quiet panic=1' \
    | tr -d '\r' | tee result/serial.log | awk '/^MEASURE |^LATENCY |^tps = |^DONE |^SHARE-|^GUEST-|[Ii]nvalid|too large|error|Error|failed|panic|not found|denied/ {print;fflush()}'
awk -v seconds="$seconds" '
    /^PG-SECONDS / {
        profiles++
        if ($0 != "PG-SECONDS " seconds) bad = 1
    }
    /^MEASURE / {
        if (rows && durations != 1) bad = 1
        rows++
        durations = 0
    }
    /^duration: / {
        if (rows) {
            durations++
            if ($0 != "duration: " seconds " s") bad = 1
        } else if ($0 != "duration: 4 s") bad = 1
    }
    END { exit !(profiles == 1 && rows > 0 && durations == 1 && !bad) }
' result/serial.log
grep -qx SHARE-FINISHED result/serial.log
grep -qx 'GUEST-EXIT 0' result/serial.log
for tag in "$@"; do grep -qx "DONE $tag" result/serial.log; done
