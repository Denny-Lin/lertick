#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
test "$(git -C linux-lab rev-parse HEAD)" = 028ef9c96e96197026887c0f092424679298aae8
test -z "$(git -C linux-lab status --porcelain)"
mkdir kernel-evidence kernel-images
out="$PWD/linux-build"
export ARCH=x86_64 LOCALVERSION=-schedorigin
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
{
    git -C linux-lab rev-parse HEAD
    gcc --version
    pahole --version
} > kernel-evidence/toolchain
python3 schedmiss/patch.py
sed -n '/^enum origin_miss {$/,/^};$/p' linux-lab/kernel/sched/schedorigin.h > kernel-evidence/miss-reasons.h
sed -n '/^static __always_inline enum origin_miss$/,/^}$/p' linux-lab/kernel/sched/ext.c > kernel-evidence/miss-predicate.h
test -s kernel-evidence/miss-reasons.h
test -s kernel-evidence/miss-predicate.h
cc -Wall -Wextra -Werror -Ikernel-evidence schedmiss/predicate.c -o miss-predicate
./miss-predicate | tee kernel-evidence/miss-predicate.log
sed 's/return MISS_MEMBERSHIP;/return MISS_SEQUENCE;/' kernel-evidence/miss-predicate.h > kernel-evidence/miss-fault.h
sed 's/"miss-predicate.h"/"miss-fault.h"/' schedmiss/predicate.c > miss-fault.c
cc -Wall -Wextra -Werror -Ikernel-evidence miss-fault.c -o miss-fault
miss_rc=0
./miss-fault > kernel-evidence/miss-fault.log || miss_rc=$?
printf '%s\n' "$miss_rc" > kernel-evidence/miss-fault.rc
test "$miss_rc" -eq 71
sed '/^#include <linux\//d' schedorigin/schedorigin.h > kernel-evidence/gate-header.h
sed -n 's/^[[:blank:]]*struct origin_stamp origin = \(.*ORIGIN_DSQ.*\);$/\1/p' \
    linux-lab/kernel/sched/ext.c > kernel-evidence/gate-expression.h
test "$(wc -l < kernel-evidence/gate-expression.h)" -eq 1
cc -Wall -Wextra -Werror -Ikernel-evidence schedroute/gate.c -o gate
./gate | tee kernel-evidence/gate.log
# Observe the rejection if the nested site starts consulting the global switch.
printf '%s\n' 'origin_begin(ORIGIN_DSQ)' > kernel-evidence/gate-fault.h
sed 's/"gate-expression.h"/"gate-fault.h"/' schedroute/gate.c > gate-fault.c
cc -Wall -Wextra -Werror -Wno-unused-parameter -Ikernel-evidence gate-fault.c -o gate-fault
gate_rc=0
./gate-fault > kernel-evidence/gate-fault.log || gate_rc=$?
test "$gate_rc" -eq 51
grep -Fx 'lost nested move after disabling observer' kernel-evidence/gate-fault.log
grep -Fx 'counted a nested move from before observer start' kernel-evidence/gate-fault.log
git -C linux-lab add -N kernel/sched/{schedorigin.c,schedorigin.h}
git -C linux-lab diff --check
git -C linux-lab diff --name-only > kernel-evidence/changed-files
printf '%s\n' kernel/sched/{Makefile,core.c,ext.c,schedorigin.c,schedorigin.h} |
    cmp - kernel-evidence/changed-files
git -C linux-lab diff > kernel-evidence/observer.diff
sha256sum schedorigin/{patch.py,schedorigin.c,schedorigin.h,kernel.sh} \
    schedroute/gate.c schedlock/patch.py schedmiss/{patch.py,predicate.c} > kernel-evidence/observer-hashes
make -C linux-lab O="$out" -j"$(nproc)" prepare > kernel-evidence/prepare.log 2>&1 || {
    tail -100 kernel-evidence/prepare.log
    exit 1
}
make -s -C linux-lab O="$out" kernelrelease > kernel-images/release
grep -Fx '7.0.0-schedorigin' kernel-images/release
make -C linux-lab O="$out" -j"$(nproc)" bzImage > kernel-evidence/build.log 2>&1 || {
    tail -100 kernel-evidence/build.log
    exit 1
}
cmp "$out/include/config/kernel.release" kernel-images/release
cmp "$cfg" kernel-images/config
cp "$out/arch/x86/boot/bzImage" kernel-images/kernel
(cd kernel-images && sha256sum kernel config release > SHA256SUMS)
