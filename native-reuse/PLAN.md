# A different destination when an idle search fails

[Wake diagnostics](https://github.com/Denny-Lin/lertick/actions/runs/53299616718)
compare the previous execution CPU with the next one for matched workers.
Only run this screen if both valid allocations have, at saturation,
a median net CPU change above 25% for both roles on F and below 10%
on EEVDF, with over 200 unsuccessful idle-first calls per 1,000
transactions on untraced F. These counters are host-wide. They do
not attribute a particular migration to a particular search.

When the waker predicts it will continue and cannot find an idle CPU,
queue the wakee on its existing allowed, online CPU instead of switching
it to the waker's CPU. This might save a move and preserve locality.
It could instead increase remote dispatch. This is a full-affinity
synchronous wake experiment. The earlier affinewake trial applied only
to restricted masks and kept the same DSQ. Here the preferred DSQ can
change. A tie can break differently and a racing head can be missed.

No change to the votes, successful idle choice, current arm, mask
eligibility, insertion key, comparisons, charge, slice, retry or idle kick.
Fixed idle uses the same fallback as learned idle. Replay both sources,
including wrong choices and independent scan winners. The trial's
idle-miss expectations change for CPU placement only. Check the actual
task CPU against a differing hint, offline CPUs, an idle hit, selection
bypass, key, cross-CPU service and charge. Also force every idle search
to miss over the 4,106-wake wrong-prediction sequences, checking CPU
selection and identical modeled service in both dispatch orders.
Three mutants must fail on
the intended assertions. Use the existing live worker service screen
on 1–4 allowed CPUs, equal and mixed nice. Failure stops workload tests.

Two GitHub 4-vCPU allocations without a nested guest. PostgreSQL 18
select-only, scale 10, 16 clients, four threads. Each host runs eight
20-second clean pairs plus four F/F pairs. On each host require higher
TPS, lower p99 and lower p99.9, each in at least seven pairs and by a
median log ratio beyond the largest absolute F/F log ratio. Reject a
miss on any metric. Report whole-runner busy CPU per transaction too.

As part of this batch, separately collect two traced pairs in reverse
order for CPU changes by role with two untraced EEVDF reference windows.
These 14-second measurements are diagnostic only. No added variants or
further performance runs after a failed screen. Any success would still
need an equal-rate confirmation and more service checks before adoption.
