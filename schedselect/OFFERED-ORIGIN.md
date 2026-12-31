# Attribute wake and dispatch moves at the fixed offered rate

Repeat the same-binary learn/current comparison with the existing
kernel timing observer and independent migration tracepoint counters.
Keep the full eight-CPU workload mask, 35% rate calibration, 30-second
windows, paired order, same-mode repeats and EEVDF bookends.

Compare real wakeup CPU changes and successful dispatch CPU changes
per completed transaction. Report wake selection, total DSQ move,
failed remote moves and source runqueue acquisition elapsed cost
separately. Preserve the per-CPU counters, sample coverage and
the before/after snapshots. Measure the reader and workload guards
before using the observation data.

The probe can change original costs under the same locks. The clean
paired run establishes the latency and throughput observations.
Timing brackets in this experiment show where measured CPU changes
and time moved when the selector changed. The probe does not assign
observed times to a specific PostgreSQL task or distinguish all
sources of host scheduling delay.

[Clean offered-load comparison](OFFERED.md) and
[lock observer build](https://github.com/Denny-Lin/lertick/actions/runs/52950353792).
