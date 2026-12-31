#!/bin/bash
# Record the BPF object actually embedded in each Cargo loader.
set -euo pipefail
src=scx/scheds/experimental/scx_lertick/src/bpf/main.bpf.c
mkdir -p result
cp "$src" base.c
python3 bench/candidate.py emptyhint
clang-20 --version > result/clang
for tag in base emptyhint; do
    cp "$tag.c" "$src"
    (cd scx && cargo clean --release -p scx_lertick)
    log="result/$tag.cargo.jsonl"
    if ! (cd scx && cargo build --release --locked -p scx_lertick \
        --message-format=json-render-diagnostics) > "$log"; then
        tail -20 "$log"
        exit 1
    fi
    loader=scx/target/release/scx_lertick
    obj=$(python3 rqwait/bpf-object.py "$log" "$loader")
    cp "$obj" "result/$tag.bpf.o"
    sha256sum "$tag.c" "$loader" "result/$tag.bpf.o" | tee -a result/hashes
    llvm-objdump-20 -dr --section=.text --disassemble-symbols=earliest_allowed \
        "result/$tag.bpf.o" > "result/$tag.dis"
    sed -n '/ <earliest_allowed>:/,$p' "result/$tag.dis" > "result/$tag.function"
    test "$(grep -c ' <earliest_allowed>:$' "result/$tag.function")" = 1
    test "$(grep -Ec '^[[:space:]]*[0-9a-f]+:' "result/$tag.function")" -ge 10
    llvm-readelf-20 --sections --symbols --relocations --wide \
        "result/$tag.bpf.o" > "result/$tag.elf"
done
git -C scx diff -- scheds/experimental/scx_lertick > result/source.diff
status=0
diff -u result/base.function result/emptyhint.function > result/function.diff || status=$?
case "$status" in
    0) echo 'identical' | tee result/codegen ;;
    1) echo 'disassembly differs; inspect branch and relocations' | tee result/codegen ;;
    *) exit "$status" ;;
esac
