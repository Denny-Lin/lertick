# Compare lock brackets under both guest affinity masks

Reuse the earlier lock observer and the unchanged F binary. Run one
guest with four PostgreSQL CPUs and one with all eight PostgreSQL
CPUs on each of two hosted runners. Reverse the boot order on the
second runner. Each guest has eight vCPUs on a four-vCPU host.

The previous width comparison found fewer rejected remote moves per
transaction on both hosts at eight CPUs. The median of the windows'
adjusted per-rejection times rose from 1.79 and 3.06 µs to 72.50 and
40.32 µs. Measure the source rq lock, source DSQ lock and dispatch rq
reacquisition separately within the move call. The bracket estimates
need not sum to the inclusive estimate. Retain the successful local
and remote move groups as comparisons.

Reconcile per-CPU lock counters with move routes, retain the sampler
and clock validation, and record times per completed transaction.
The observer brackets the lock acquisition call and subtracts the
clock overhead and visible steal on the emitting CPU. This cannot
exclude delayed lock release when another guest vCPU is descheduled.
The measurements describe these hosted allocations and affinity
masks.

[Previous width run](https://github.com/Denny-Lin/lertick/actions/runs/52976949456)
and [lock observer](https://github.com/Denny-Lin/lertick/actions/runs/52950353792).
