# Most rejected moves still looked compatible before the source lock

Moves that looked incompatible early accounted for 0.263 and
0.043 µs per PostgreSQL transaction of measured source-lock time.
The earlier departure check did not show a repeatable gain in
untraced throughput. The new evidence gives little reason to add
another source-lock check to F.
[Prior departure-check results](../remote/RESULTS.md).

The [completed run](https://github.com/Denny-Lin/lertick/actions/runs/52966674689)
used the same F executable and the
[previously built observer kernel](https://github.com/Denny-Lin/lertick/actions/runs/52964399931/job/163984823077)
on two four-vCPU x86 GitHub runners. Each guest had eight
vCPUs and PostgreSQL was restricted to CPUs 0–3. All 32 read-only
30-second windows passed. The counts below come from the four
observed F windows on each host.

| Selected remote move observations | Runner 1 | Runner 2 |
| --- | ---: | ---: |
| Successful kernel moves | 26,506 | 75,788 |
| Failed kernel moves | 22,859 | 26,316 |
| Failed and looked incompatible before releasing dispatcher rq | 7,409 (32.41%) | 6,763 (25.70%) |
| Failed and first seen incompatible after acquiring source rq | 15,450 (67.59%) | 19,553 (74.30%) |
| Failed and first seen incompatible after also taking source DSQ lock | 0 | 0 |
| Successful with an incompatible early observation | 0 | 0 |

In the final checks, 49,173 failures were classified as DSQ
membership mismatch and two as a newer enqueue sequence.
The first two snapshots can race publication. A compatible early
snapshot and an incompatible later snapshot place the observations
on opposite sides of the lock acquisition. They cannot establish
the precise instant of the change. Zero incompatible early hints
among successful samples does not make an unlocked rejection safe.

| Calibrated elapsed source-lock cost in failed remote moves | Runner 1 | Runner 2 |
| --- | ---: | ---: |
| All failed moves, µs per transaction | 1.291 | 0.298 |
| Early incompatible cohort, µs per transaction | 0.263 | 0.043 |
| Early cohort's share of all failed-move source-lock time | 19.8% | 14.3% |

Both rows of times report medians over four windows. Estimate the
early cohort by weighting each CPU's accepted mean elapsed time,
after visible guest-steal subtraction and empty-clock calibration,
by its total failures times the early fraction of selected
failures. Divide by the completed transactions in that window.
The share is the median of the individual window ratios. The
calibrated times include uncontended acquisition and effects of
instrumentation. They estimate the source-lock work associated with
these observations. They do not forecast the savings from a new
precheck or changes in other CPUs' contention.

The first build stopped on a kernel source anchor before compiling.
With the anchor fixed, the kernel built and the extracted priority
check and its planted fault passed. The next attempt stopped before
measurement because a Python negative fixture changed the adjacent
record too. The completed run reused the verified kernel artifacts
after fixing the fixture's scope. Neither incomplete run contributes
observations.
