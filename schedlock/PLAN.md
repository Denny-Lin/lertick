# Time each lock acquisition in the move call that incurred it

Rejected remote moves previously took more time per call, while
successful remote moves took more time in aggregate. Neither
inclusive measurement isolates the source runqueue lock. This
experiment measures four acquisition sites on the same sampled
invocations and partitions them by their eventual move outcome.
[Previous outcome measurements](../schedroute/RESULTS.md).

Repeat the same four observed and four observer-off F/EEVDF pairs on
each of two four-vCPU GitHub allocations. Use a disposable Linux v7.0
kernel, an eight-vCPU KVM guest, PG18 read-only pinned to guest CPUs
0–3 and unchanged F. Check that core scheduling is disabled in the
guest configuration, so the callback requests its executing CPU.

Take the original lock exactly as before. Bracket the source runqueue
lock, source DSQ lock, destination runqueue lock for a successful
transfer, and dispatcher runqueue restore on the rejected or
nontransferring remote route. This measures elapsed time from issuing
an acquire to getting the lock. It includes uncontended acquisition.
Same-CPU moves do not acquire an already-held runqueue lock again.

The outer move call selects the sample and keeps its success or
failure outcome. Each of its brackets uses the same entry sample
decision. Keep per-CPU exact counts and raw clock sums for every
route and lock. The reader verifies exact acquisitions and selected
counts against the observed route, checks clock consistency, and
reports a time estimate only with at least 30 accepted samples,
99% call coverage and at most 2% rejected samples. It calibrates by
the original empty bracket on that CPU and adjusts for visible KVM
steal. Estimates for the small uncontended sections can be close to
the clock noise. Leave negative calibrated estimates visible.
Each section can reject different sample clocks. Separately weighted
section estimates need not add exactly to the parent call estimate.

The individual lock intervals do not include the associated queue
checks or later work, but they include some timestamp/probe overhead.
The probes can also lengthen lock holds while observing the same
workload. Compare the two allocations and use the existing separate
probe-off phases for performance. This measures why moves are costly.
Changing target ordering, affinity checks or lock validation is
outside this diagnostic.
