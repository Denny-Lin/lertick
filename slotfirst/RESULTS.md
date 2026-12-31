# First affinity slot probe

Keep F. Probing the first affinity slot outside the numeric iterator
fell short of the gate of 10 faster pairs out of 12 on each guest.

The 30-second PostgreSQL differences take the median of the log
ratios of the candidate to F, then convert it to percent. F/F
takes the largest absolute log ratio between adjacent F windows,
then converts it the same way.
The original ARM jobs timed out downloading packages. Their
replacement used the same sources and workload with a longer
installation budget.

| Context | CPUs allowed | Faster pairs | Median TPS | F/F |
| --- | ---: | ---: | ---: | ---: |
| Native x86-64 | 2 | 4/8 | −0.09% | 0.59% |
| Native x86-64 | 4 | 4/8 | +0.09% | 1.63% |
| Native ARM64 | 2 | 5/8 | +0.88% | 3.87% |
| Native ARM64 | 4 | 0/8 | −0.89% | 2.78% |
| Eight-vCPU guest 1 | 4 | 7/12 | +0.27% | 1.48% |
| Eight-vCPU guest 2 | 4 | 6/12 | −0.05% | 1.43% |

Pooled guest pairs gave +0.21% TPS, +0.10% busy CPU per transaction
and −0.71% system CPU per transaction. Median p99 fell 3.80% and
p99.9 fell 5.36%, within each host's F/F tail variation. Excluding
pairs with a default slice refill or a bypass dispatch in the
cumulative pre-unload counters gave +0.20% TPS and 8/15 faster pairs.
Those counters include time outside the measurement.

Both native smoke runs attached and detached the candidate. The
emitted BPF avoids the collision iterator on a matching first slot.
The direct replay preserved queue choices, tested probes 254 → 1 → 2,
and caught both a restarted walk and the wrong unreadable-slot result.

All 1,296 worker records across 96 service windows reported CPU
time. In the eight-CPU equal-weight windows, the ratio of the
smallest to the largest weight-normalized CPU time on guest 1
went from 99.352% to 97.571% and the longest work gap from
32.283 ms to 58.076 ms. Guest 2 went from
99.394% to 99.301% and from 33.468 ms to 38.259 ms. These were
finite service windows in hosted guests.

[Smoke and replay](https://github.com/Denny-Lin/lertick/actions/runs/52975522009),
[sustained pairs and service](https://github.com/Denny-Lin/lertick/actions/runs/52976301239),
and [ARM replacements](https://github.com/Denny-Lin/lertick/actions/runs/52980173868).
