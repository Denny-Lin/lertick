#!/bin/bash
set -euo pipefail
for tag in base cpuslots count-not-bound; do
    if [ "$tag" = count-not-bound ]; then
        headers=wrong-bound
        mkdir "$headers"
        cp replay-cpuslots/clean/{intf.h,cw-loop-host.h} "$headers/"
        python3 - "$headers" <<'PY'
from pathlib import Path
import sys

source = Path("cpuslots.c").read_text()
old = "this >= nr_cpu_slots"
assert source.count(old) == 1
(Path(sys.argv[1]) / "main.bpf.c").write_text(source.replace(old, "this >= nr_possible"))
PY
        python3 replay/cw-extract.py "$headers/main.bpf.c" "$headers"
        want=41
    else
        headers="replay-$tag/clean"
        want=0
    fi
    cc -std=gnu11 -O2 -Wall -Wextra -I"$headers" -Ireplay cpuslots/sparse.c -o slot-bound
    rc=0
    ./slot-bound > "result/$tag.bound.log" 2>&1 || rc=$?
    cat "result/$tag.bound.log"
    test "$rc" = "$want"
done
cmp result/base.bound.log result/cpuslots.bound.log
grep -Ex 'line [0-9]+ check 31 failed: lertick_select_cpu\(full, 0, SCX_WAKE_TTWU\) == 7' \
    result/count-not-bound.bound.log
awk '/^RELOCATION RECORDS FOR / {section=$0} $NF == "scx_bpf_nr_cpu_ids" {print section, $0}' \
    result/base.relocs > result/base.cpu-id-calls
awk '/^RELOCATION RECORDS FOR / {section=$0} $NF == "scx_bpf_nr_cpu_ids" {print section, $0}' \
    result/cpuslots.relocs > result/cpuslots.cpu-id-calls
test "$(wc -l < result/base.cpu-id-calls)" -gt 1
test "$(wc -l < result/cpuslots.cpu-id-calls)" -eq 1
init_section='^RELOCATION RECORDS FOR \[struct_ops\.s/lertick_init\]:'
call='[[:blank:]]+[[:xdigit:]]+[[:blank:]]+R_BPF_64_32[[:blank:]]+scx_bpf_nr_cpu_ids$'
grep -E "${init_section}${call}" result/cpuslots.cpu-id-calls
