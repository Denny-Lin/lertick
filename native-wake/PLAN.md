# Wake to CPU by process role

Test whether the extra time in F is concentrated in PostgreSQL
backend wakeups, the load generator or both. Compare unchanged F
(default learned wake placement) and the same kernel's fair class
with sched_ext disabled. Use two separate GitHub allocations on
Linux 7.0 x86-64 with all four hosted vCPUs and no nested guest.

PostgreSQL 18, scale 10, select-only, 16 clients in four pgbench threads
and 16 matching session backends. Identify each session by application
name and check TID, thread group, CPU mask, executable and start time
on both sides of the probe. No profiling query inside the probe interval.

For each saturation and offered-rate phase use four blocks, balancing
the four combinations of scheduler and observer by position. For each
14 s run, trace for 8 s after worker identification or leave tracing
off. Perform the same identity checks. Set the rate to 75% of the lower
untraced saturation median, rounded down to 1,000. Report if achieved
TPS or transactions differ by over 2% from the target. Compare the cost
of tracing to untraced windows separately. Use only untraced windows
to discuss end-to-end performance. The distributions are diagnostic
and can reflect instrumentation overhead. A window under the offered
target cannot support a matched-load conclusion.

Per TID, record sched_waking to sched_wakeup, sched_wakeup to the
first sched_switch selecting the task, and the end-to-end duration.
The switch is before context restoration. The first stage can include
waiting for a prior switch-out. Exclude already-running wakes,
incomplete pairs and unrelated resumptions. Cross-check switch counts
and intervals. Keep raw histograms and report exclusive upper edges.
Distinguish prior to wake target, target to execution and net CPU
changes. CPU changes alone do not identify which helper caused a move.

Do not change fairness rules, learning, keys, charging, relative
placement, slice or eligibility in this diagnostic. A later candidate
would need separate service and uninstrumented throughput, p99 and
p99.9 checks against F on both allocations.
