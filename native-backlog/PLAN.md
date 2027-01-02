# Can we avoid a queue imbalance before dispatch?

On each of two Linux 7.0 x86-64 GitHub hosts use all four hosted CPUs
directly, no nested guest. Read-only PostgreSQL 18, scale 10, 16 clients,
4 threads, 12-second windows. Four balanced blocks of F and the old
idle-miss trial, each with and without probes, plus EEVDF bookends.
No new scheduling decisions and no performance claims for these probes.

On eligible full-mask wakeups, before returning the CPU handling the
wake (or trying the previous CPU after an idle miss in the old trial),
measure the two preferred queue depths when the CPUs differ. Keep
asynchronous, synchronous without an idle search, and idle-miss paths
separate. Record same CPU separately. The counts are successive,
not atomic. Use system-wide events. They establish possible coverage
only. An idle search that succeeds needs no comparison.

Earlier work tried placing on a shorter queue after a failed search.
Investigate placement on the previously untouched no-search paths
only if the old CPU is different and its queue at least two tasks
shorter on at least 10% of all eligible wakes and at least 100 per
1,000 transactions, in three or more of four instrumented F windows
on each host. Both conditions must hold within the same window.
Do not re-run the earlier policy.

Separately time the existing idle searches in select and enqueue,
split by hit and miss. Per-CPU inner and outer snapshots check the
select counters within one in-flight event. Enqueue searches should
not exceed total enqueues plus one. Reject unknown CPUs and failed
queue queries. Record changes versus clean runs. Elapsed intervals
include clock overhead and interruptions. No claim of avoidable CPU
time or causation. Keep charging, ordering, fairness and the learner
unchanged. Any new candidate requires separate clean pairs, F/F
controls, replay and a service screen.
