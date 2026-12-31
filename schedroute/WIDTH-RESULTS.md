# Move routes under four and eight allowed CPUs

Both GitHub-hosted four-vCPU runners completed 32 PostgreSQL windows,
16 per affinity mask, in eight-vCPU guests. Runner 1 used CPUs 0–3
first. Runner 2 started with CPUs 0–7 allowed. The four boots used
the same observer kernel, F executable and counter binary. Per-CPU
move outcomes reconciled with the inclusive kfunc counts. The
route clocks accepted 449,627 samples and rejected 22.

Timing, per-transaction values and local move shares are medians of
the four counted F windows per mask. Elapsed time
subtracts visible steal on the emitting CPU and estimated clock
overhead. Transaction denominators use completed work. The counters
include other scheduler activity in the guest.

| Runner | Allowed CPUs | Remote rejections/tx | µs per remote rejection | Remote rejection µs/tx | All move kfunc µs/tx | Local success µs/tx |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 4 | 0.1444 | 1.79 | 0.258 | 1.179 | 0.224 |
| 1 | 8 | 0.0596 | 72.50 | 4.332 | 5.526 | 0.184 |
| 2 | 4 | 0.4984 | 3.06 | 1.497 | 3.562 | 0.412 |
| 2 | 8 | 0.1700 | 40.32 | 6.857 | 10.598 | 0.426 |

Successful local moves rose from 56.2% to 77.3% of calls on runner 1
and from 43.5% to 64.1% on runner 2. They took about 3–4% of inclusive
adjusted move time at eight allowed CPUs. This group includes moves
outside the prospective own-preferred queue shortcut. Its count is
an upper bound on the population that could use the shortcut.

In the counted four-CPU windows the remote rejection averages were
below 3.5 µs. With eight CPUs allowed they ranged from 60.25 to 83.75
µs on runner 1 and from 36.57 to 44.62 µs on runner 2. These figures
cover the full move call. Host scheduling of other guest vCPUs can
contribute to a long acquisition after correcting the emitting
vCPU's visible steal time.

Wake changes made up about 54% and 54% of the summed attributed
changes at width four, and 68% and 63% at width eight.
Wake changes per transaction fell from 0.853 to 0.674 on runner 1
and from 0.901 to 0.765 on runner 2. Successful changed-CPU DSQ
transfers fell from
0.721 to 0.316 and from 0.754 to 0.441.

In the observer-off windows at width four, F was 30.5% and 20.8%
below EEVDF by the median log ratio of four adjacent pairs. At width
eight it was 27.0% above EEVDF on runner 1 and 15.3% below on runner 2.
On runner 1 the per-arm medians moved from 94.5k to 95.7k TPS for F
and from 136.4k to 76.3k for EEVDF.
Changing affinity also changes available workload parallelism
inside each guest. The two allocations disagree on throughput
ranking at full width.

[GitHub Actions run and raw artifacts](https://github.com/Denny-Lin/lertick/actions/runs/52976949456).
