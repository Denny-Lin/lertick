# Ordinary dispatch timings on four GitHub runner vCPUs

Use two separate Linux runners with CPU IDs 0–3 and at least four CPUs of
cgroup capacity. Run PostgreSQL 18 select-only, scale 10, 16 clients and
four threads. Each runner alternates which of clean F and the timing copy
goes first in six pairs of 20-second windows. Keep raw pgbench samples,
counter snapshots, CPU model, kernel and loader identity. Use the clean
arm to quantify probe overhead and check that scan/queue pressure is
comparable. No second VM and no production build changes.

- The ordinary first three attempts time the lookup portion of
  `earliest_allowed` by returned outcome: no task, head obtained, or
  queue count error. For a returned head, a separate interval times DSQ
  membership, head/key and CPU eligibility checks plus the runnable-age
  read if reached. The fourth attempt keeps its existing behavior and is
  counted in the outer scan timer. Count-first skips outside
  `earliest_allowed` are outside this split.
- In `move_found`, the inner timer surrounds the actual kernel move call.
  On success, take the CPU before and after the call. A task that started
  on this CPU and remains here is source-local. A task that started
  elsewhere and is on this CPU on return is source-remote. Any true
  return with a different resulting CPU gets a separate bucket. Invalid
  iterator sequences/dequeue races already fail the v7.0 kernel move.
  This split uses observed CPU endpoints. The kernel compares the source
  run queue with the executing run queue for locking and with the target
  run queue for migration. A post-return CPU observation can race after
  a run queue unlocks. A false return from the BPF function can also
  occur before reaching the kernel call.
- Each stage samples elapsed time with probability 1/64. Low-volume
  buckets retain counts and report unavailable timing if fewer than
  100 observations. Categories are nested inside the outer timers.
  Instrumentation can slow down the workload and widen races. Do not
  subtract totals to estimate the clean cost. These timings do not
  measure the source run-queue lock separately or establish a causal
  contribution to individual transaction tails.

An optimization test must use clean binaries, paired F/F controls and
identical workloads. Advance only with a repeatable throughput and tail
improvement and no changes to who is eligible, key and tie order,
retries, raw-key move bounds, or charging rules.
