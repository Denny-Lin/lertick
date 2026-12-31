#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
mode=${1:-peekcount}
case "$mode" in
    peekcount|dsqempty) ;;
    *) exit 2 ;;
esac
test "$(git -C linux-lab rev-parse HEAD)" = 028ef9c96e96197026887c0f092424679298aae8
test -z "$(git -C linux-lab status --porcelain)"
mkdir kernel-evidence kernel-images
out="$PWD/linux-build"
export ARCH=x86_64 LOCALVERSION=-"$mode"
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
if [ "$mode" = dsqempty ]; then
    sed_flags=(
        '/^static void lab_group_enqueue(/,/^}/p'
        '/^static void lab_group_dequeue(/,/^}/p'
        '/^__bpf_kfunc s32 scx_bpf_lab_group_register(/,/^}/p'
        '/^__bpf_kfunc bool scx_bpf_lab_group_empty(/,/^}/p'
    )
    python3 dsqempty/kernel_patch.py
    sed -n "${sed_flags[0]};${sed_flags[1]};${sed_flags[2]};${sed_flags[3]}" \
        linux-lab/kernel/sched/ext.c > kernel-evidence/kernel-group.h
    cc -std=gnu11 -O2 -Wall -Wextra -Werror -Ikernel-evidence \
        dsqempty/group-check.c -o helper-check
    ./helper-check | tee kernel-evidence/helper-check.log
    mkdir kernel-evidence/group-fault
    sed 's/atomic_inc_return(dsq->lab_nonempty);/(void)dsq;/' \
        kernel-evidence/kernel-group.h > kernel-evidence/group-fault/kernel-group.h
    cc -std=gnu11 -O2 -Ikernel-evidence/group-fault dsqempty/group-check.c \
        -o group-fault
    ulimit -c 0
    rc=0
    ./group-fault > kernel-evidence/group-fault.log 2>&1 || rc=$?
    test "$rc" = 134
    grep -F '!first->nr && !scx_bpf_lab_group_empty(FIRST, 2)' \
        kernel-evidence/group-fault.log
    printf '%s\n' include/linux/sched/ext.h kernel/sched/ext.c kernel/sched/ext_internal.h \
        > kernel-evidence/expected-changes
    sha256sum schedorigin/kernel.sh dsqempty/{kernel_patch.py,group-check.c} \
        > kernel-evidence/helper-hashes
else
    python3 peekcount/patch.py
    sed -n '/^__bpf_kfunc struct task_struct \*scx_bpf_lab_peek_count(/,/^}/p' \
        linux-lab/kernel/sched/ext.c > kernel-evidence/peekcount-helper.h
    cc -std=gnu11 -O2 -Wall -Wextra -Werror -Ikernel-evidence \
        peekcount/helper-check.c -o helper-check
    ./helper-check | tee kernel-evidence/helper-check.log
    printf '%s\n' kernel/sched/ext.c > kernel-evidence/expected-changes
    sha256sum schedorigin/kernel.sh peekcount/{patch.py,helper-check.c} \
        > kernel-evidence/helper-hashes
fi
git -C linux-lab diff --check
git -C linux-lab diff --name-only > kernel-evidence/changed-files
cmp kernel-evidence/expected-changes kernel-evidence/changed-files
git -C linux-lab diff > kernel-evidence/helper.diff
make -C linux-lab O="$out" -j"$(nproc)" prepare > kernel-evidence/prepare.log 2>&1 || {
    tail -100 kernel-evidence/prepare.log
    exit 1
}
make -s -C linux-lab O="$out" kernelrelease > kernel-images/release
grep -Fx "7.0.0-$mode" kernel-images/release
make -C linux-lab O="$out" -j"$(nproc)" bzImage > kernel-evidence/build.log 2>&1 || {
    tail -100 kernel-evidence/build.log
    exit 1
}
cmp "$out/include/config/kernel.release" kernel-images/release
cmp "$cfg" kernel-images/config
if [ "$mode" = dsqempty ]; then
    nm "$out/vmlinux" | awk '$3 ~ /^scx_bpf_lab_group_(register|empty)$/ {print}' \
        > kernel-evidence/helper-symbol
    test "$(wc -l < kernel-evidence/helper-symbol)" -eq 2
else
    nm "$out/vmlinux" | awk '$3 == "scx_bpf_lab_peek_count" {print}' \
        > kernel-evidence/helper-symbol
    test "$(wc -l < kernel-evidence/helper-symbol)" -eq 1
fi
cp "$out/arch/x86/boot/bzImage" kernel-images/kernel
(cd kernel-images && sha256sum kernel config release > SHA256SUMS)
