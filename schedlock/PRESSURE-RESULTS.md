# Source runqueue acquisition with added guest CPU load

Holding PostgreSQL on guest CPUs 0–3, adding one busy worker to each
of CPUs 4–7 made failed remote moves much more expensive on both
hosts. Failed remote moves per transaction fell by about two thirds.
The source-runqueue estimate per transaction rose because each
failure spent longer in the measured acquisition bracket.

The matched pairs used the same eight-vCPU guest kernel, F executable
and observer. Host 1 ran quiet first and host 2 ran busy first, each
with 16 30-second windows per boot. Every added worker kept its
one-CPU mask and process identity and logged at least 30.08 seconds of
guest CPU time in each busy bracket. The original host 1 stopped
before the fifth busy workload and was excluded in full. Its
[replacement](https://github.com/Denny-Lin/lertick/actions/runs/52992110361)
checks both enabled state and the next load sequence before a
workload starts. [Host 2 used the original
run](https://github.com/Denny-Lin/lertick/actions/runs/52989542523/job/164068374686).

| Median of counted F windows | Host 1 quiet → busy | Host 2 quiet → busy |
| --- | ---: | ---: |
| Failed remote moves per transaction | 0.160 → 0.054 | 0.514 → 0.163 |
| Source rq acquisition, elapsed µs per failure | 1.35 → 78.59 | 2.67 → 140.13 |
| Visible emitting-CPU steal in that bracket, µs per failure | 0.009 → 16.89 | 0.015 → 117.47 |
| Adjusted source rq acquisition, µs per failure | 1.31 → 65.58 | 2.56 → 22.28 |
| Adjusted source rq acquisition, µs per transaction | 0.211 → 3.663 | 1.315 → 3.711 |

Paired busy/quiet log-ratio medians for adjusted cost per failure
were 53.37× and 8.54×. Per transaction they were 17.99× and 2.63×.
Restricting the data to emitting CPUs 0–3 gives essentially the
same answers. CPUs 4–7 emitted too few failed moves to estimate
their time per failure. Neither emitter group identifies the
task itself.

Under added load, clean PostgreSQL throughput fell 58.35% and
60.31% with F, and 49.15% and 47.85% with EEVDF. Whole-guest
visible steal per F transaction rose from 0.52 to 99.92 µs on
the first host and from 1.99 to 252.24 µs on the second.
The intervention changes host scheduling, caches and guest workload
together. The adjusted bracket subtracts visible steal for the
emitting guest CPU and calibrated timing overhead. This confirms
that the effect can arise with the application affinity fixed. The
data leave the lock holder's schedule and the separate causes of
the throughput loss unresolved.
