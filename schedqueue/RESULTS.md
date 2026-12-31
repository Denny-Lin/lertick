# Queue lookup and iterator timings

The preferred-queue miss path is a measurable part of dispatch in this
workload. The [tested revision](https://github.com/Denny-Lin/lertick/tree/ed45d6a7c57a2bd300c06fbe2c14b4725e7111ba)
ran in [Actions](https://github.com/Denny-Lin/lertick/actions/runs/52958510681)
on two independent hosted x86 runners, each with an eight-vCPU KVM
guest on four host vCPUs. PostgreSQL was limited to guest CPUs 0–3.
All 32 read-only, 30-second windows passed the run checks. Four
observed F windows per runner contribute to the helper estimates.

| Median measured cost per transaction in F, µs | Runner 1 | Runner 2 |
| --- | ---: | ---: |
| Entire dispatch callback | 3.660 | 4.386 |
| DSQ move inside dispatch | 1.326 | 1.454 |
| Dispatch minus DSQ move, within each window | 2.334 | 2.931 |
| Preferred queue peek | 0.463 | 0.570 |
| Preferred queue count | 0.419 | 0.574 |
| Preferred queue peek and count, within each window | 0.883 | 1.139 |
| Private CPU queue peek and count, within each window | 0.113 | 0.174 |
| Affinity-list queue peek and count, within each window | 0.156 | 0.171 |
| Iterator create, advance and destroy, within each window | 0.446 | 0.499 |

The inclusive dispatch timing already contains the helper work when
dispatch calls those helpers. The iterator estimates pool both lookup
fallback and move preparation. The callback difference includes
any other dispatch work and accounts for guest steal and calibrated
probe cost only to the extent captured by the sampled clocks.
The preferred-queue peek and count estimates are about 39% of that
difference on both runners (median of the per-window ratios).

Preferred peeks returned NULL in 153,942,015 of 153,948,578 calls
on runner 1 and 132,570,002 of 132,580,956 calls on runner 2.
Preferred count calls matched these NULL returns on each emitter
in every observed F window. Only three of those count calls saw
a positive length, and none failed. The observed frequency was
roughly 15.7–15.9 preferred peeks and as many counts per transaction.
Both preferred paths had full coverage, with more than 240,000
accepted samples per path in each F window.

A NULL return is a snapshot and does not certify a queue remains
empty. The count results include rare positive observations after
NULL. This points to testing a single lookup for the paired
observations while retaining the count and locked fallback.
The current measurements include probe effects and cannot predict
the achievable speedup.

With the observers off, F had 33.39% and 27.44% lower paired
median TPS than EEVDF here, and consumed an additional 7.75 and
9.18 µs of guest system CPU per transaction. Those results apply
to these allocations and do not isolate the contribution of the
queue helpers to the gap.
