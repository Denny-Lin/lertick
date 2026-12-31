# A shorter destination lookup did not clear the screen

Keep F. Resolving the same local DSQ through its shorter encoding
gave opposite throughput directions on the two guest allocations.
The pooled +0.31% effect was smaller than the largest F/F change,
and only one allocation reached nine faster pairs.
[GitHub run](https://github.com/Denny-Lin/lertick/actions/runs/52949208059),
[plan](PLAN.md).

The six-second read-only PostgreSQL comparisons ran without probes
on Linux 7.0.0-56-generic, using CPUs 0–3 of eight-vCPU guests. Four
native allocations, two x86-64 and two ARM64, also ran with two and
four CPUs allowed.

| Comparison | Faster pairs | TPS | Busy CPU/tx | System CPU/tx | p99 | p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Guest runner 1 | 5/12 | -0.21% | +0.17% | -1.00% | -1.06% | -0.50% |
| Guest runner 2 | 9/12 | +0.57% | -0.33% | -0.42% | -2.12% | -3.12% |
| Both guest runners | 14/24 | +0.31% | -0.19% | -0.50% | -1.85% | -3.10% |
| Native, two allowed | 10/16 | +0.14% | -0.44% | -0.38% | -0.64% | +0.04% |
| Native, four allowed | 9/16 | +0.04% | -0.05% | -0.31% | +1.78% | +0.60% |

Values are paired medians on the log ratio scale. The largest
guest F/F throughput change was 2.25%. The strongest two-allowed
native pair group, one ARM64 allocation, had a +2.87% median with
four faster pairs. Its F/F pair changed 2.46%, and the other ARM64
allocation gave -0.05%. That architecture-specific result did not
repeat. Excluding pairs with reported bypass dispatch, keep-last,
default refill or fallback leaves ten guest pairs at -0.08% TPS.
Those events include load and warm-up, so the full planned set remains
the primary comparison.

The replay preserved the logical dispatch target and checked the two
planted incorrect encodings. Every worker received CPU service across
96 equal/mixed windows and the 1–8 allowed-CPU masks. The longest
progress gap in eight-allowed mixed service rose from 48.347 to
64.989 ms on runner 1 and fell from 54.747 to 52.763 ms on runner 2.
The changes are observations from these guests. The short performance
screen did not qualify for a sustained comparison.

[Measured pairs and repeat controls](pairs.tsv),
[Service windows](service.tsv).
