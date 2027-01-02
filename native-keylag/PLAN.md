# Which wakeups run first?

In [the wake traces](https://github.com/Denny-Lin/lertick/actions/runs/53299616718)
and [the peer traces](https://github.com/Denny-Lin/lertick/actions/runs/53309057713),
the saturated client/server ratio of completed wakeups was above EEVDF
in four allocations and below it in one. The side waiting longer also
varied. Test whether behind, level or ahead wake keys account for most
of the observed long intervals across machines before designing another
change. No application identity will enter a placement decision.

Use two four-vCPU GitHub x86-64 Linux 7.0 allocations, all four CPUs,
no nested guest. Compare EEVDF, unchanged F and an observed copy of F
in all six orders on each machine. PG 18 select only, scale 10, 16
clients, four threads, 14 seconds with 10% latency sampling. Use
the clean controls to report observer effects. No performance ranking.

For 8 seconds track 16 backends and four client threads verified before
and after the interval. Time a recalculated all-CPU wake key inside
enqueue through the running callback. Exclude first placements and
requeues that retain a key. This omits early wake activation and does
not time the first user instruction. Reject a changed key, overwritten
sample, incorrect identity, time imbalance or broken lifecycle. Count
an open interval only at its start and report it separately.

Compare the wake key to list progress rounded down to the same slice.
Split earlier keys by whether the wakeup floor changed the position.
Keep equal and later keys separate. Report counts, mean completed wait
and intervals of at least 100 microseconds per role and bin. This
classification compares against progress, not against the actual set
of contenders. Different transaction costs and time spent asleep can
change this distribution.

For further investigation, require a key class (behind, level or
ahead) to account for at least half of completed intervals of at least
100 microseconds in at least four of six observed windows per host.
Evaluate each role separately, with at least 100 such intervals per
window for that role. This screen establishes coverage only. Even if
it passes, no change to service accounting or shortcuts past queued
tasks are authorized by these observations.
