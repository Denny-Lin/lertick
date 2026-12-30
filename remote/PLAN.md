# Remote move failure cost

Measure remote scx_bpf_dsq_move calls in the original F build. A remote task
is classified by its CPU at entry. For sampled calls, account for time spent
in raw_spin_rq_lock_nested on a remote rq and on the dispatch CPU's rq,
and in a queued spinlock slow path on the source DSQ lock if exposed by
the running kernel. Count both successes and failures. The residual
contains unmeasured work and probe overhead. The profile uses elapsed time.
A guest or runner descheduled by its host can appear slower.

Run two contrasting CPU masks on each of x86-64 and AArch64, with two traced
and two untraced F windows per mask in counterbalanced order. The controls
show probe disturbance. Retain raw events and TPS. Compare timings in
traced windows only.

The isolated departure check looks at task DSQ membership after the original
locked iterator and eligibility checks. If the selected task has already
left the scanned DSQ, return false without exchanging runqueue locks. On a
subsequent enqueue the task has a sequence newer than the iterator's cutoff,
under the kernel's existing 32-bit sequence comparison assumption. If the
observation still names the scanned queue, call the same kernel move and
accept its result. The existing search, key bound, migration and affinity
checks, retry count, tie logic, and charging are kept.

Test identical candidate and baseline source except for the departure
check. Retain the iterator and its cleanup. Run the existing service and
charging replays, targeted leave/requeue tests, and the host pairs in
[the dispatch plan](../repeat/PLAN.md). In the eight-vCPU guest retain the
same fixed affinity masks and the positive-service checks. Report lower
shares or larger gaps, even if the workload completes. Keep the change
experimental unless the speedup clears the repeated-baseline threshold
and CPU cost, latency and fairness checks.
