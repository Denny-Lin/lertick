# Bounded dispatch attempts under sustained PostgreSQL

Keep F. Replacing the numeric iterator with a bounded four-try loop
removed calls from the dispatch hot path. The two virtual guests
won 10/24 matched throughput pairs, with a pooled change of −0.49%.

The [compile and short load](https://github.com/Denny-Lin/lertick/actions/runs/52973877367)
validated F and the trial at `92eaed45c7e65c5c24caaaa31e096c94543f3262`
on x86-64 and AArch64. The `lertick_dispatch` section dropped
from 599 to 590 BPF instruction slots, with zero numeric-iterator
relocations instead of five. Both architectures reproduced
the fourth-attempt move and the deliberate short loop failed
at the refusal check with exit 32. Both builds attached and
unregistered normally.

## Paired 30-second windows

The [paired run](https://github.com/Denny-Lin/lertick/actions/runs/52974580029)
at `5fd19f0dd9da96ed33b1aa4a10decfe596ab4daa` used unchanged
source hashes for F and the trial. Four native jobs completed 96
windows, including CPU masks of width two and four. The two KVM
guests completed 64 windows with PostgreSQL on CPUs 0–3 of eight.
Each guest ran on a four-vCPU host. EEVDF ran at the bookends with
sched_ext disabled. The paired changes are medians of log ratios
converted to percentages. F/F gives the largest absolute log
difference, converted to the corresponding percentage magnitude.

| Environment | Faster TPS | TPS | F/F | Busy CPU/tx | p99 | p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Native, 2 allowed | 10/16 | +0.27% | 0.91% | −0.63% | −0.42% | −0.73% |
| Native, 4 allowed | 11/16 | +0.77% | 1.73% | −0.77% | −1.08% | −0.69% |
| Guest 1, 4 of 8 | 7/12 | +0.26% | 2.06% | −0.01% | −0.12% | −1.90% |
| Guest 2, 4 of 8 | 3/12 | −0.72% | 0.90% | +0.74% | +1.45% | +1.72% |
| Guests pooled | 10/24 | −0.49% | — | +0.39% | +1.45% | +0.50% |

The two native x86 four-CPU medians were +0.80% and +1.32%.
The two AArch64 medians were −0.56% and +0.24%. Only the second
x86 allocation exceeded its own F/F difference at this width.
Neither guest met the [ten-of-twelve and F/F gate](PLAN.md).

Native scheduler event snapshots were unchanged in all measured
loaded windows. Guest terminal cumulative counters include
startup, warm-up and measurement. Both guest arms recorded a few
default refills or bypass dispatches, with normal unload after
the readings. Excluding pairs with these events leaves −0.65%
TPS on seven pairs and −0.34% on nine, respectively. All pairs
remain in the main table.

## Service

Each guest ran 48 service windows using shared masks of one to
eight CPUs and equal or mixed nice values. All 1,296 worker
records showed positive CPU time and completed work. The minimum
weighted share ratios across both guests and all masks were
98.694% for F and 98.767% for the trial. The largest matching
share decrease was 0.695 percentage points with eight equal-weight
CPUs in guest 2. Maximum between-work gaps were 49.733 and
57.055 ms for F and the trial in guest 1, and 58.065 and 58.558 ms
in guest 2. A gap includes host delays. The service runs observe
these masks on hosted guests and give no physical eight-core timing.
