# Wake selection under offered PostgreSQL load on hosted Linux

Repeat the offered-load finding directly on four-vCPU x86 and ARM
GitHub runners. Two independent allocations per architecture each
build one F executable and use it for every Lertick window. Compare the
existing `learn`, `current` and `idle` modes. The second fixed mode tests
always attempting the same idle search on eligible synchronous
wakeups while avoiding the predictor. The scheduler source, accounting
and dispatch policy stay fixed.

Use an unthrottled 12-second EEVDF read-only run to set the one offered
rate, 35% of calibration throughput rounded down to a multiple of
1,000 TPS. Keep all 16 clients and PostgreSQL on the full four-CPU
mask. Use a two-second warmup for each 30-second measurement. Each
allocation has EEVDF at both ends and six pairs of each fixed mode
against learning, with three learning repeats for within-policy
variation. Alternate which policy runs first within a pair and which
fixed mode runs first across rounds. Reverse the order on the second
replica. Keep measured data only if both the reported throughput and
completed transactions per declared second are within 2% of the
offered rate, with no failed or skipped transactions.

A repeatable improvement requires both p99 latency and system CPU
per transaction to fall together in at least five of six pairs on
each allocation, median improvements larger than the greatest absolute
change in its three same-policy pairs, and no p99.9 or busy CPU
regression outside those pairs' variation. Also report pgbench
schedule lag, total busy CPU and idle attempts and finds. Report
direction and size by runner and retain adverse cases. Use same-rate
EEVDF measurements as context.

The stock GitHub kernel runs without the additional nested guest or
observer. CPU measurements are system-wide on the runner and PG
latency includes schedule lag. These measurements cover read-only
PostgreSQL at spare capacity and do not determine fairness or support
a default change. Keep raw samples with loader logs and both edges of
CPU accounting and BPF counter snapshots for independent review.
