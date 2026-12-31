# Measure the stock Linux 7.1 queue scan

The 7.0 observer found about sixteen preferred-queue misses per
PostgreSQL transaction. F does a separate count after those misses
on 7.0. On 7.1 it already uses the stock compatible peek directly.
Check the existing fast path on a stock 7.1 kernel and measure the
effect of adding the count on that same image.

Compare unchanged F with a diagnostic control that extends the
existing count-after-miss branch to 7.1. This is one upper version
boundary in scratch BPF source. With a positive count, the pinned
compatibility header still peeks on 7.1. It uses an iterator on 7.0,
so the control does not fully recreate the older kernel path. Neither
build requires a custom kfunc or changes CPU eligibility, comparison,
charging, or the order in which queues are scanned. The extra read
can change which concurrent arrival is seen during a miss.

Build the unmodified Linux v7.1 tag once, with the required KVM and
BPF configuration. In the two independent 4-of-8 vCPU PostgreSQL
guests, compare the two modes using the standard A/A repeats and
EEVDF bookends. Save exact source and binary hashes, kernel and
config hashes, live loader identity, latency and CPU/transaction.
On the same image, check service under equal and mixed weights
with all eight affinity widths.

The faster version qualifies for a sustained result only when it
is faster in at least ten of twelve pairs on both hosts, its gain
exceeds same-mode TPS variation on both, and its busy CPU cost
and tails also improve or stay within the measured same-mode
variation. This measures the end-to-end effect of the extra miss
work on PostgreSQL. The direct dispatch cost remains unmeasured in
this comparison. F's defaults stay in place.
