# Shorten the dispatch critical section

Linux's remote move takes the task's runqueue lock. A Lertick dispatch can
hold a runqueue lock while it scans queues and compares keys. Shorten work
in the scan without changing its reads, key comparisons, order or move.

- foundarg passes the existing per-CPU scan result pointer to the scan and
  removes the second lookup. The pointer remains nullable.
- stackkey passes the address of a fresh dispatch-local result. The array
  had one live entry per CPU at constant key zero. Only dispatch uses the
  data and scanning publishes its fresh result before each attempted move.

Review the code and the controls separately before running or classifying
results. The direct replay checks a normal move, an invalid scan, last-try
retry after an uncertain head, and how often the result map is looked up.
Compare the existing multi-CPU service and charging replays byte for byte.
A baseline build held to the optimized lookup count must fail the check.

For each arm use the unchanged F and the EEVDF bookends, two runs per
architecture, two affinity sizes and 12 KVM pairs with 4 of 8 vCPUs allowed.
Track TPS, p99, p99.9 and busy CPU cost under the existing paired plan.
Keep the 1–8 CPU equal- and mixed-weight checks. Count source-rq contention
with matching probes only in separate diagnostic windows. Report both time
per valid call and aggregate wait per transaction. Require improvement
beyond the repeated baseline, no loss of service, and unchanged scheduler
rules before proposing adoption. See [the paired plan](../repeat/PLAN.md).

A separate shiftarg trial passes the current CPU state pointer already
looked up by the scan. It still reads each field at the original point.
The pointer stays nullable and the other CPUs' lookups stay separate.
The replay checks all-CPU and prev-only paths with and without CPU state.
An unchanged F held to the trial lookup count must exit at that check.
