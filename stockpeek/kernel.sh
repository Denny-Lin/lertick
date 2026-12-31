#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
source_sha=8cd9520d35a6c38db6567e97dd93b1f11f185dc6
test "$(git -C linux-lab rev-parse HEAD)" = "$source_sha"
test -z "$(git -C linux-lab status --porcelain)"
mkdir kernel-evidence kernel-images
out="$PWD/linux-build"
export ARCH=x86_64 LOCALVERSION=-stockpeek
export KBUILD_BUILD_USER=lab KBUILD_BUILD_HOST=runner KBUILD_BUILD_VERSION=1
export KBUILD_BUILD_TIMESTAMP='2026-12-31T00:00:00Z'
make -C linux-lab O="$out" x86_64_defconfig
cfg="$out/.config"
linux-lab/scripts/config --file "$cfg" \
  -d LOCALVERSION_AUTO -e MODULES -d DRM -d SND -d MEDIA_SUPPORT \
  -d USB_SUPPORT -d NETDEVICES -d ATA -d SCSI \
  -d DEBUG_INFO_NONE -d DEBUG_INFO_SPLIT -d DEBUG_INFO_REDUCED \
  -e DEBUG_INFO_DWARF_TOOLCHAIN_DEFAULT -e DEBUG_INFO_BTF \
  -e SMP -e HYPERVISOR_GUEST -e KVM_GUEST -e PARAVIRT -e PARAVIRT_SPINLOCKS \
  -e SCHED_CLASS_EXT -e BPF -e BPF_SYSCALL -e BPF_JIT \
  -e BPF_JIT_ALWAYS_ON -e BPF_EVENTS -e CGROUPS -e CGROUP_BPF \
  -e PERF_EVENTS -e KPROBES -e FTRACE -e FUNCTION_TRACER -e DYNAMIC_FTRACE -e KPROBE_EVENTS \
  -e IKCONFIG -e IKCONFIG_PROC -e SYSFS -e PROC_FS -e DEVTMPFS -e DEBUG_FS \
  -e TMPFS -e BLK_DEV_INITRD -e RD_GZIP -e SYSVIPC -e NET -e UNIX \
  -e TTY -e SERIAL_8250 -e SERIAL_8250_CONSOLE
make -C linux-lab O="$out" olddefconfig
cp "$cfg" kernel-images/config
grep -Fx '# CONFIG_SCHED_CORE is not set' "$cfg"
for c in MODULES KVM_GUEST HAVE_PV_STEAL_CLOCK_GEN SCHED_CLASS_EXT BPF_SYSCALL BPF_JIT DEBUG_INFO_BTF \
    CGROUP_BPF BPF_EVENTS DYNAMIC_FTRACE_WITH_DIRECT_CALLS DEBUG_FS DEVTMPFS TMPFS RD_GZIP SYSVIPC UNIX \
    SERIAL_8250_CONSOLE; do
    grep -Fx "CONFIG_$c=y" "$cfg"
done
printf '%s\n' "$source_sha" > kernel-images/source
{
    git -C linux-lab rev-parse HEAD
    gcc --version
    pahole --version
} > kernel-evidence/toolchain
make -C linux-lab O="$out" -j"$(nproc)" prepare > kernel-evidence/prepare.log 2>&1 || {
    tail -100 kernel-evidence/prepare.log
    exit 1
}
make -s -C linux-lab O="$out" kernelrelease > kernel-images/release
grep -Fxq 7.1.0-stockpeek kernel-images/release
make -C linux-lab O="$out" -j"$(nproc)" bzImage > kernel-evidence/build.log 2>&1 || {
    tail -100 kernel-evidence/build.log
    exit 1
}
test -z "$(git -C linux-lab status --porcelain)"
cmp "$out/include/config/kernel.release" kernel-images/release
cmp "$cfg" kernel-images/config
cp "$out/arch/x86/boot/bzImage" kernel-images/kernel
(cd kernel-images && sha256sum kernel config release source > SHA256SUMS)
