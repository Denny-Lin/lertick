# Keeping the original wake CPU reduces assignment changes

Compare unchanged F with the prior-CPU trial using the same eight-vCPU
activation observer and two independent x86 GitHub allocations. PostgreSQL
was read-only on guest CPUs 0–3. All 32 windows completed. Each runner
had four clean and four counted adjacent F/trial pairs. Source and loader
digests, affinity, transactions, order and cleanup matched the plan.
[GitHub Actions](https://github.com/Denny-Lin/lertick/actions/runs/52951264170)

## Wake changes fall and dispatch changes rise

These are medians of adjacent trial-minus-F differences in changes
to CPU assignment per completed transaction. The independent total
comes from a filtered perf count spanning all of the guest.

| Counted comparison | Runner 1 | Runner 2 |
| --- | ---: | ---: |
| Wake assignment changes / tx | −0.907 | −0.865 |
| Dispatch changes / tx | +0.314 | +0.571 |
| Independent all changed CPU / tx | −0.592 | −0.292 |
| Median reduction in independent total | 35.5% | 18.6% |
| Extra dispatch changes / wake changes removed | 34.7% | 66.2% |

The route sum and the independent counter agree on the direction
in all eight pairs. The sum of the two absolute residuals, normalized
to each arm's transaction count, is below 0.000041 changes per transaction
in every pair. Medians are calculated separately, so the first two
displayed rows need not sum to the third.

The activation observer sampled 151,510 F and 150,265 trial wake
episodes for the PostgreSQL cgroup that reached the detached wake path.
F had 75,113 sampled wake changes. Of those, 7,333 moved back to the
original CPU before first execution and 13,650 moved to a third CPU.
The trial had zero sampled wake changes in that cohort. One F episode
and two trial episodes were still open at the sampling cutoff.
Those cohort figures have a different scope from the guest-wide event
counts. They cannot be extrapolated to every wake path or workload.

## Throughput does not improve

Clean paired TPS medians changed by −1.08% and −0.37% (−0.37% pooled),
with two of eight pairs faster. Whole-guest system µs/tx rose by 0.319
on runner 1 and fell by 0.117 on runner 2. The p99.9 changes were
+1,441 and +31.5 µs by paired median. In all eight pairs the direction
of p99.9 change matched the direction of guest-visible steal per
transaction. The comparison cannot isolate a placement effect on the
tail. The clean data do not show a repeatable performance gain from
the reduced movement count.
Keep F. The earlier six-job performance and service comparison reached
the same adoption decision using a separate set of runners.
[Prior performance comparison](https://github.com/Denny-Lin/lertick/blob/e895dae4319cbde8d8005fc88d327d2fe4f05506/affinewake/RESULTS.md)

[Raw-derived paired metrics](priorcpu-pairs.tsv)
