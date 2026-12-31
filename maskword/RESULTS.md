# Direct dispatch affinity bit check

Keep F's kernel helper. The single-word check passed the replay,
build, load, and finite service checks. Throughput changes were
inside same-F repeat variation at both native widths and on both
guests.

The [short check](https://github.com/Denny-Lin/lertick/actions/runs/52990433745)
loaded and unloaded the x86 and ARM objects. Its extracted-source C
replay caught all three planted changes at their designated checks.
The generated path checks mask-word size and the CPU bound before
the direct 64-bit load. The original
affinity helper is still present for the fallback; the migration
restriction still follows the affinity test. Narrow mask-word
behavior was simulated in C.

The [30-second comparison](https://github.com/Denny-Lin/lertick/actions/runs/52991052239)
ran two guest allocations with PostgreSQL limited to CPUs 0–3 of
eight and two native allocations on each architecture with two and
four allowed CPUs. Each pair matched its locally built loader and
source. The ARM F executables differed across allocations. Their
embedded BPF object difference was in BTF metadata and the
executable sections matched.

| Direct check relative to F (paired median) | Guest 1 | Guest 2 | Native 2 CPUs | Native 4 CPUs |
| --- | ---: | ---: | ---: | ---: |
| Higher TPS | 7/12 | 6/12 | 9/16 | 8/16 |
| TPS | +0.04% | +0.13% | +0.24% | −0.01% |
| Busy CPU per transaction | −0.15% | −0.14% | +0.35% | +0.01% |
| p99 | +0.52% | +0.41% | −1.05% | +0.70% |
| p99.9 | +0.87% | −1.07% | −0.87% | +0.42% |

The largest absolute F/F TPS differences were about 0.54% and 1.92% on the
two guests and 2.82% and 1.60% at the two native widths. Excluding
pairs whose logs showed default refill, bypass dispatch or
dispatch keep-last leaves the guest median TPS differences at
+0.03% and +0.13%.

All 1,296 worker records across 96 service windows showed CPU time
and checkpoints at affinity widths one through eight. The
alternative's worst normalized share ratios on the two guests
were 98.23% and 98.48%. Its longest observed gaps were 57.07 ms and
62.00 ms, versus 50.03 ms and 57.47 ms for F.
