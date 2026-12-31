#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu
tag=${1:?loader arm}
log=${2:?loader log}
test -r "$log"
case "$tag" in
    peekcount)
        link=$(grep -E "^libbpf: extern \(func ksym\) 'scx_bpf_lab_peek_count': resolved to vmlinux \[[0-9]+\]$" "$log")
        test "$(printf '%s\n' "$link" | wc -l)" -eq 1
        printf 'LAB-KFUNC %s %s\n' "$tag" "$link" ;;
    base)
        if grep -Fq 'scx_bpf_lab_peek_count' "$log"; then exit 2; fi ;;
    *) exit 2 ;;
esac
