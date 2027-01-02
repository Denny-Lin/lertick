# Local preferred DSQ experiment

Baseline F is the submitted source pinned in variant.py. The earlier
local shortcut retained iterator setup and destruction. Here, try to
save both on the first attempt, after all comparisons. No changes to
learning, charge, eligibility, shift, tie order, slice or retry count.

The trial assumes the Linux 7.0 dispatch rq lock. F publishes a preferred
task only on its current rq. Other consumers still use the iterator move,
which takes the source rq before unlinking. The dispatch contains no
buffered insert, so a direct consume cannot flush a pending insertion.
An additional peek checks source CPU, raw bound and eligibility. This
would be unsafe on a shared or remote queue, or with a peer that uses
direct consume remotely. See [move](https://github.com/torvalds/linux/blob/v7.0/kernel/sched/ext.c#L5724-L5770)
and [consume](https://github.com/torvalds/linux/blob/v7.0/kernel/sched/ext.c#L1782-L1824).
The replay models the helpers. It cannot validate concurrency.

Two GitHub allocations, Linux 7.0 x86-64, four online and possible
vCPUs with no quota below four. No nested VM. Compare F and the isolated
trial using the existing saturation gate, eight paired comparisons
and four F/F controls per host, 20 s windows. To advance, require all
three metrics (higher TPS and lower p99 and p99.9) to improve in at
least seven pairs and by a median log ratio exceeding the largest
absolute F/F log difference for that metric, on each host separately.
Keep negative results. Require unchanged replay output and the existing
equal/mixed service checks extended to 1–4 allowed CPUs. Failed service
stops performance tests. A screen is not proof of fairness.

Separately run six permutations of F, trial and same-host EEVDF at
saturation, then at 75% of the smaller F and EEVDF median TPS, rounded
down to 1,000. Each diagnostic window is 15 s. PostgreSQL 18, select
only, scale 10, 16 clients and four threads, 10% transaction sampling.
Include scheduled lag in latency. Flag deviations from target above
2%. Equal-rate windows measure latency, not capacity. Neither diagnostic
can rescue a failed clean comparison. Do not advance a candidate with
repeatable equal-rate regressions or missed load.

Estimate CPU per transaction from runner ticks, the postmaster plus its
live direct children and reaped child time, and waited-for child usage
during the client command. The loader stays alive and snapshots run
outside the child interval. Residual includes other processes, tick
rounding, interrupts and sampling skew. Do not attribute it to scheduling
or hardware effects. No profiling counters added to the scored binaries.
