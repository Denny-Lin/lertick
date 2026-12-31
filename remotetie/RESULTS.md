# Exact remote preferred-queue tie experiment

Keep F's current tie order. The alternative passed the replay and
finite service screens, but missed the performance gate on both
full-affinity guests. The test did not directly count failed remote
moves. Lertick dispatch retries per enqueue fell 24.9% on one guest
and rose 90.5% on the other.

The [short check](https://github.com/Denny-Lin/lertick/actions/runs/52988008886)
loaded and unloaded F and the alternative on x86 and ARM. Four
planted changes failed at their designated checks. The [long
comparison](https://github.com/Denny-Lin/lertick/actions/runs/52988467525)
used 30-second PostgreSQL windows, EEVDF bookends, adjacent F/trial
pairs in both orders, and F/F controls. PostgreSQL could use all
eight CPUs in the guests. The native runners measured two and four
allowed CPUs.

| Alternative relative to F (paired median) | Guest 1 | Guest 2 | Native 2 CPUs | Native 4 CPUs |
| --- | ---: | ---: | ---: | ---: |
| Higher TPS | 6/12 | 2/12 | 8/16 | 11/16 |
| TPS | −0.01% | −0.81% | −0.02% | +0.44% |
| Busy CPU per transaction | +1.31% | +1.07% | −0.18% | −0.45% |
| p99 | +1.34% | +2.66% | +0.15% | −2.03% |
| p99.9 | +0.58% | +2.25% | +0.72% | −2.97% |

The largest absolute TPS differences in F/F pairs were about 3.3%
and 0.48% on the two guests and 5.7% and 1.6% at the two native
widths. The two ARM runners improved in all eight native four-CPU
pairs, while the two x86 runners improved in three out of eight.
The ARM allocations produced distinct F executables from the same
source. Each allocation verified its own binary at load time.

All 1,296 worker records across 96 service windows reported positive
CPU time and checkpoints under masks for one to eight CPUs. The
alternative's worst normalized share ratios on its two guests were
98.86% and 99.17%. Its longest observed gaps were 62.14 ms and
51.06 ms, versus 70.61 ms and 53.06 ms for F. The service screen
covers those finite windows and affinity masks.

Some end-of-load event counters included default refills, dispatch
keep-last or bypass dispatch. They cover the load and warmup as well
as measurement. Removing pairs whose logs show those events leaves 10
and five pairs with TPS medians of +0.08% and −0.79%. The overall
result does not warrant a dedicated observer comparison for this
candidate.
