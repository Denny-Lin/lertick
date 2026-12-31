#!/bin/bash
set -eo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
test "$#" = 1 || test "$#" = 2
out=$1
src="${FC_TREE:?}/scheds/experimental/scx_lertick/src/bpf"
mkdir "$out"
cp "$here/cw-check.c" "$src/intf.h" "$src/main.bpf.c" "$out/"
cp "$here/../loopwalk/host.h" "$out/cw-loop-host.h"
arg=()
if [ "$#" = 2 ]; then arg+=(--mutate "$2"); fi
python3 -I -B "$here/cw-extract.py" "$out/main.bpf.c" "$out" "${arg[@]}" > "$out/extract.txt" 2>&1
cc -std=gnu11 -Wall -Wextra -O2 "$out/cw-check.c" -o "$out/cw-check" > "$out/build.txt" 2>&1 || { cat "$out/build.txt"; exit 1; }
cat "$out/build.txt"
cmp "$out/main.bpf.c" "$src/main.bpf.c"
cmp "$out/intf.h" "$src/intf.h"
(cd "$out" && shasum -a 256 main.bpf.c intf.h cw-*.h cw-check.c cw-check > SHA256SUMS)
