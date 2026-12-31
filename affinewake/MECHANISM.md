# Does the affinity wake hint avoid transfers?

Repeat the measured 4-of-8 vCPU PostgreSQL workload with the exact
priorcpu and F x86-64 binaries already tested on the stock kernel.
This comparison uses the previously reviewed [activation
observer](../schedpath/RESULTS.md) rather than rebuilding a kernel.

Two independent allocations each run four adjacent F/trial pairs with
observation and four with observation disabled. Reverse the phases
and pair order as in the previous work. Both arms keep sched_ext
enabled during workloads. Require matching packaged and loaded hashes,
successful work and teardown, per-CPU migration reconciliation, and
the same PG cgroup and window boundaries.

Compare guest-wide wake and dispatch changes per transaction and their
sum within the same windows. Require the independent migration trace
to corroborate the net change. Unclassified differences must also be
too small to reverse the paired attribution. Separately compare
pre-switch moves in the sampled PG cohort, with each arm's denominator
and censoring. A rise in dispatch changes can offset a wake reduction.
The observer sees the resulting assignments and cannot tell whether
a particular wake used the new hint or skipped an idle reservation.
An application regression
despite a reduction would require separate evidence about first
execution and idle selection before proposing a narrower wake hint.

This experiment compares the mechanism. Clean throughput evidence from
the earlier stock kernel still controls the adoption decision.
