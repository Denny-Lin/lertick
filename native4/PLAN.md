# F versus EEVDF on four hosted CPUs

Run directly on two standard Ubuntu x64 GitHub runners. Both PostgreSQL
and pgbench can use all four runner vCPUs. Check the online and possible
CPU lists, the runner and server affinity, and any applicable CPU quota.
Use the same native kernel for F and EEVDF within each runner allocation.
EEVDF runs with sched_ext disabled. F uses the unchanged default mode
from the pinned source and verifies its loaded executable in each window.

Use read-only PG18 at scale 10, with 16 clients and four client threads.
Each runner measures twelve adjacent F/EEVDF pairs, six in each order.
The runs also include three F/F and three EEVDF/EEVDF pairs. Each window
warms up for two seconds and measures for 30 seconds. Archive the original
pgbench summaries, sampled transaction logs, scheduler receipts and build
identity. Summaries must agree with the raw latency logs.

For each metric, record the median paired F/EEVDF log ratio and convert
it to a percent change. A win on an allocation requires at least ten
strictly better pairs and a median beyond the largest absolute same-arm
log ratio. Report throughput, p99 and p99.9 separately. Claim a winner
across allocations only when both agree. The measured scope is a hosted
four-vCPU runner and the stated PostgreSQL workload.
