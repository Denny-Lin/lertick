#!/bin/bash
# Build and replay one change and its unmodified control in the job checkout.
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
  if [ "$arm" = localdsq ]; then
    bash localdsq/check.sh "$tag"
  fi
  cc -std=gnu11 -O2 -I"replay-$tag/clean" replay/members.c -o members
  ./members
  sed -n '/^static __always_inline bool head_key(/,/^}/p; /^__noinline u64 earliest_allowed(/,/^}/p' "$src" > head.h
  cc -std=gnu11 -O2 -DOWNER=0 -I. -I"replay-$tag/clean" replay/heads.c -o heads
  ./heads
  if [ "$arm" = foundarg ] || [ "$arm" = stackkey ] || [ "$arm" = mapreuse ]; then
    expected=2
    case "$tag" in foundarg) expected=1 ;; stackkey|mapreuse) expected=0 ;; esac
    cc -std=gnu11 -O2 -DLOOKUPS=$expected -I"replay-$tag/clean" \
        replay/scan-result.c -o scan-result
    ./scan-result
    if [ "$tag" = base ]; then
      cc -std=gnu11 -O2 -DLOOKUPS=1 -I"replay-base/clean" \
          replay/scan-result.c -o scan-result-fault
      rc=0
      ./scan-result-fault 2>result/scan-result-fault.err || rc=$?
      test "$rc" = 45
      grep -Fx 'found lookup count: 2, expected 1' result/scan-result-fault.err
    fi
  fi
  if [ "$arm" = shiftarg ] || [ "$arm" = mapreuse ]; then
    expected=2
    scan_flags=()
    if [ "$tag" = "$arm" ]; then expected=1; fi
    if [ "$tag" = mapreuse ]; then scan_flags=(-DRESULT_ARG); fi
    cc -std=gnu11 -O2 -DSTATE_LOOKUPS=$expected "${scan_flags[@]}" -I"replay-$tag/clean" \
        replay/scan-state.c -o scan-state
    ./scan-state
    if [ "$tag" = base ]; then
      cc -std=gnu11 -O2 -DSTATE_LOOKUPS=1 -I"replay-base/clean" \
          replay/scan-state.c -o scan-state-fault
      rc=0
      ./scan-state-fault 2>result/scan-state-fault.err || rc=$?
      test "$rc" = 46
      grep -Fx 'state lookup count: 2, expected 1' result/scan-state-fault.err
    fi
  fi
  if [ "$arm" = chargearg ] || [ "$arm" = mapreuse ]; then
    expected=3
    if [ "$tag" = "$arm" ]; then expected=1; fi
    cc -std=gnu11 -O2 -DCHARGE_LOOKUPS=$expected -I"replay-$tag/clean" \
        replay/charge-state.c -o charge-state
    ./charge-state
    if [ "$tag" = base ]; then
      cc -std=gnu11 -O2 -DCHARGE_LOOKUPS=1 -I"replay-base/clean" \
          replay/charge-state.c -o charge-state-fault
      rc=0
      ./charge-state-fault 2>result/charge-state-fault.err || rc=$?
      test "$rc" = 47
      grep -Fx 'charge lookup count: 3, expected 1' result/charge-state-fault.err
    fi
  fi
  if [ "$arm" = blockwalk ] || [ "$arm" = blockcall ]; then
    cc -std=gnu11 -O2 -I"replay-$tag/clean" replay/preferred-order.c -o preferred-order
    ./preferred-order
    if [ "$tag" = "$arm" ]; then
      cp -r "replay-$tag/clean" preferred-order-fault-headers
      python3 - <<'PYTHON'
