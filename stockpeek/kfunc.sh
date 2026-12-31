#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu
tag=${1:?loader arm}
log=${2:?loader log}
case "$tag" in base|stockcount) ;; *) exit 2 ;; esac
link=$(grep -E "^libbpf: extern \(func ksym\) 'scx_bpf_dsq_peek': resolved to vmlinux \[[0-9]+\]$" "$log")
test "$(printf '%s\n' "$link" | wc -l)" -eq 1
printf 'STOCK-KFUNC %s %s\n' "$tag" "$link"
