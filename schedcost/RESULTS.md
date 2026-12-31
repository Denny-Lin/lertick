# System CPU and placement cost on read-only PostgreSQL

F (`d57432d`) ran with its default placement and verbose logging.
EEVDF ran with sched_ext disabled. Both used PostgreSQL 18, scale 10,
16 clients, four client threads and CPUs 0–3 of a Linux 7.0.0-56
eight-vCPU guest on a four-vCPU GitHub runner. The server and client
ran in the same accounting-only cgroup. Each replica had four clean
and four counted F/EEVDF pairs. All 32 windows completed.
F's learned wakeup choice requires a task eligible on all possible CPUs.
The PostgreSQL affinity here excludes four CPUs. The recorded idle-first
decision count was zero in all original F windows.
[First complete run](https://github.com/Denny-Lin/lertick/actions/runs/52909357060)

## The clean CPU cost gap repeats

Deltas below are paired medians of F minus EEVDF. Throughput is the
median log ratio converted to a percent. CPU columns are µs per
completed transaction, and the last column is switches per transaction
from the guest's global `ctxt` counter.

| Runner | F/E TPS | Guest busy CPU | Guest system CPU | PG cgroup system CPU | Global switches |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | -27.55% | +13.87 | +8.02 | +8.14 | +0.273 |
| 2 | -13.92% | +8.61 | +6.61 | +6.78 | -0.081 |
| Pooled | -21.23% | +11.25 | +7.18 | +7.33 | +0.097 |

F throughput was lower in all eight clean pairs. Whole-guest system
CPU per transaction and system time charged to the PostgreSQL
cgroup were higher in all eight. They are separate accounting views.
The comparisons identify a workload-level cost without assigning it
to a particular kernel function.

The direction of the switch difference depends on the runner. On
counted windows the first runner had +25.73% waking events and +16.06%
switches per transaction on F. The second had -4.29% waking events and
-10.85% switches. Each runner agreed with its own directions in all
four counted pairs. The system CPU gap stayed positive in both.
All eight counted pairs again had lower throughput on F. Comparing
phase medians within an arm mixes probe overhead and phase drift.

## The consistent event difference is migration

Across the original 16 counted windows, F recorded a median of 1.694
`sched_migrate_task` trace emissions per transaction. EEVDF recorded
0.000033. About 99.9995% of the F events fired on the four pinned CPUs.
This kernel emits that trace before it checks whether the old CPU and
destination differ. The original event counted both branches.
[Linux v7.0 set_task_cpu](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/kernel/sched/core.c#L3283-L3292)

## The repeated events change the task's CPU assignment

Two new allocations ran the same workload with separate same-CPU and
changed-CPU filters in the counted windows. Both filter counts reconciled
exactly with the unfiltered count on every emitter CPU and in every
window. Both arms recorded zero same-CPU events in all 16 counted
windows. The figures below are medians of per-window rates.

| Runner | F changed CPU/tx | EEVDF changed CPU/tx |
| --- | ---: | ---: |
| 1 | 1.71816 | 0.00006570 |
| 2 | 1.66476 | 0.00002832 |
| Pooled | 1.68941 | 0.00004722 |

Each F window recorded 1.97–5.42 million changed-CPU events. Each EEVDF
window recorded 79–146. The counters observe a change of the task's CPU
assignment. They do not show whether it subsequently ran on that CPU.

The second set's untraced comparisons again showed higher system CPU
in 8/8 F pairs. The pooled change was +8.33 µs/tx, and the throughput
change was -15.32%. On replica 1, F had +10.53% guest-wide switches per
transaction in clean windows, and replica 2 had -10.84%. The direction
of ordinary context-switch counts remains runner-dependent.
[Migration split run](https://github.com/Denny-Lin/lertick/actions/runs/52911479999)

The result establishes a CPU placement difference for this workload.
In Linux v7.0 both wakeup CPU selection and a remote sched_ext DSQ
transfer can change the task's CPU. The event counts do not separate
these sources or measure their CPU cost. Measure the caller path before
changing a placement rule. The tested F source is unchanged.
[Wakeup path](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/kernel/sched/core.c#L4230-L4242),
[remote DSQ path](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/kernel/sched/ext.c#L1688-L1709).

[Window data keyed by run, job and row](windows.tsv)

## Validation and first attempt

The archived serial logs, load and boot identities, durations, task
affinity, per-CPU event totals and parsed tables were checked separately.
In both complete runs every measured perf event had equal enabled and
running time. Switch counts agreed with the guest's surrounding `ctxt`
snapshots.
Every F window had unchanged sched_ext event counters between snapshots.
Latencies are the recorded p99 and p99.9 reductions from sampled
transactions.

The initial guests stopped before completing a benchmark window because
the initramfs lacked the kernel config libbpf needed to load F. The retry
packs the config from the exact kernel release and records its hash.
[Initial logs](https://github.com/Denny-Lin/lertick/actions/runs/52908832924)
