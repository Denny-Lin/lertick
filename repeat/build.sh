#!/bin/bash
# Build and replay one change and its unmodified control in the job checkout.
set -euo pipefail
set -euo pipefail
src=scx/scheds/experimental/scx_lertick/src/bpf/main.bpf.c
cp "$src" base.c
echo 'de552c3acc8bf143c64eebe98b71598ea794560786c3b19c4d5178fdd299f890  base.c' | sha256sum -c -
arm=${1:?trial}
python3 bench/candidate.py "$arm"
export FC_TREE="$PWD/scx"
for tag in base "$arm"; do
  mkdir -p bin/"$tag"
  cp "$tag.c" "$src"
  bash replay/run.sh "replay-$tag"
  bash replay/long.sh "$tag"
  cc -std=gnu11 -O2 -I"replay-$tag/clean" replay/members.c -o members
  ./members
  sed -n '/^static __always_inline bool head_key(/,/^}/p; /^__noinline u64 earliest_allowed(/,/^}/p' "$src" > head.h
  owner=0
  if [ "$tag" = owner ]; then owner=1; fi
  cc -std=gnu11 -O2 -DOWNER=$owner -I. -I"replay-$tag/clean" replay/heads.c -o heads
  ./heads
  if [ "$tag" = snapshot ]; then
    sed -n '/^__noinline bool move_found(/,/^}/p' "$src" > snapshot.h
    cc -std=gnu11 -O2 -I. -I"replay-$tag/clean" replay/snapshot.c -o snapshot
    ./snapshot
  fi
  cp long-"$tag"/clean.out "result/$tag-long.txt"
  (cd scx && cargo fmt --check -p scx_lertick && cargo build --release --locked -p scx_lertick && cargo test --release --locked -p scx_lertick)
  cp scx/target/release/scx_lertick bin/"$tag"/
  sha256sum "$tag.c" bin/"$tag"/scx_lertick | tee -a result/hashes
done
cmp result/base-long.txt "result/$arm-long.txt"
test "$(sha256sum bin/*/* | cut -c1-64 | sort -u | wc -l)" = 2
git -C scx diff -- scheds/experimental/scx_lertick > "result/$arm.diff"
