# Isolate default learning from fixed placement under full affinity

The full-affinity timing run found an available idle CPU in roughly
one out of a hundred attempts by default F. Measure their net effect
together with predictor bookkeeping. Compare F's existing `--select-cpu learn` and
`--select-cpu current` on the same executable. The guest verifies the
actual loader arguments and digest on every window. The default build,
queue ranking and CPU charging remain the same. The learner is loaded
fresh with two seconds of warm-up per window. The fixed mode uses the
waker's CPU for eligible synchronous wakes. Both modes have the same
placement for ineligible wakes.

Use two independent x86 GitHub allocations, eight guest vCPUs on each
four-vCPU runner and CPUs 0–7 available to PostgreSQL. Reuse the earlier
observer kernel with observation disabled. Run the 32-window PostgreSQL
screen in each guest, with paired learned/current runs, three repeated
learned controls, and EEVDF bookends. Compare six-second throughput,
whole-guest busy and system CPU cost per transaction, p99 and p99.9.
Keep guest steal, raw scheduler event snapshots and the actual
idle-first and idle-found counts. A learner with no recorded attempts
or a measured window with scheduler bypass is unsuitable for the comparison.

Confirm with longer windows and a wake-heavy service workload only if
both runners agree on a clear gain beyond their same-mode variation,
with at least ten of twelve adjacent pairs faster on each and
no consistent additional CPU cost or tail regression. This one
full-affinity PostgreSQL case only measures two existing placement
modes. It cannot establish that the learned default performs better
or worse under other masks or workloads.