from pathlib import Path
p = Path("preferred-order-fault-headers/cw-logic.h")
s = p.read_text()
original = "if (i >= cpus)"
assert s.count(original) == 1
p.write_text(s.replace(original, "if (i + 1 >= cpus)"))
PYTHON
      cc -std=gnu11 -O2 -Ipreferred-order-fault-headers replay/preferred-order.c -o preferred-order-fault
      rc=0
      ./preferred-order-fault 2>result/preferred-order-fault.err || rc=$?
      test "$rc" = 48
      grep -Fx 'preferred read order mismatch at width 3' result/preferred-order-fault.err
    fi
  fi
  if [ "$arm" = departed ]; then
    sed -n '/^__noinline bool move_found(/,/^}/p' "$src" > move.h
    trial=0
    if [ "$tag" = departed ]; then trial=1; fi
    cc -std=gnu11 -O2 -Wall -Wextra -DDEPARTED=$trial -I. \
        -I"replay-$tag/clean" replay/departed.c -o departure
    ./departure
    if [ "$tag" = departed ]; then
      sed -n '/^__noinline bool move_found(/,/^}/p' base.c > move.h
      cc -std=gnu11 -O2 -DDEPARTED=1 -I. -Ireplay-base/clean \
          replay/departed.c -o departure-fault
      rc=0
      ./departure-fault 2> result/departure-fault.err || rc=$?
      test "$rc" = 14
      grep -Fx 'check 4 failed: calls == expected' <(sed 's/^line [0-9]* //' result/departure-fault.err)
    fi
  fi
  if [ "$tag" = snapshot ]; then
    sed -n '/^__noinline bool move_found(/,/^}/p' "$src" > snapshot.h
    cc -std=gnu11 -O2 -I. -I"replay-$tag/clean" replay/snapshot.c -o snapshot
    ./snapshot
  fi
  cp long-"$tag"/clean.out "result/$tag-long.txt"
  (cd scx && cargo fmt --check -p scx_lertick)
  if [ "$arm" = barrierreg ] || [ "$arm" = slotfirst ] || [ "$arm" = cpuslots ] || [ "$arm" = maskword ]; then
    cargo_log="result/$tag.cargo.jsonl"
    if [ "$arm" = slotfirst ] || [ "$arm" = cpuslots ] || [ "$arm" = maskword ]; then
      (cd scx && cargo clean --release -p scx_lertick)
    fi
    if ! (cd scx && cargo build --release --locked -p scx_lertick \
        --message-format=json-render-diagnostics) > "$cargo_log"; then
      tail -20 "$cargo_log"
      exit 1
    fi
    obj=$(python3 rqwait/bpf-object.py "$cargo_log" scx/target/release/scx_lertick)
    printf '%s\n' "$obj" > "result/$tag.bpf-path"
    checked=$(sha256sum scx/target/release/scx_lertick)
    sha256sum "$obj" > "result/$tag.bpf-sha256"
    if [ "$arm" = slotfirst ]; then
      cp "$obj" "result/$tag.bpf.o"
      llvm-objdump-20 -dr --section=.text --disassemble-symbols=list_find \
        "$obj" > "result/$tag.list-find"
    elif [ "$arm" = cpuslots ]; then
      llvm-objdump-20 -r "$obj" > "result/$tag.relocs"
    elif [ "$arm" = maskword ]; then
      cp "$obj" "result/$tag.bpf.o"
      llvm-objdump-20 -dr --section=.text "$obj" > "result/$tag.dis"
    else
      llvm-objcopy-20 --dump-section ".text=result/$tag.text" "$obj" "$tag.copy.o"
      llvm-objdump-20 -d --section=.text "$obj" > "result/$tag.dis"
      if [ "$tag" = barrierreg ]; then
        python3 rqwait/check-barrier.py result/base.text result/barrierreg.text
        python3 rqwait/check-barrier.py result/base.text result/barrierreg.text --mutate
      fi
    fi
  else
    (cd scx && cargo build --release --locked -p scx_lertick)
  fi
  (cd scx && cargo test --release --locked -p scx_lertick)
  cp scx/target/release/scx_lertick bin/"$tag"/
  if [ "$arm" = barrierreg ] || [ "$arm" = slotfirst ] || [ "$arm" = cpuslots ] || [ "$arm" = maskword ]; then
    printf '%s  %s\n' "${checked%% *}" "bin/$tag/scx_lertick" | sha256sum -c -
  fi
  sha256sum "$tag.c" bin/"$tag"/scx_lertick | tee -a result/hashes
done
cmp result/base-long.txt "result/$arm-long.txt"
test "$(sha256sum bin/*/* | cut -c1-64 | sort -u | wc -l)" = 2
git -C scx diff -- scheds/experimental/scx_lertick > "result/$arm.diff"
if [ "$arm" = cpuslots ]; then
  bash cpuslots/check.sh
fi
if [ "$arm" = maskword ]; then
  bash maskword/check.sh
fi
