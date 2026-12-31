#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu
tag=${1:?loader arm}
log=${2:?loader log}
test -r "$log"
case "$tag" in
    dsqempty)
        for op in register empty; do
            line=$(grep -E "^libbpf: extern \(func ksym\) 'scx_bpf_lab_group_${op}': resolved to vmlinux \[[0-9]+\]$" "$log")
            test "$(printf '%s\n' "$line" | wc -l)" -eq 1
            printf 'GROUP-KFUNC %s %s\n' "$tag" "$line"
        done ;;
    base)
        if grep -Fq 'scx_bpf_lab_group_' "$log"; then exit 2; fi ;;
    *) exit 2 ;;
esac
