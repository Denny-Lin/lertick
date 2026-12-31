# Measure the queue helpers inside dispatch

The callback observer showed repeatable time surrounding the DSQ move
but did not identify what consumed it. Keep the same F source and
four-of-eight CPU PostgreSQL workload. Add kernel clock brackets around
peek, queue count and iterator creation, advancement and destruction.
For peek and count, split F's private CPU, preferred CPU and affinity
list ID families. Record the actual return categories separately.
A NULL peek is a result, not proof a queue stayed empty.

The new probes use the same per-emitter deterministic sampling as
the callback observer, visible guest-steal subtraction and empty-clock
calibration. Counts of outcomes must partition calls on each CPU.
The original callback and migration observers still run. Keep the
EEVDF and observer-off controls, exact image and build checks and the
audited two-runner order. Positive timing estimates require at least
30 accepted samples as well as coverage and clock checks.

The intervals include wrappers and any kernel work inside the measured
helper. Probes can alter timing and contention. The caller's task checks,
comparison and list shift are outside the probes. An iterator advance
may wait for a DSQ lock. Iterator counts and times pool lookup fallback
and move preparation. A destroy call may return without taking any
lock. The count probes on affinity lists include both the list scan's
first count and the check following a NULL peek. These helpers are
already inside the dispatch timing when called there.
Use these data to decide whether empty-queue lookups or preparing a
move are worth changing. Any change must keep concurrent head reads,
selection and accounting correct. No scheduler or runner CPU mask
changes in this experiment.
