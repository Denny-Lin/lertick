# Use a bounded loop for four dispatch attempts

The dispatch entry uses a numeric BPF iterator for four attempts.
Its constructor, first step and cleanup run even when the first
attempt finds a task or continues the current one. In the two
partial-affinity PostgreSQL profiles, F averaged 1.25 and 1.85
dispatch calls per transaction. A bounded C loop could reduce this
overhead. More verifier states may make it impractical.

Keep all four attempts, with last-attempt handling only on
attempt four. Leave the loop body, the state read after a failed
move, the kick after exhausting attempts and the charging rules
unchanged. Disable loop unrolling so the trial can share one loop
body. The old iterator only advances a local integer.

First run the direct C replays and use the fourth-attempt rejection
case to reject a shorter loop. Require the compiled program section
to lose the numeric iterator calls and both builds to load and
unload on hosted x86-64 and AArch64. Run everything in GitHub Actions.
No performance load follows a compile or attach failure.

If both builds pass, screen 30-second matched PostgreSQL pairs against
F and EEVDF, with a one-to-eight CPU service check in each eight-vCPU
guest. Confirm a speedup only with ten of twelve faster pairs and
median TPS above the F/F variation on each of two guests, with
consistent busy CPU and tail latency. The full-width native lanes
must have no repeatable regression.

[F callback profiles](https://github.com/Denny-Lin/lertick/blob/73468cae5185aa7581ab03ab668512d1066a422c/schedstage/RESULTS.md)
and [Linux v7.0 numeric iterator](https://github.com/torvalds/linux/blob/v7.0/kernel/bpf/bpf_iter.c#L770-L825).
