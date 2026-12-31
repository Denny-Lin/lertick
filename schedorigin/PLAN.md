# Separate wakeup placement and dispatch migration

The stock-kernel comparison found 1.69 changed CPU assignments per
completed PostgreSQL transaction on F, and very few on EEVDF. Separate
the kernel sites that issue those changes. Build F from the same source
and test read-only PostgreSQL on CPUs 0–3 of an eight-vCPU KVM guest. Two
separate four-vCPU GitHub runners run the same paired 30-second plan.
[Prior comparison](../schedcost/RESULTS.md)

## Observer and counts

Build Linux v7.0 at `028ef9c96e96` in a disposable checkout on the
Lertick workflow. Keep the measurement diff and kernel/config hashes.
The scheduler source and decisions are identical to F. The temporary
kernel adds observation at the following sites:

- `wake_select` surrounds the existing-task `select_task_rq()` call in
  `try_to_wake_up()`. This includes selectors that keep the old CPU.
- `wake_move` covers the changed-CPU branch after the selector returns,
  through the bookkeeping and `set_task_cpu()`. A call counts one
  wakeup-driven change.
- `dsq_kfunc` covers the complete `scx_bpf_dsq_move()` kfunc call.
  This includes local moves, rejected attempts and contention.
- `remote_dsq`, `remote_consume` and `remote_local` surround the
  remote transfer helper at its three different call sites. Each of
  those transfers changes the CPU once. The DSQ transfer interval
  ordinarily sits inside a kfunc interval. Report that subset separately
  and avoid adding it to the inclusive kfunc cost.

In observed windows enable the independent perf changed-CPU counter
before enabling the observer and disable it after turning the observer
off. Read back the observer control at both transitions. Require an
observed wake selection in every counted window and a kfunc move
attempt in every F counted window. Read the cumulative per-CPU
observer snapshots while disabled.
The snapshot callback runs on each emitter CPU so it follows any
IRQ-disabled producer already on that CPU. Reconcile on every emitter.
Record the difference between the perf total and the four classified
move counts. That difference includes other kernel callers and the
slightly wider perf edges. Fail if more than eight classified changes
per CPU are unsupported by perf. Keep the observed difference in the
report. The prior Linux tracepoint filters and switch brackets still
run in every observed window.

## Path time

Use a countdown per emitter and path, sampling every 127 or 131 calls
depending on replica. Sample every EEVDF wakeup migration to cover that
rare branch. Collect empty brackets using the same clock reads for
calibration. Keep total sampled elapsed time, steal time, raw corrected
time, calibration, accepted and rejected records. Use IRQ-disabled
contexts only, skip NMI contexts, and record an unsafe context explicitly.

Read KVM steal on both sides of each monotonic timestamp. Reject a
sample if the steal reading changed across either edge, the clocks went
backward, or the visible steal increment exceeded elapsed time. Require
the guest KVM steal clock to be active. Estimate per-transaction path
time by weighting each CPU's sample mean by its number of observed
calls. Coverage is the fraction of calls on CPUs with at least one
accepted sample and calibration. Report estimates only with at least
99% call coverage, at most 2% rejected samples and no observed unsafe
context. Report raw and calibration-adjusted values separately.
Empty brackets capture clock read overhead. The adjusted estimate
still includes some observer helper and boundary overhead. These are
weighted estimates for the workload, and low sample counts and the
calibration limit their precision.

The estimate is guest elapsed time minus *visible* vCPU steal. Kernel
lock spinning consumes CPU and stays in the estimate. Nested host
pauses and some VM exits can escape that correction. The results are
separate from hardware cycles, asynchronous cache costs and direct
application time. The measured phases compare the same diagnostic
kernel with observation off and on. An off window still has the
diagnostic kernel's layout. Keep unobserved throughput, tail and
per-transaction whole-guest CPU measurements separate.

Any future policy candidate needs repeatable performance gains on the
regular kernel and the existing CPU service, ordering and accounting
checks, including the fixed-policy and adverse-learning cases that
apply to the changed path.
