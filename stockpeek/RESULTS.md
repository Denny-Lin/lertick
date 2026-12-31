# Stock Linux 7.1 queue scan versus an added miss check

F's existing Linux 7.1 direct-peek path had a +1.66% pooled
throughput effect against the diagnostic variant with an added
count after a miss. This comparison did not meet the planned
repeatability gate. Keep F's current behavior.

Both arms used the same unmodified Linux v7.1 source, built into
one guest kernel image. The diagnostic arm changes one upper
version boundary in scratch BPF source. After a positive miss
count, the v7.1 compatibility path peeks again. Linux 7.0 uses
an iterator there. This is a workload-level comparison on one
kernel version.
[GitHub Actions run](https://github.com/Denny-Lin/lertick/actions/runs/52966000296).

The two four-vCPU hosted runners each booted an eight-vCPU KVM
guest with PostgreSQL limited to CPUs 0–3. All 64 six-second,
read-only windows passed. The actual loader arguments, executable
hashes and the stock peek symbol were verified in each loaded
window. All measured scheduler event deltas were zero.

| Direct peek relative to the extra-count arm | Runner 1 | Runner 2 | Pooled |
| --- | ---: | ---: | ---: |
| TPS | +1.44% | +1.99% | +1.66% |
| Faster pairs | 11/12 | 8/12 | 19/24 |
| Largest repeated F/F absolute TPS log change, converted to % | 8.63% | 2.65% | 8.63% |
| Busy CPU per transaction | −1.35% | −1.86% | −1.60% |
| System CPU per transaction | −0.39% | −4.91% | −3.65% |
| p99 latency | +0.89% | −0.49% | +0.37% |
| p99.9 latency | −0.24% | +1.53% | +1.53% |
| Visible guest steal per transaction | +3.08% | −12.06% | +0.19% |

Effects are median adjacent-pair log ratios converted to percentages.
Neither throughput median exceeded its runner's same-F variation,
and runner 2 missed the ten-pair requirement. The EEVDF bookends had
higher median TPS and lower busy CPU per transaction than either
arm on both allocations. Those values are descriptive.

All 1,296 worker records across 96 equal and mixed service windows
showed positive CPU service. The longest service gaps on the
two runners were 49.423 and 54.058 ms for direct peek and 56.854 and
48.080 ms for the control. They include guest scheduling delays.
The service event brackets showed no bypass.
