#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
variant=${1:?drawn compiler option}
python3 -B codegen/clang.py --draw | grep -Fx "$variant"
python3 -B codegen/clang.py --selftest
python3 -B codegen/evidence.py --selftest
python3 -B dsqempty/read.py --selftest
mkdir -p scratch/compiler result
src=scx/scheds/experimental/scx_lertick/src/bpf/main.bpf.c
printf '%s  %s\n' de552c3acc8bf143c64eebe98b71598ea794560786c3b19c4d5178fdd299f890 "$src" | sha256sum -c -
mkdir -p bin/{base,codegen}
install -m 755 codegen/clang.py scratch/compiler/clang-base
install -m 755 codegen/clang.py scratch/compiler/clang-codegen
/usr/bin/clang-20 --version > result/compiler
sha256sum /usr/bin/clang-20 >> result/compiler
export LERTICK_CODEGEN_VARIANT="$variant"
export LERTICK_CODEGEN_SOURCE="$PWD/$src"
for tag in base codegen; do
    log="result/$tag.cargo.jsonl"
    export BPF_CLANG="$PWD/scratch/compiler/clang-$tag"
    export LERTICK_CODEGEN_RECEIPT="$PWD/result/$tag.flags.json"
    export TMPDIR="$PWD/scratch/tmp/$tag"
    mkdir -p "$TMPDIR"
    if ! (cd scx && cargo build --release --locked -p scx_lertick \
        --message-format=json-render-diagnostics) > "$log"; then
        tail -25 "$log"
        exit 1
    fi
    test -s "$LERTICK_CODEGEN_RECEIPT"
    exe=scx/target/release/scx_lertick
    obj=$(python3 rqwait/bpf-object.py "$log" "$exe")
    cp "$obj" "result/$tag.bpf.o"
    cp "$exe" "bin/$tag/scx_lertick"
    sha256sum "$src" "result/$tag.clang.bpf.o" "result/$tag.bpf.o" \
        "bin/$tag/scx_lertick" >> result/hashes
    llvm-objdump-20 -dr "result/$tag.bpf.o" > "result/$tag.bpf.dis"
    python3 -B codegen/evidence.py result "$variant" "$tag" > "result/$tag.compile-argv.json"
done
cmp result/base.compile-argv.json result/codegen.compile-argv.json
git -C scx diff --exit-code -- scheds/experimental/scx_lertick
if cmp -s result/base.bpf.o result/codegen.bpf.o; then
    printf '%s\n' 'identical BPF object' > result/decision
else
    printf '%s\n' 'different BPF object' > result/decision
fi
cat result/decision
