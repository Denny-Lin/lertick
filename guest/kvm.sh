#!/bin/bash
set -euo pipefail
test -c /dev/kvm
# Use a packaged guest kernel without installing or replacing the host kernel.
mkdir -p rootfs/{etc,usr,bin,sys,dev,proc,root,tmp,var,run,arms} result
cp /usr/bin/busybox rootfs/bin/
cp guest/init rootfs/init
chmod 755 rootfs/init
cc -static -O2 -Wall -Wextra -pthread guest/share.c -o rootfs/bin/share
if test "$*" = 'base affcache E'; then
    cc -static -O2 -Wall -Wextra -Werror affcache/rebind.c -o rootfs/bin/rebind
    sha256sum rootfs/bin/rebind > result/rebind-binary
fi
echo "$*" > rootfs/cases
for tag in "$@"; do
    [[ $tag != E ]] || continue
    exe=bin/$tag/scx_lertick
    cp -r "bin/$tag" rootfs/arms/
    ldd "$exe" | tee "result/ldd-$tag"
    while read -r lib; do
        cp -L --parents "$lib" rootfs/
    done < <(awk '{for (i=1;i<=NF;i++) if ($i ~ /^\//) print $i}' "result/ldd-$tag")
done

pkg=$(apt-cache depends linux-image-generic | awk '/Depends: linux-image-7.*-generic$/ && !v++ {print $2}')
[[ "$pkg" == linux-image-7.*-generic ]]
apt-get download "$pkg"
dpkg-deb -x "$pkg"_*.deb linux
if ! test -e linux/boot/config-"${pkg#linux-image-}"; then
    mods=linux-modules-${pkg#linux-image-}
    apt-get download "$mods"
    dpkg-deb -x "$mods"_*.deb linux
fi
mkdir -p rootfs/boot
cp linux/boot/config-* rootfs/boot/
( cd rootfs; find . -print0 | cpio --null -o -H newc | gzip -1 > ../boot.cpio.gz )
sha256sum linux/boot/vmlinuz* boot.cpio.gz | tee result/kernel
# Use only the guest's initramfs. No disks, network or host directories.
sudo -n timeout 750 qemu-system-x86_64 -nodefaults -no-reboot -display none \
    -serial stdio -monitor none -nic none -accel kvm -cpu host -smp 8 -m 4096 \
    -kernel linux/boot/vmlinuz* -initrd boot.cpio.gz \
    -append 'console=ttyS0,115200 quiet panic=1' \
    | tr -d '\r' | tee result/serial.log | awk '/^WINDOW |^DONE |^SHARE-|^GUEST-|^REBIND|[Ii]nvalid|too large|error|Error|failed|panic|not found|denied/ {print;fflush()}'
grep -qx SHARE-FINISHED result/serial.log
grep -qx 'GUEST-EXIT 0' result/serial.log
for tag in "$@"; do grep -qx "DONE $tag" result/serial.log; done
