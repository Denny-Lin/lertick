# The ordinary idle search did not improve PostgreSQL throughput

The trial removes the default selector's synchronous hint for a wakeup
of an existing task with a registered, exact partial affinity mask when
the waker is another allowed CPU. Linux still chooses within the allowed
mask using its ordinary idle search. The waking task goes through F's
shared-list enqueue, rank, dispatch and CPU charging.
[Experiment](https://github.com/Denny-Lin/lertick/actions/runs/52953922964)

Two independent x86 allocations ran eight KVM vCPUs on a four-vCPU
host. Read-only PostgreSQL ran on CPUs 0–3. Four additional native
runners used two and four of their four CPUs, with two x86 and two
ARM allocations. All 160 six-second windows finished. The native
four-CPU PostgreSQL mask covered every possible CPU, so the tested
workload is outside the narrowed selector rule there. Other tasks
on those native runners can have different affinity.

| Configuration | Faster pairs | TPS | Largest F/F | Busy CPU/tx | p99 | p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Four of eight KVM | 3/24 | −1.39% | 2.09% | +1.34% | +1.68% | +0.52% |
| Two of four x86 | 4/8 | +0.20% | 0.66% | −0.14% | +0.96% | +0.69% |
| Four of four x86 | 4/8 | −0.31% | 0.54% | +0.21% | −0.29% | −0.29% |
| Two of four ARM | 4/8 | −0.06% | 7.35% | −0.06% | +0.47% | −1.68% |
| Four of four ARM | 6/8 | +1.40% | 2.82% | −1.35% | +1.90% | +4.04% |

An effect is the exponential of the median of adjacent trial/F log
ratios, minus one and expressed as a percentage. F/F is the largest
ratio of the faster to the slower repeated baseline in that
configuration, minus one and expressed as a percentage. The guest TPS medians
were −1.62% and −0.23%. The CPU figure is system-wide busy time per
completed transaction. This comparison did not count calls taking the
new selector branch or measure the change in migrations.

All six jobs checked both source identities, the replay and seven
planted faults. Each trial and F run verified its live binary. The two
guest service suites had 96 windows and 1,296 worker records with
positive CPU progress. The table shows the eight-allowed-CPU
mixed-weight windows, with ratio defined as smallest over largest
CPU time per unit of weight. A gap includes VM time and measures
the interval between progress markers, including both window edges.

| Runner | F / trial ratio | F / trial maximum gap |
| --- | ---: | ---: |
| 1 | 98.61% / 99.20% | 46.77 / 51.06 ms |
| 2 | 98.27% / 98.85% | 60.31 / 61.60 ms |

Keep F. The candidate missed the throughput and CPU gates. Neither the
longer confirmation nor additional candidate-specific timing is needed
for adoption. The service windows exercise CPU-bound workers over
fixed affinity masks and do not stress repeated synchronous waking.

[Paired measurements](pairs.tsv) and [service windows](service.tsv).
