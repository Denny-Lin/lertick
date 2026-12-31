# Source runqueue acquisition dominates failed remote moves

At eight allowed CPUs, acquiring the source runqueue accounted for
98.1% and 97.0% of the adjusted elapsed time of failed remote moves
on the two hosts. At four allowed CPUs, it accounted for 72.3% and
74.6%. The rejected attempts became less frequent, but the source
acquisition cost per transaction increased from 0.33 to 6.20 µs
on runner 1 and from 1.38 to 6.73 µs on runner 2.

Both GitHub-hosted four-vCPU runners booted two eight-vCPU guests
with identical Linux 7.0 observer images, F executables and counter
binaries. PostgreSQL was allowed on CPUs 0–3 in one boot and 0–7 in
the other, in opposite order on the two hosts. The run completed 64
windows, half with the observer off. The independently checked lock
and route counts reconciled per CPU and outcome.

| Runner | Allowed CPUs | Remote failures/tx | Inclusive µs/failure | Source rq µs/failure | Source DSQ µs/failure | Dispatch rq µs/failure |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 4 | 0.178 | 2.58 | 1.87 | 0.089 | 0.041 |
| 1 | 8 | 0.068 | 92.36 | 90.41 | 0.071 | 0.038 |
| 2 | 4 | 0.498 | 3.70 | 2.77 | 0.025 | 0.052 |
| 2 | 8 | 0.169 | 41.07 | 39.88 | 0.026 | 0.027 |

Cells are medians of the four counted F windows per mask. The
percentages in the opening paragraph take the median of the source
rq/inclusive ratio computed within each window. The bracket estimates
can have different clock coverage and need not add to the inclusive estimate.
Source acquisition in successful remote transfers measured 0.167 and
0.214 µs per call at four allowed CPUs and 1.397 and 1.221 µs at eight.

Elapsed brackets subtract visible steal on the emitting CPU and
estimated clock overhead. They measure acquisition as experienced
by the issuer, including contention and cases in which another
guest vCPU may have delayed releasing the lock. The result locates
the delay within the move call. It does not separate active spinning
from all effects of host placement and preemption. The observer
can itself add time under the original IRQ and lock conditions.

This motivates testing whether fewer rejected remote attempts reduce
cost. These measurements do not identify dispatchers simultaneously
choosing the same DSQ. Shortening the DSQ acquisition or reacquiring
the dispatch rq would affect a much smaller measured bracket.

[Run and artifacts](https://github.com/Denny-Lin/lertick/actions/runs/52981463754)
and [experiment plan](WIDTH.md).
