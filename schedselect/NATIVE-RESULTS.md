# Offered wake placement on four-CPU hosted Linux runners

Neither fixed choice met the repeatability requirement against F's
`learn` on the native hosted runners. The fixed-`current` result
from the nested eight-vCPU guests did not reproduce here. Keep
the existing default.

Four allocations ran directly on GitHub-hosted Ubuntu, two x86-64
and two ARM64. Each used a four-CPU mask and one F executable for
all policies on that allocation. Each bench used scale-10 read-only
PostgreSQL, 16 clients, a single offered rate, 30-second measurements,
six pairs for each fixed policy against `learn`, three `learn`
repeat pairs and two EEVDF bookends. The offered-rate calibration
is per allocation, so absolute rates differ. All 128 windows
passed the exact live-identity, workload and data checks. There were
no failed or skipped transactions. The actual rates were within
0.39% of their targets.

| Fixed choice versus learn | x86 1, 42k TPS | x86 2, 46k TPS | ARM 1, 15k TPS | ARM 2, 16k TPS |
| --- | ---: | ---: | ---: | ---: |
| Current p99 change | +1.78% | −0.47% | −1.61% | +0.54% |
| Current p99.9 change | +4.41% | −1.64% | −1.58% | +6.30% |
| Current p99 schedule lag | +1.02% | 0.00% | −2.57% | +1.14% |
| Current system CPU per transaction | +1.49% | +0.12% | −1.14% | −1.08% |
| Current busy CPU per transaction | +1.37% | −0.67% | −1.24% | −0.82% |
| Current pairs lower on both | 1/6 | 2/6 | 5/6 | 2/6 |
| Idle p99 change | −0.59% | −0.95% | −3.84% | −3.82% |
| Idle p99.9 change | −0.04% | −1.16% | −6.00% | −0.92% |
| Idle p99 schedule lag | −2.02% | −0.86% | −6.56% | −7.65% |
| Idle system CPU per transaction | +1.11% | +2.49% | −1.73% | −1.59% |
| Idle busy CPU per transaction | +0.78% | +0.90% | −1.53% | −1.14% |
| Idle pairs lower on both | 1/6 | 0/6 | 6/6 | 4/6 |
| Learn repeat p99 variation | 2.38% | 0.95% | 3.81% | 7.61% |
| Learn repeat system CPU variation | 1.71% | 1.14% | 3.26% | 5.50% |

Differences are paired log-ratio medians converted to percentages.
The repeat band is the largest absolute log change among the three
same-policy pairs, converted to percentages. The two fixed choices
showed lower system CPU medians on ARM64 and higher medians on x86.
None cleared both the joint pair count and the within-allocation
noise criteria on every allocation. No p99.9 or busy CPU regression
crossed the corresponding repeat band. For fixed `idle` the x86
second allocation had a system CPU regression beyond that band's
system measure.

Fixed `current` had zero recorded idle searches. Fixed `idle`
made 1.67–1.73 attempts and 0.62–0.87 finds per transaction across
the allocations. Learning made 0.093–0.109 attempts and 0.050–0.052
finds per transaction on x86. On ARM it made 0.0044–0.0079 attempts
and 0.0026–0.0041 finds per transaction. Work rates, hardware and
stock kernel builds varied across allocations.

The two EEVDF bookends on each host provide context. Their median
transaction p99 ranged from 184 to 485 µs across the four hosts,
while the learned median ranged from 172 to 394 µs. EEVDF's
reported system CPU was lower on each allocation. Those medians
cover only two EEVDF windows per host. The CPU measurement is
runner-wide and PG's reported latency includes client schedule lag.

[Raw runs and samples](https://github.com/Denny-Lin/lertick/actions/runs/52994358637).
