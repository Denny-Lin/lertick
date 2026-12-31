# One lookup for a peek and its miss count

Keep F. The combined helper was faster in 18 of 24 adjacent pairs
on the tested 4-of-8 vCPU PostgreSQL workload. The pooled TPS
change was +1.24%, and each of the two allocations had 9 of 12
faster pairs. The plan required at least a 3% pooled gain and
at least ten faster pairs on each allocation before confirmation.

Both unmodified F and the candidate used the same disposable
Linux 7.0 guest kernel. Both eight-vCPU guests ran on independent
four-vCPU x86 GitHub runners. PostgreSQL used CPUs 0–3.
There were 64 valid six-second read-only windows. The raw logs
verify live binary identity, candidate-only link to the combined
kfunc, the planned order, zero failed transactions and normal
unload. Both planted head faults hit their designated assertions.
The extracted helper test verified peek before count.
[GitHub Actions run](https://github.com/Denny-Lin/lertick/actions/runs/52961853135).

| Combined helper relative to F | Runner 1 | Runner 2 | Pooled |
| --- | ---: | ---: | ---: |
| TPS | +2.06% | +0.51% | +1.24% |
| Faster pairs | 9/12 | 9/12 | 18/24 |
| Largest repeated F/F absolute TPS log change, converted to % | 0.96% | 0.45% | 0.96% |
| Busy CPU per transaction | −2.09% | −0.49% | −0.65% |
| System CPU per transaction | −3.93% | −2.95% | −3.64% |
| p99 latency | −2.67% | −2.07% | −2.67% |
| p99.9 latency | −9.51% | −9.58% | −9.58% |
| Visible guest steal per transaction | −5.39% | −8.19% | −6.65% |

Effects use the median adjacent-pair log ratio converted to
percent. Excluding three pairs with a reported bypass dispatch
or default refill leaves the TPS gains smaller, at +1.66% and
+0.33% (8 of 11 and 7 of 10 pairs). Those events are available
only as end-of-load counters and may include warm-up. The primary
comparison includes every planned pair.

All 1,296 worker records across 96 service windows show positive
CPU service on affinity widths one through eight. The largest
reported gap on runner 1 was 53.334 ms for F and 63.625 ms for
the combined helper. On runner 2 it was 56.969 ms and 48.053 ms,
respectively. In the largest drop in normalized service ratio
on runner 1, the eight-CPU equal-weight window fell by 1.719
percentage points. These gaps include guest execution delays.

The helper has an experimental Linux API and the candidate cannot
be used standalone. The lower CPU costs and tails in this screen
do not clear the adoption gate. F is preserved.
