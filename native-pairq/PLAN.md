# Two preferred queues on four CPUs

Keep the wakeup policy. Group adjacent CPU IDs in pairs for the
all-CPU task list only. Scan the local pair first, then the remaining
pairs in ascending order. A four-CPU scan without retries now reads two
preferred DSQs instead of four. A pair does not imply a shared cache.
Existing keys, eligibility, charging, shifts, prediction and retry
rules stay in place. Each eligible CPU can still see each pair.

This may reduce scan work, but a fuller DSQ can attract more contenders.
Ties inside a pair now follow insertion order, so an earlier runnable
jiffy can be hidden by a task with the same key. A changing head can
also affect both origins on the last try. Neither identical service
order nor a bound on waiting time follows.

First replay the extracted source. Check routing and CPU service through
16 simulated CPU IDs, including odd counts, and enumerate four-CPU
head choices for two key values, two runnable jiffies and two arrival
orders. Check uncertain heads. Four deliberately broken copies must
each fail their designated check. Relabel only expected queue IDs in the
shared regression cases. Require identical outputs there and in the
90 long wake sequences (30 with wrong predictions). Also run 12 fully
eligible tasks over 4,200 simulated slices per CPU, equal weights or
25, 50 and 100, dispatching in both CPU orders. Require exact charges,
a normalized share ratio of at least 95% and no more than three points
below F. Cap consecutive missed slices at 32 and at four above F.
The kernel, timing and concurrency
remain stand-ins. This is a screen for regressions.

On two GitHub allocations with four online vCPUs and no nested guest,
check equal and mixed nice shares at widths 1 through 4 before measuring.
For every trial group require min/max normalized CPU time at least 95%
and within three points below F or better. The worst service gap must
be at most 150 ms and at most twice F plus 25 ms.

Compare default F with this one change on Linux 7.0 x86-64. PostgreSQL
18 select only, scale 10, 16 clients, four threads, 20 seconds per
window and 10% sampling. Use eight balanced pairs and four F/F pairs
per host. On each host require higher TPS and lower p99 and p99.9,
each winning at least seven pairs with median signed log gain above
the largest absolute F/F log difference. Report CPU cost and rescans
separately. EEVDF bookends give context only. Stop on a missed gate.
A pass would still need matched-rate tail tests and broader fairness
checks before adoption.
