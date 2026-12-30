# Shorten the dispatch critical section

Linux's remote move takes the task's runqueue lock. A Lertick dispatch can
hold a runqueue lock while it scans queues and compares keys. Shorten work
in the scan without changing its reads, key comparisons, order or move.

- foundarg passes the existing per-CPU scan result pointer to the scan and
  removes the second lookup. The pointer remains nullable.
- stackkey passes the address of a fresh dispatch-local result. The array
  had one live entry per CPU at constant key zero. Only dispatch uses the
  data and scanning publishes its fresh result before each attempted move.

Review the code and the controls separately before running or classifying
results. The direct replay checks a normal move, an invalid scan, last-try
retry after an uncertain head, and how often the result map is looked up.
Compare the existing multi-CPU service and charging replays byte for byte.
A baseline build held to the optimized lookup count must fail the check.

For each arm use the unchanged F and the EEVDF bookends, two runs per
architecture, two affinity sizes and 12 KVM pairs with 4 of 8 vCPUs allowed.
Track TPS, p99, p99.9 and busy CPU cost under the existing paired plan.
Keep the 1–8 CPU equal- and mixed-weight checks. Count source-rq contention
with matching probes only in separate diagnostic windows. Report both time
per valid call and aggregate wait per transaction. Require improvement
beyond the repeated baseline, no loss of service, and unchanged scheduler
rules before proposing adoption. See [the paired plan](../repeat/PLAN.md).

A separate shiftarg trial passes the current CPU state pointer already
looked up by the scan. It still reads each field at the original point.
The pointer stays nullable and the other CPUs' lookups stay separate.
The replay checks all-CPU and prev-only paths with and without CPU state.
An unchanged F held to the trial lookup count must exit at that check.

## A kernel-only isolation

Use upstream Linux 84a0d325b0b7's remote-success unlink in a disposable
v7.0 KVM guest. Both locks already cover the operation; the expected
effect is one fewer source DSQ lock acquisition while holding the source
runqueue on a successful move. Any reduction in failed movers' source
runqueue wait is indirect. The same F executable runs on both kernels.
The kernel compiler, configuration, initramfs and boot arguments other
than the arm are held fixed within each runner.

Two runners use opposite boot order. Each has F/F and patched/patched
pairs to estimate boot-to-boot noise and both directions of the A/B
comparison. Each boot gives three untraced PG windows and a separate
traced window. Compare PG throughput, tail latency and busy CPU per
transaction on the 4-of-8 mask, plus measured source-rq contention.
Both images also run the equal/mixed worker masks for 1–8 CPUs and
EEVDF controls in separate guests. The queued-spin probe excludes the pending-bit fast path. The guests
use the same native queued spinlock path (`nopvspin`), and a missing or
zero source-lock sample cannot establish a reduction. No experiment changes a kernel on
the GitHub host or on the user's machine.

## Charging without repeated map lookup

Chargearg leaves the charge, progress formula and live field reads as
before. During a task's first slice, reuse the mapping of the CPU state
instead of looking up the same array entry three times. This reduces
work in cgroup-independent accounting paths that can hold a runqueue
lock during remote movement. Test shifted progress, repeated observations
and missing state, then use the same paired performance and 1–8 tests.

## Preferred-queue iterator cost

Blockwalk visits four consecutive CPU IDs per numeric iterator step,
keeping the local preferred DSQ first and visiting every other CPU ID
in order. No mask or CPU limit is introduced. The replay checks the full
read sequence for 1–16 simulated CPUs, including a partial final group,
and validates retry versus stop at an untrusted head. The actual BPF
must still pass verifier and attach on both Linux runner architectures.

The first blockwalk passed the replays but Linux rejected the BPF load
with E2BIG on both architectures. Blockcall runs the same four-ID walk
in a separately verified BPF subprogram with initialized shared scan
state. It keeps the same order and live field operations. A nonzero
shift fixture verifies that an incomplete last scan retains its old
shift, while the complete scan raises it before comparing the head.

## Keep the ARM read barrier's result in a register

Barrierreg replaces the volatile write-back after the fetched OR
with a compiler register-use marker. It still initializes the same
stack slot and performs a fetching, ordered OR at each barrier. x86's
compiler barrier stays as before. Require the real BPF objects to keep
the original count and types of atomic OR opcodes, and confirm that
removing a fetch bit fails the comparison. Use the same real loader,
paired performance and service tests. Inspect the disassembly to check
whether the write-back actually disappeared on the tested toolchain.

The performance target for this variable is ARM. At a given mask width,
both ARM runner medians must improve, the pooled median must exceed the
largest absolute F/F control, and at least six of eight pairs must be
faster. Pooled CPU per transaction and p99/p99.9 must not increase. Use
x86-64 to check for regressions, with the same A/A windows. Confirm any
ARM win on two additional ARM runners before proposing it.

## Combine the three lookup removals after isolating them

