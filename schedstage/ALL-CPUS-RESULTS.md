# Dispatch remains the largest measured F callback at full affinity

Two four-vCPU x86 GitHub runner allocations booted the previously
used observer kernel in eight-vCPU guests. This time PostgreSQL could run on all
eight guest CPUs. Both possible CPUs and the postmaster's actual
affinity were verified as 0–7. Both guests ran the same 16-window
F/EEVDF protocol with read-only PostgreSQL and matched their saved
loader, source and kernel digests. No scheduler source changed.
[GitHub Actions](https://github.com/Denny-Lin/lertick/actions/runs/52955806485)

| Counted window medians per completed transaction | Runner 1 | Runner 2 |
| --- | ---: | ---: |
| F CPU assignment changes, at wakeup | 0.768 | 0.765 |
| F CPU assignment changes, at dispatch | 0.444 | 0.440 |
| F changed CPU, independent trace counter | 1.211 | 1.205 |
| EEVDF changed CPU, independent trace counter | 0.047 | 0.034 |
| F wakeup CPU selection, µs | 0.741 | 0.499 |
| F dispatch callback, inclusive µs | 13.592 | 9.764 |
| F nested move kfunc, inclusive µs | 9.267 | 6.652 |
| F dispatch less nested move estimate, µs | 5.139 | 3.149 |
| F wakeup enqueue callback, µs | 1.182 | 0.830 |
| F deferred kick handler, µs | 0.046 | 0.031 |

Both runners put about 63% of the attributed assignment changes at
wakeup, versus about half with four guest CPUs allowed. The callback
and move intervals are overlapping and calibrated separately. Their
within-window difference includes scan, accounting, iterator
preparation and callback overhead. All estimates subtract visible
guest steal and empty-clock calibration. They do not isolate the
actual CPU time or a particular lock's wait. F's deferred kick
handler crossed the sample threshold in this configuration, where its
measured cost was small.

In observer-off F/EEVDF pairs, F throughput was lower by 16.03% and
17.22%, using the median paired log ratios. System CPU per completed
transaction was higher by 12.66 and 8.46 µs at the median. Visible
guest steal per transaction was higher by 22.58 and 14.80 µs. The
clean F runs made 0.456 and 0.542 idle-first
attempts per transaction at the median and found 0.0045 and 0.0058
idle CPUs per transaction. The same action counters had been zero
in the pinned workload.

The full-affinity configuration changes the allowed set, the available
guest CPUs per PostgreSQL thread and the conditions for the default
wake learner. The runner allocations also differ. Its higher inclusive
dispatch cost cannot be assigned to one of those changes. The persistent
dispatch cost motivates splitting the queue helpers from the other work.
[Previous pinned callback run](https://github.com/Denny-Lin/lertick/blob/73468cae5185aa7581ab03ab668512d1066a422c/schedstage/RESULTS.md)

[Callback estimates](full-callbacks.tsv), [placement counts and timing](full-placement.tsv),
and [transaction and CPU data](full-windows.tsv).
