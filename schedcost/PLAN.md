# Locate the read-only PostgreSQL CPU cost gap

In the previous four-of-eight guest measurement, F used 98.82–101.18
busy CPU µs per transaction and EEVDF used 78.86–83.55. F used
36.17–37.61 system CPU µs per transaction against 21.95–24.21 for EEVDF.
The earlier light programming timers measured parts of F's path in
separate windows. They do not account for the entire system-time gap.
[Previous window data](../bench/measurements.tsv)

Use unchanged F source at `d57432d` with its normal default decisions
and verbose startup log. Use the same guest kernel with sched_ext
disabled for EEVDF. Both arms run PostgreSQL 18 read-only, scale 10,
16 clients, four client threads and the same server on CPUs 0–3 of an
eight-vCPU KVM guest backed by a four-vCPU GitHub runner. Launch the
server and client in a cgroup with no enabled CPU controller to collect
their charged CPU time. The workload wrapper enters the cgroup before
starting the pinned command and the server's mask and membership are
checked. The scheduler loader and counter wrapper stay outside it.

Use two fresh runner allocations. Each completes two phases, with four
adjacent F/EEVDF pairs per phase. Each pair has the same two-second
warm-up and 30-second measured workload for each arm, with 10% latency
sampling. Reverse phase order and each phase's arm order between
replicas. Only the counted phase enables per-CPU counting tracepoints.
Keep clean throughput, CPU/transaction and p99/p99.9 authoritative.
Compare each arm across phases as a check on probe disturbance, with
phase drift also possible.

Primary metrics are whole-guest system CPU µs per completed transaction
and cgroup system CPU µs per completed transaction. Report guest-wide
busy CPU and steal separately. The cgroup value tracks charged
CPU time. Kernel work on other tasks can be outside that cgroup. In
counted windows record each of the following rates per completed
transaction, over all eight CPUs and over CPUs 0–3:

- `sched_waking` is emitted during wakeup in the waker's context.
- `sched_wakeup` is emitted when a task is made runnable. Do not sum it
  with `sched_waking`. Record `sched_wakeup_new` separately.
- `sched_switch` counts changes of the running task. The number of
  scheduler entries can be higher. Check the sum of the eight counters
  against the bracketing global `ctxt` values, with eight events of
  tolerance for increments and trace emissions straddling a snapshot.
- `sched_migrate_task` counts trace emissions when the kernel calls
  the CPU-setting path. A trace emission can retain the same CPU.

These are counts on the CPUs where the events fire. The PG accounts
stay distinct from the guest-wide event rates. Events and aggregate
CPU clocks do not give scheduler-function durations. A system CPU gap
with similar rates calls for kernel CPU sampling in separate windows.
A clear rate change calls for identifying the origin of those extra
events before proposing a policy change.

## Split the migration event

The first complete run measured about 1.69 migration trace emissions
per transaction on F and about 0.00003 on EEVDF. Count emissions whose
origin and destination CPU differ separately from same-CPU emissions.
Add the two filters as siblings of the unfiltered migration event in
the same per-CPU perf group. Enable and disable the group as a unit.
Require both buckets to reconcile with its unfiltered total within
eight events per emitter CPU. The filters enumerate all eight online
origin CPU IDs. Archive the signed and absolute totals of the
residuals, and the largest absolute per-CPU residual. The tolerance
permits a total absolute difference of up to 64 per window, which can
matter for the rare EEVDF migration events.

Repeat the same two-runner workload and clean/filtered pairing. If
cross-CPU changes dominate, that establishes a consistent placement
difference in this workload. The comparison does not price the
migrations or assign them to a specific call site.

## Evidence

Keep raw serial output, every before and after counter, per-CPU perf
enabled/running times, exact executable, kernel and kernel-config
hashes, and a parsed window table. Require the monotonic time enclosing
the CPU snapshots to agree with completed transactions divided by
reported TPS within 25 ms below to 1.5 seconds above. This allows
rounding and process startup or teardown. The counted interval must
be within that envelope and cover the reported PG work to within 25 ms.
Reject wrong duration,
load identity, failed transactions,
missing or duplicate counters, counter reversal, less than 99.5% time
running, schedule-count disagreement or incomplete teardown. Report F/E
effect sizes as paired medians, with runner-level direction, steal and
any differences in probe cost alongside them. This is diagnostic
work. A later scheduler change needs a separate paired performance
comparison and the existing fairness regression checks.

[Linux tracepoint definitions](https://github.com/torvalds/linux/blob/v7.0/include/trace/events/sched.h),
[perf event ABI](https://man7.org/linux/man-pages/man2/perf_event_open.2.html),
[cgroup CPU counters](https://docs.kernel.org/admin-guide/cgroup-v2.html).
