# Separate wake and dispatch moves under message passing

The PostgreSQL observers measured source runqueue acquisition as
the largest part of failed remote moves. Use the same v7.0 probes
and unchanged F to find out how the split looks under hackbench.
CPU bandwidth and process startup contribute differently in this
workload, so the PostgreSQL fractions need not transfer.

Run two independent four-vCPU GitHub hosts with eight guest vCPUs.
Give hackbench CPUs 0–3, a new scheduler load where applicable,
and the same 8-group warm-up before each completed 64-group,
1,000-message process-mode run. Keep the existing two orders of
clean and counted F/EEVDF windows. Hash the archived guest image,
packaged benchmark and F executable and verify the actual affinity,
loader state, exit and workload output. Save both hackbench's
reported time and the complete external clock window. Fork and
startup before hackbench starts timing remain visible in the
external window.

Report moves and calibrated timing per completed benchmark run
and per sampled call as appropriate. Reconcile CPU changes against
perf on each guest CPU, and move and observation categories against
the existing exact partitions. Keep the probe-off comparison for
throughput. The probes only characterize mechanism, and the
benchmark does not measure an individual task's waiting time.
