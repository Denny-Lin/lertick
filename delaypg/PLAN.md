# EEVDF delayed dequeue and PostgreSQL wakeups

The paired IRQ-off logs had about 1.78–1.83 wakeups and full activation
calls per transaction in F. EEVDF had about 1.28 wakeups, of which only
0.56–0.60 per transaction used the full activation bracket. Linux v7.0
can wake through `ttwu_runnable()` when a task remains on its runqueue.
An EEVDF entity with negative lag can remain there as delayed and be
requeued without full activation. Test how much that feature contributes
under the same PostgreSQL load.

Both treatments run the kernel fair scheduler with sched_ext disabled.
The control keeps the default `DELAY_DEQUEUE`; the diagnostic treatment
turns that one feature off inside a fresh disposable guest before starting
PostgreSQL. Keep the same checked diagnostic Linux 7.0 image, topology,
packages and affinity. No Lertick is attached or modified.

Use two hosted x86 allocations, with guest boot orders on/off/off/on and
off/on/on/off respectively. Each eight-vCPU boot runs two uncounted and
one counted 30-second read-only PG18 windows on guest CPUs 0–3. Compare
adjacent boots within an allocation, with the median of two uncounted
windows for throughput, latency and CPU per transaction. Report the
middle same-feature boot comparison to give a repeat scale.

Only the counted window registers an entry probe on `enqueue_task_fair`.
Count delayed requeues (`ENQUEUE_DELAYED`, 0x20) and normal fair wake
enqueues (`ENQUEUE_WAKEUP`, 0x01) separately, with CPU and running-time
receipts alongside the existing `sched_wakeup` and `sched_switch` counters.
Verify filters, require zero reported probe misses, and compare counts
per completed transaction. A fair
enqueue count is scoped to that kernel call and the requested flag. The
end-to-end measurement keeps the effect of the entire feature change,
including its effect on lag and task selection.
