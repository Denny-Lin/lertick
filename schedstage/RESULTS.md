# Dispatch is the largest measured sched_ext callback on pinned PostgreSQL

Two independent four-vCPU x86 GitHub runners used the same Linux v7.0
observer kernel in an eight-vCPU KVM guest. PostgreSQL was read-only on
guest CPUs 0–3. Both runners completed 16 thirty-second windows with
unchanged F and EEVDF, including four counted F and four counted EEVDF
windows each. The source, live binary, kernel image, per-CPU snapshots,
completed transactions and workload order were independently checked.
[GitHub Actions](https://github.com/Denny-Lin/lertick/actions/runs/52952905952)

| Calibrated elapsed µs per completed transaction | Runner 1 | Runner 2 |
| --- | ---: | ---: |
| Dispatch callback, inclusive | 3.873 | 2.503 |
| Move kfunc inside dispatch | 1.426 | 1.115 |
| Dispatch minus observed move kfunc | 2.461 | 1.391 |
| Wakeup enqueue callback | 0.708 | 0.424 |
| Running callback | 0.274 | 0.231 |
| Stopping callback | 0.265 | 0.170 |
| Wakeup CPU selection, F | 0.443 | 0.295 |
| Wakeup CPU selection, EEVDF | 0.056 | 0.089 |

Each entry is the median of four counted windows. The dispatch difference
is the median of within-window subtractions. The independent probes
have separate sampling and calibration. The difference is an estimate
that includes scan, preparation, retry and bookkeeping costs. The
dispatch and move rows overlap. These measured intervals subtract
guest-visible steal and empty-clock calibration. They include kernel
callback bookkeeping and are normalized by PostgreSQL transactions,
even when kernel work served other tasks.

Enqueue calls reconciled with F's independent enqueue count. The other
enqueue callback ran 1,126 and 922 times in the two sets of counted F
windows. The deferred kick handler ran 985 and 1,561 times. Each of
those scopes had fewer than 30 accepted samples in every F window, so
the timing is unavailable. A deferred kick invocation may process
multiple requests and excludes delay before delivery.

Observer-off F throughput was 18.11% and 29.60% below EEVDF by the
median of adjacent paired TPS ratios. Whole-guest system CPU was
4.77 and 6.40 µs higher per transaction in those pairs by median
difference. The counted callback estimates are useful for ranking
paths within F. They do not isolate the system CPU difference from
EEVDF or explain a loss as one cause.

The remainder inside dispatch is the next target. Separate preferred
and affinity DSQ reads from iterator setup and cleanup before considering
a shortcut to the rank or eligibility checks. Nothing in this run
changes F.

[Per-window callback estimates](callbacks.tsv)
