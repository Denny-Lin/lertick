# Separate instruction count and cycle cost on pinned PostgreSQL

F spends more system CPU per transaction than EEVDF. The direct clocks
locate much of the difference in picking tasks and activating wakeups.
The software samples cannot count interrupted instructions. Measure
hardware instructions and cycles to distinguish a higher instruction
count from a change in average cycles per instruction. The generic cache
events are omitted because the preceding capability probe produced no
usable counts for them.

Use four independent hosted x86 allocations. Each uses the same pinned
Linux 7.0 diagnostic image of run 53019316359 with eight guest vCPUs.
Only CPUs 0–3 run PostgreSQL 18, scale 10, 16 clients and four client
threads. F is unchanged and EEVDF runs with sched_ext disabled.
An in-guest preflight must open one group of user/kernel cycles and
instructions per workload CPU and obtain four valid counts on every
CPU. If that fails, archive the raw evidence before running PostgreSQL.
The probe and workload use the same executable and counter settings.

On usable allocations run four 30-second adjacent F/EEVDF timing pairs
with hardware counters off and four with hardware and trace counts on.
The two orders swap which phase and policy go first. For a counter
window, require every group to run at least 99.5% of its enabled time,
with at least 98% coverage of the measured counter bracket. Validate
the workload, CPU accounting and source receipts. Preserve the whole
guest's CPU and latency comparisons. For
hardware attribution, use only complete pairs with usable hardware
windows on both sides. Report by runner model, count type and kernel
or user filter; hardware counters cover all activity on those four
CPUs. Counter availability and instruction cost are diagnostic results.
Evaluate any scheduler change in separate clean paired experiments.