The [scan-result](https://github.com/Denny-Lin/lertick/actions/runs/52829537465),
[current scan state](https://github.com/Denny-Lin/lertick/actions/runs/52831690938)
and [charging state](https://github.com/Denny-Lin/lertick/actions/runs/52833310971)
trials each built, attached and passed the service workloads. None found
repeatable throughput gains individually. Mapreuse tests whether savings
from stackkey, shiftarg and chargearg together exceed the same baseline
variation. Run all fixtures on both arms and require baseline with
optimized counts to fail. Preferred order and the original move path stay
outside this trial. The kernel experiments use their own unmodified F.

## Replicate the preferred-queue signal in larger guests

The initial eight-vCPU blockcall result was +1.42% in 9 of 12 adjacent
PG pairs, with a largest absolute F/F of 0.69%. CPU cost and both tails
fell. Native four-CPU allocations were inconclusive and pooled tails
rose there. Run two more independently allocated eight-vCPU guests at
the same 4-of-8 mask under the existing balanced plan. Require all
three guest medians to improve, at least 27 of 36 faster pairs and a
pooled increase above the largest absolute F/F observed on those
three hosts. Keep the pooled CPU cost and both tail percentiles from
increasing, and inspect steal. Require complete worker service with no repeatable worse share or gap at any
mask width. A guest signal does not alter the native result.

In a separate direct replay, extract the preferred readers from both
versions and exercise every choosing CPU from 1 to 128 simulated IDs.
Check equal keys, earlier jiffy, early stop and last retry. A mutation
rotates IDs inside complete blocks and must fail the order check even
when it would visit the same set of IDs. The real guest service suite still covers
1–8 allowed CPUs.

## Replicate the combined lookup result in larger guests

The first mapreuse guest shows +1.48% TPS in 10/12 pairs and lower
CPU/transaction and both tails. Its largest F/F is 2.36%, and the
faster arm also has less steal in 10/12 pairs. Treat this as a noisy
lead. Use two new guest allocations and the same three-run replication,
noise, latency, CPU and service criteria as for blockcall. No threshold
changes and no existing arm changes are required to run the repeat.

## Cross-check the kernel change with message passing

Keep the same matched v7.0 images and F loader. Replace PG with
hackbench `-g 64 -l 1000` pinned to CPUs 0–3 of the eight-vCPU guest.
As in the PG plan, each runner has opposite-order boot pairs and F/F
and patched/patched controls. Use three untraced hackbench timings per
boot and take their median; the traced run is only for lock attribution.
Report each boot-pair change in wall time and busy CPU cost for the
fixed work, plus source-rq wait per failed move and the estimated
queued-wait time for one invocation. Require consistent paired gains
beyond the controls on both runners and successful separate worker
checks before calling a repeatable effect on hackbench.

## Check whether long lock waits dominate the mean

Repeat the matched-image PG pairs on two new runners. Keep all untraced
windows at the original six seconds. Use twelve seconds only for the
fourth, traced window. The trace adds separate counts and total time for
source-rq waits above 16 µs after sampling finishes. Report the original
all-sample mean, its portion from long samples and a secondary mean
capped at 16 µs per sampled move. Apply the same formula to all arms and
both return values. Keep every sample in the primary estimate. The cap
checks sensitivity to infrequent long waits and does not identify their
cause. The same throughput and service gates still apply.

## Sustained PostgreSQL measurement for mapreuse

All three short-window medians were positive, with 28/36 faster pairs
and a pooled +0.96% median. A same-F pair differed by 11.27%, and even
excluding that pair the largest F/F difference was 2.36%. Run a separate
confirmation with the same binary, 4-of-8 mask, warm-up, transaction
sampling and paired order on two fresh runner allocations. Change only
the measured window from six to thirty seconds. Require both medians to
be positive, at least 18/24 faster pairs and a pooled gain above the
largest absolute F/F difference of these two runs. Busy CPU/transaction
and both tails must not increase, and workers must receive service without
a repeated deterioration in share or progress gap. Report the short and
sustained estimates separately.

Check the same thirty-second window on native runners as a separate
replication from the eight-vCPU guest. Keep both original masks, two
runner allocations per architecture, EEVDF bookends and the same
F/trial pair order. Require the original native gate at each width
(all four positive medians, at least 12/16 faster pairs, pooled gain
above the largest F/F and non-increased CPU and both tails). Changing
host placement and measured duration could affect the signal, so keep
these results separate from the short native and guest comparisons.

## Cross-check combined lookups with native message passing

Before reading the longer PG comparisons, test the same mapreuse build
under hackbench without a probe. Use its reported wall time for 64
groups and 1,000 messages per sender and keep the same two affinity
widths, four native allocations, EEVDF bookends and F/F controls.
Require all four host medians to improve at the same width, at least
12/16 faster pairs, an effect beyond the largest F/F, and no increase
in pooled busy CPU per invocation. Keep the results separate from the
kernel-only hackbench test and from PG. Archive launch arguments,
combined output and exit codes for both warm-up and measured runs.
The worker and order checks for the same source remain separate.

## Confirm the stable-head move candidate

Snapshot was faster in 15/16 short native four-CPU pairs, on all four
runner medians, and had lower CPU per transaction and both tails. Its
pooled +0.82% TPS came in below the largest 1.07% F/F control. The short
8-vCPU guest gave +0.41% in 8/12 pairs against 1.95% F/F.

Keep the previously replayed snapshot source and run the same 30-second
PG plan as for mapreuse, with four native allocations and two 8-vCPU
guest allocations. Snapshot retains the kernel's move and iterator
cutoff, and it falls back to the locked iterator when the head is
uncertain. Require the same preexisting throughput, CPU, tail and worker
gates. If a sustained width clears them, check the source-runqueue wait
separately under the same workload before attributing the gain to the
remote lock. [Short-window evidence](../repeat/RESULTS.md)
