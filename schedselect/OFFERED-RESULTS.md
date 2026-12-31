# Fixed current CPU selection lowers offered-load tail latency

At the imposed read-only PostgreSQL rates, fixed current CPU selection
had lower p99, p99.9 and system CPU per completed transaction in all
24 adjacent pairs against learning. Both modes used the same F binary.
Every one of the 64 windows completed within 0.33% of its offered rate,
using either reported TPS or completed transactions per declared
second. None of the nine recorded sched_ext counters changed during
any measured F window.

Each job ran an eight-vCPU guest on a four-vCPU x86-64 GitHub runner.
An unthrottled 12-second EEVDF calibration gave 69,102 and 68,066 TPS.
The resulting fixed rates were 24,000 and 23,000 TPS. The observer
was disabled. Comparisons used 30-second windows, with three learn/learn
repeat pairs, 12 current/learn pairs and two EEVDF bookends per runner.

| Current vs learn | Runner 1 | Runner 2 |
| --- | ---: | ---: |
| TPS | −0.02% | −0.06% |
| p99 transaction latency | −52.56% | −30.45% |
| p99.9 transaction latency | −46.22% | −30.09% |
| p99 schedule lag | −56.49% | −33.84% |
| p99.9 schedule lag | −49.37% | −31.91% |
| System CPU per transaction | −11.95% | −4.68% |
| Busy CPU per transaction | −5.93% | −0.17% |

Each percentage converts the median paired log ratio. The median
changes in system CPU, transaction tails and schedule-lag tails
exceeded the respective same-policy repeat variation on both runners.
Busy CPU on runner 2 stayed within its repeat variation. At the
imposed rate, TPS checks that both arms completed close to their target.

Learning found an idle CPU on 1,741,778 of 9,591,093 attempts (18.16%)
and on 2,008,086 of 9,840,291 attempts (20.41%). These are 0.134 and
0.162 finds per completed transaction. The prior saturated guest run
found an idle CPU in fewer than 1% of attempts. The current policy
made no idle-first attempts.

Schedule lag includes client, server and host delays. Transaction
latency includes that lag, so neither quantile isolates task wake
service. The transaction sample logs stayed inside each guest.
The archived evidence includes the emitted quantiles, sample counts,
CPU snapshots and loader evidence. The two EEVDF bookends illustrate
allocation differences: their p99 was 3.87–4.13 ms on runner 1 and
47.15–62.86 ms on runner 2. This experiment does not establish a
general result against EEVDF or a default policy change.

An earlier run stopped before boot because a negative test used the
wrong fixture anchor. The completed retry fixed that fixture only.

[Completed Actions run](https://github.com/Denny-Lin/lertick/actions/runs/52981292122),
[earlier validation failure](https://github.com/Denny-Lin/lertick/actions/runs/52980161626),
and [saturated comparison](RESULTS.md).
