# Keep the wakeup's original runqueue on a published affinity list

The hypothesis is that retaining the old legal CPU avoids an assignment
on wakeup that dispatch often replaces. Run this candidate only if
the preceding per-activation trace shows a repeatable double-move
opportunity in both allocations. Require a median of at least 15% for
double moves among each runner's four classifiable F wake-changing
windows. Separately report moves returning to the old CPU and moves
to a third CPU. With the same eventual dispatch target, retaining
the original CPU can avoid both moves in the first case and the wake
move in the second. Treat that as an opportunity estimate. Hard cases
need to retain service when placement is poor.

The candidate changes only the wakeup hint for an existing movable
task whose cached partial-affinity list still has an exact live mask.
It uses the task's runqueue CPU, which can differ from the callback's
previous-CPU hint. It validates allowed and online membership, leaving
the final selection validation to Linux. The list must already be
published. The existing selector continues handling learned all-CPU
wakes, forks, changed masks, missing state, single or disabled migration,
and disallowed or offline CPUs.

The wake flows through the existing enqueue callback and idle kick.
For an unchanged mask, the candidate and F enqueue to the same DSQ
with the same key calculation. Dispatch's rank comparison, scans,
checked moves and charges use the same code. The change can affect
which CPU's dispatcher wins or when the task queues. It also changes
whether the default selector reserves an idle CPU. The candidate does
not claim exact interleaving equivalence.

Direct replays compile both extracted variants, change the original
CPU independently of the callback hint, and compare same-list queueing,
key and charging under the same supplied events. Cover a changed mask,
offline original CPU, fork, missing context, incomplete list,
migration-disabled, all-CPU C and a changed mask above CPU 63. Each planted
mistake must fail at its own assertion. Reuse the adverse-learning
replays and equal/mixed 1–8 vCPU service checks.

Run 30-second paired read-only PostgreSQL on the packaged kernel,
without timing probes, on two 8-vCPU guests with the workload pinned
to 0–3, and on the native 4-vCPU x86-64 and ARM64 allocations. Use F/F
repeats and EEVDF bookends. Evaluate 2-of-4 and 4-of-4 as separate
strata on native. The candidate branch should have no eligible
workload tasks under 4-of-4, making that stratum a scope check.

Require the same direction on both guest allocations and at least
ten of twelve faster host-matched pairs per guest, with pooled gain
at least 3% and beyond same-version variability. Median CPU cost
and both latency tails must not regress, every service worker must
complete, and the worst weighted share and longest progress gap
must be inspected within each tested mask. Application measurements
alone do not establish live affinity and fairness behavior. A lead
needs confirmation with move counts, a different workload and affinity
stress before it can replace F.
