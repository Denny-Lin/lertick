# Compare common IRQ-off scheduler work

The F stack samples on two hosted guests concentrated at
finish_task_switch and IRQ restore, with no resolved BPF JIT frames in
the retained windows. The software sampler can deliver a pending sample
after interrupts are enabled. The sampled leaf is therefore insufficient
to locate cost inside the runqueue lock.

Extend the existing paired observer on the pinned Linux 7.0 source.
Compare the same unchanged F and EEVDF in two 4-of-8-vCPU read-only
PostgreSQL guest allocations. Only the clean windows determine relative
throughput and aggregate guest system CPU per completed transaction.
Compare each sampled bracket by same-host adjacent pairs.

Measure the IRQ-off scheduling region from just after local IRQ disable
through selection and reschedule clearing. It includes acquiring the
runqueue lock, blocking the previous task when applicable, and selecting
the next one. Measure those three intervals separately. The selector
includes normal class balancing, sched_ext dispatch and any lock drops
those class paths perform with IRQs still disabled. Use the existing
count/coverage, clock, steal and calibration checks.
Capture the observer period once at region entry and reuse it for its
inner calls. The lock bracket includes bookkeeping around acquisition.
Proxy-task resolution after selection is part of the larger region.

Measure the shared wake activation and wakeup-preemption calls together,
and the switch preparation and finish portions separately. The wake
measurement covers those calls in the shared activation path. No
bracket crosses switch_to or the final IRQ restore, and the finish
bracket ends before the final balance callbacks and unlock. Check
switch counts against the independent sched_switch trace per CPU,
allowing a switch at each sampling boundary. Keep the existing
sched_ext callback and move measurements as nested diagnostics.
Do not add nested measurements together and call the result total CPU
cost. Differences between inclusive and inner intervals sampled
independently are approximations. A counted inclusive interval contains
the inner observer overhead, which the empty-clock calibration does
not price. Clean windows use the same diagnostic image with counting
disabled and keep its inactive instrumentation branches.

Distinguish per-call costs from calls per transaction before selecting a
code change. A common interval with no reproducible positive difference
does not justify an optimization. None of these diagnostic changes are
part of the Lertick binary or the stock kernel used by deployments.
