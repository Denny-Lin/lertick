# Locate system CPU cost in four-of-eight-CPU PostgreSQL

The timed callback experiments left part of the whole-guest system CPU
gap unlocated. Recheck unmodified F and EEVDF at the same workload before
changing another queue or lock path. Profile the entire guest because
work coordinated across runqueues can run outside the PostgreSQL mask.
The profiling uses a software event and stock packaged guest kernel.

Two independent hosted allocations run opposite window orders. The
eight-vCPU guests use PostgreSQL 18 on vCPUs 0–3. Each has four clean
F/EEVDF pairs and four sampled F/EEVDF pairs, plus two F/F repeat pairs
in each measurement mode. Only the 30-second clean windows determine
throughput, whole-guest CPU per completed transaction and latency.
Keep the profile windows to locate candidate work and check their
perturbation against the clean windows.

Store window order and duration, loader identity, monotonic clock and
CPU accounting brackets, completed and failed transactions, latency
quantiles, sampling tool and JIT symbol receipts, raw lost-event checks
and compressed symbolized CPU callchains. Each profile reports sample
counts and timestamp spans by CPU. Attribute each sample once and
report idle, unknown and callback/JIT attribution separately, with
counts per completed transaction. Use a 20 ms software CPU-clock period
with frame-pointer unwinding capped at 32 frames per sample and no inline
expansion. Profile active work on all eight vCPUs without sampling the
idle task (including work running in the idle task's context). Leave
perf's default rate ceiling and adaptive throttling in place.
If the raw audit finds a lost or throttled event, keep that row's stacks
for diagnosis and exclude them from attribution. Continue collecting
the remaining rows and fail the profile job after exporting its data.
Software CPU-clock timer samples
can miss long IRQ-disabled intervals. Use them to find sampled CPU
contexts, without extrapolating their weights to missing CPU time
or to the full gap. Profile accounting includes setup and teardown.
Guest PostgreSQL affinity is held at 0–3. Host vCPUs are unpinned.
The 1,450-second guest limit includes workload and trace export.
A profile with unresolved BPF JIT symbols cannot rank individual
BPF functions. Retain and label that evidence as unresolved.

Select a candidate from a material, repeatable group on both hosts.
For a policy-neutral candidate require independent code and benchmark
review, scan/charge regression and a negative control that catches a
perturbed decision, plus both 1–8 vCPU service and fair-share checks.
A sustained candidate comparison must improve throughput or CPU per
transaction beyond F/F variation on both fresh allocations, with no
repeatable tail-latency or worker-service regression and EEVDF recorded
on the same kernel. No scheduler source changes in this profiling run.
