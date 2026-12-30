#!/bin/bash
# Build two boot-only guest kernels with the same compiler and configuration.
set -euo pipefail
test "$(git -C linux-lab rev-parse HEAD)" = 028ef9c96e96197026887c0f092424679298aae8
test -z "$(git -C linux-lab status --porcelain)"
mkdir -p kernel-evidence kernel-images
out="$PWD/linux-build"
export ARCH=x86_64 LOCALVERSION=-rqwait
export KBUILD_BUILD_USER=lab KBUILD_BUILD_HOST=runner KBUILD_BUILD_VERSION=1
export KBUILD_BUILD_TIMESTAMP='2026-12-30T00:00:00Z'
make -C linux-lab O="$out" x86_64_defconfig
cfg="$out/.config"
linux-lab/scripts/config --file "$cfg" \
  -d LOCALVERSION_AUTO -d MODULES -d DRM -d SND -d MEDIA_SUPPORT \
  -d USB_SUPPORT -d NETDEVICES -d ATA -d SCSI \
  -d DEBUG_INFO_NONE -d DEBUG_INFO_SPLIT -d DEBUG_INFO_REDUCED \
  -e DEBUG_INFO_DWARF_TOOLCHAIN_DEFAULT -e DEBUG_INFO_BTF \
  -e SMP -e HYPERVISOR_GUEST -e KVM_GUEST -e PARAVIRT -e PARAVIRT_SPINLOCKS \
  -e SCHED_CLASS_EXT -e BPF -e BPF_SYSCALL -e BPF_JIT \
  -e BPF_JIT_ALWAYS_ON -e BPF_EVENTS -e CGROUPS -e CGROUP_BPF \
  -e PERF_EVENTS -e KPROBES -e FTRACE -e FUNCTION_TRACER -e DYNAMIC_FTRACE -e KPROBE_EVENTS \
  -e IKCONFIG -e IKCONFIG_PROC -e SYSFS -e PROC_FS -e DEVTMPFS \
  -e TMPFS -e BLK_DEV_INITRD -e RD_GZIP -e SYSVIPC -e NET -e UNIX \
  -e TTY -e SERIAL_8250 -e SERIAL_8250_CONSOLE
make -C linux-lab O="$out" olddefconfig
cp "$cfg" kernel-evidence/config
{
    git -C linux-lab rev-parse HEAD
    gcc --version
    pahole --version
} | tee kernel-evidence/toolchain
bad=0
for c in KVM_GUEST PARAVIRT_SPINLOCKS SCHED_CLASS_EXT BPF_SYSCALL BPF_JIT DEBUG_INFO_BTF CGROUP_BPF \
    BPF_EVENTS DYNAMIC_FTRACE DEVTMPFS TMPFS RD_GZIP SYSVIPC UNIX SERIAL_8250_CONSOLE; do
    if ! grep -qx "CONFIG_$c=y" "$cfg"; then
        echo "missing CONFIG_$c=y" >&2
        bad=1
    fi
done
if ! grep -qx '# CONFIG_MODULES is not set' "$cfg"; then
    echo "CONFIG_MODULES must be disabled" >&2
    bad=1
fi
test "$bad" = 0
cp "$cfg" kernel-images/config
# kernelrelease does not refresh auto.conf. Prepare it from the final .config.
make -C linux-lab O="$out" -j"$(nproc)" prepare > kernel-evidence/prepare.log 2>&1 || {
    tail -100 kernel-evidence/prepare.log
    exit 1
}
cp "$out/include/config/auto.conf" kernel-evidence/auto.conf
make -s -C linux-lab O="$out" kernelrelease | tee kernel-images/release kernel-evidence/release
test "$(cat kernel-images/release)" = 7.0.0-rqwait
make -C linux-lab O="$out" -j"$(nproc)" bzImage > kernel-evidence/base.log 2>&1 || {
    tail -100 kernel-evidence/base.log
    exit 1
}
cmp "$out/include/config/kernel.release" kernel-images/release
cp "$out/arch/x86/boot/bzImage" kernel-images/base
cmp "$cfg" kernel-images/config
python3 rqwait/kernel-unlink.py
git -C linux-lab diff --check
test "$(git -C linux-lab diff --numstat)" = "$(printf '1\t0\tkernel/sched/ext.c')"
git -C linux-lab diff -- kernel/sched/ext.c | tee kernel-evidence/one-line.diff
make -C linux-lab O="$out" -j"$(nproc)" bzImage > kernel-evidence/unlink.log 2>&1 || {
    tail -100 kernel-evidence/unlink.log
    exit 1
}
cmp "$out/include/config/kernel.release" kernel-images/release
cp "$out/arch/x86/boot/bzImage" kernel-images/unlink
cmp "$cfg" kernel-images/config
if cmp -s kernel-images/base kernel-images/unlink; then exit 1; fi
(cd kernel-images && sha256sum base unlink config release > SHA256SUMS)
cp kernel-images/{SHA256SUMS,config,release} kernel-evidence/
