# Resolve the same dispatch destination without an explicit CPU ID

On the measured read-only PostgreSQL workload, successful remote
transfers account for more of F's inclusive move time than rejected
remote calls. This trial targets destination resolution on successful
moves. It will also add an executing-CPU test to attempts later rejected
by the kernel, which could outweigh any saving. Its faster lookup
would happen after taking the source locks. Shorter hold time could
indirectly reduce other CPUs' wait.

The one source change is the destination argument to the same move
kfunc call. If the requested CPU equals the CPU executing the callback,
use SCX_DSQ_LOCAL. Otherwise retain SCX_DSQ_LOCAL_ON with the requested
CPU. Linux v6.19 and v7.0 pass this_rq() to destination resolution.
SCX_DSQ_LOCAL selects its local queue directly. SCX_DSQ_LOCAL_ON for
the executing CPU validates a necessarily possible CPU and selects the
same local queue. Task, source iterator, queue order, key bound, affinity,
flags, source lock, retry and charge stay the same. A callback executed
while selecting for a sibling CPU keeps the explicitly requested CPU.
[Linux dispatch target resolution](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/kernel/sched/ext.c#L1214-L1230),
[move and lock path](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/kernel/sched/ext.c#L6129-L6158).

The extracted-source fixture checks the kernel's logical destination
separately from the encoding. It covers nonzero current CPU, a different
requested CPU with and without permission on the executing CPU, the
stale-key and affinity bounds, migration disabled, a refused move and
its subsequent successful retry. Replacing the guard by true or false
must fail its designated assertion. Keep the prior regression and
adverse-learning replays.

Screen on the standard uninstrumented six-second read-only PG workload
with F/F repeats and EEVDF bookends. Use two separate x86-64 4-of-8
guest allocations and two allocations each of native x86-64 and ARM64.
Record throughput, CPU per transaction, latency tails and the repeated
F noise. Check both binary identities and equal/mixed service with
1–8 allowed guest CPUs. A screening lead needs both guest medians
in the same favorable direction, at least nine faster pairs per
guest, and a pooled change above the absolute F/F controls without
worse median CPU or latency tails. Independently confirm a lead in
30-second windows before considering adoption.
