# Retaining the old wake CPU did not speed up PostgreSQL

Keep F for this workload. The affinity wake hint missed the throughput
gate on both eight-vCPU guest allocations. It also used more system CPU
per completed transaction in the pooled guest comparison.
[GitHub run](https://github.com/Denny-Lin/lertick/actions/runs/52947310363),
[plan](PLAN.md).

The 30-second read-only PostgreSQL comparisons ran without probes on
Linux 7.0.0-56-generic in eight-vCPU guests, with the server and clients
on CPUs 0–3. Four native allocations, two x86-64 and two ARM64, also
ran with two and four CPUs allowed.

| Comparison | Faster pairs | TPS | Busy CPU/tx | System CPU/tx | p99 | p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Guest runner 1 | 2/12 | -0.82% | +0.81% | +3.39% | +0.82% | +0.23% |
| Guest runner 2 | 7/12 | +0.51% | -0.63% | +0.97% | +3.61% | +40.69% |
| Both guest runners | 9/24 | -0.65% | +0.35% | +2.30% | +1.87% | +0.23% |
| Native, two allowed | 8/16 | +0.04% | -0.44% | -0.11% | -0.56% | -0.83% |
| Native, four allowed | 10/16 | +0.17% | -0.18% | -0.57% | +0.46% | +1.04% |

Values are paired medians on the log ratio scale. The largest guest
F/F throughput change was 4.60%. The guest runner 2 F/F p99.9 values
varied by up to 149.46%. Both guest improvement gates fail. The
two-allowed-CPU native comparison is within that stratum's largest
F/F variation of 1.27%. Four allowed leaves the trial branch inactive
for the PostgreSQL tasks on a four-possible-CPU host.

The guest logs record sched_ext events over the entire load, including
warm-up. Removing pairs with a reported bypass dispatch, keep-last,
default refill or fallback leaves five pairs, with a +0.09% median
TPS change. Keep all 24 pairs for the primary result.

All 96 equal/mixed service windows across the two guests completed.
Every worker recorded CPU service. In the eight-allowed mixed case
the minimum/maximum weighted-service ratio moved from 99.11% to
99.19% and from 98.67% to 99.07%. The longest progress gaps in those
windows rose from 49.157 to 50.561 ms and from 47.988 to 54.795 ms.
These gaps include time the guest was off CPU. The finite service
checks do not establish a general waiting bound.

This run tested application performance, not the migration counts
under the candidate. The separate F/priorcpu observer comparison can
test how much of the hypothesized move reduction occurred.

[Measured pairs and repeat controls](pairs.tsv),
[Service windows](service.tsv).
