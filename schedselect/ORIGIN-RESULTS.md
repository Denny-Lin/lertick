# Wake placement and dispatch movement at an offered rate

On both observed eight-vCPU guests, fixed `current` increased
actual CPU changes while reducing failed remote moves and their
source-runqueue acquisition time. Successful wake and dispatch
CPU changes both increased. The largest observed time change was
in the failed move path.

The [observer run](https://github.com/Denny-Lin/lertick/actions/runs/52992410912)
used two four-vCPU hosted x86 runners, each with an eight-vCPU
Linux 7.0 guest and all guest CPUs allowed. All Lertick windows
used executable `592285a8669`. A 12-second EEVDF calibration set
one offered rate per guest. We verified 64 30-second windows, with
12 adjacent learn/current pairs, three learn/learn pairs and two
EEVDF bookends on each host. Both learn/current orders ran six
times per host.

| Paired percentage change, current versus learn | Runner 1, 32k TPS | Runner 2, 22k TPS |
| --- | ---: | ---: |
| Actual CPU changes per transaction | +13.58% | +14.83% |
| Wake CPU changes per transaction | +7.50% | +7.73% |
| Successful dispatch CPU changes per transaction | +22.51% | +24.83% |
| Adjusted wake-selection time per transaction | −24.91% | −23.50% |
| Adjusted full DSQ move time per transaction | −61.61% | −69.71% |
| Failed remote moves per transaction | −14.47% | −19.88% |
| Adjusted failed move source rq acquisition per transaction | −70.53% | −78.45% |
| Adjusted failed move source rq acquisition per failure | −65.44% | −72.87% |

Every pair moved in the indicated direction on these measures.
The median source-runqueue acquisition estimates per failure were
146.53 → 49.79 µs and 134.74 → 36.85 µs. Per transaction they
were 22.40 → 6.51 µs and 28.45 → 6.16 µs. Full DSQ move
time per transaction was 30.66 → 11.57 µs and 37.55 → 11.24 µs.
Acquisition is nested in the full move bracket.

The actual migration counts came from independent guest
tracepoints. The observer reconciled those counts by emitting CPU,
with less than 0.006% unattributed in any Lertick window. The
timing probes sampled one in 127 and one in 131 calls on the two
hosts, respectively, for the Lertick timing estimates. Estimated
elapsed times subtract visible steal of the emitting vCPU and
calibrated clock-pair cost. They can still include host-induced
delay, including while a lock holder is descheduled, and the probes
can affect the measured paths. All totals are guest-wide, divided
by completed PostgreSQL transactions.

The separate [clean offered-load run](https://github.com/Denny-Lin/lertick/blob/5d4593a76d2e6e6d174ca2cd7876581b115ec811/schedselect/OFFERED-RESULTS.md) showed
52.56% and 30.45% lower PostgreSQL p99 and 11.95% and 4.68%
lower system CPU per transaction at 24k and 23k TPS. It used
the same F executable and kernel config digest with a different
observer-off kernel image. The observer differences help explain
where the work moved under its own conditions. They cannot be
converted directly to the uninstrumented throughput, latency or
CPU effects, or generalized to other workloads.
