# F on four native GitHub vCPUs

Two independent x86 Linux runners, each with exactly four online and available
vCPUs and cgroup CPU capacity of at least four. PostgreSQL 18, scale 10,
select-only, 16 clients and four client threads. Four blocks per runner. Each
block runs clean F, clean EEVDF, observed F and observed EEVDF for 20 seconds each
in a balanced order. Keep pgbench output, raw sampled latencies, host metadata
and loader receipts. The clean arms measure the throughput and tail effect of
probing. Use the separate longer, clean native-four run for the primary
performance comparison.

Both observed arms sample elapsed time inside the host kernel's
`try_to_wake_up`. `ttwu_do_activate` and `pick_next_task` are optional and
reported only if attached and exercised. The caller may switch tasks before
return, so such samples are discarded and counted separately. The timings
include the whole runner (PostgreSQL plus background activity), are normalized
per completed transaction, and may include interrupt or host preemption time.
Asynchronous wake activation can occur after the wake call returns. The common
kernel intervals can overlap each other and the scheduler intervals below.

The observed F binary adds sampling around `earliest_queue` (regular/final
attempt) and `move_found` (success/failure). Each interval includes its
callee work, including iterator and lock costs. A failed move is any false
return from that function. It includes rejections before reaching the kernel
move operation as well as unsuccessful kernel moves. Timings for these two
functions cover distinct calls within F dispatch. They do not measure the total
dispatch callback, and there is no EEVDF analogue for the two intervals.
Elapsed time per transaction estimates work on its own arm. It cannot be
subtracted from the clean throughput gap to predict a speedup.

No policy changes. Compare approaches only after validating the probes and
checking whether the same stage dominates both runners.
