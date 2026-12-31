# Wakeup placement and dispatch moves on F

Wakeup placement made 53.29% of the CPU assignment changes on F.
Dispatch made 46.71%. The full dispatch move call took 1.67–2.20 times
the calibrated time per transaction of the two measured wakeup
intervals combined across the eight counted F windows.

The two four-vCPU x86-64 GitHub runners each booted an eight-vCPU KVM
guest with a diagnostic Linux 7.0.0 kernel. PostgreSQL 18 ran read-only
at scale 10, with 16 clients and four threads, pinned to CPUs 0–3.
Each job ran four 30-second F/EEVDF pairs with observation enabled and
four with observation disabled. All 32 windows completed. Both jobs
built F source d57432d and loaded the same 592285a8669a binary. EEVDF
ran with sched_ext disabled.
[Experiment](https://github.com/Denny-Lin/lertick/actions/runs/52932466951),
[measurement plan](PLAN.md).

## CPU assignment changes

Rates are medians of per-window rates. The last row totals the eight
counted F windows.

| Arm and runner | Wakeup changes/tx | Dispatch changes/tx | All changes/tx |
| --- | ---: | ---: | ---: |
| F, runner 1 | 0.87431 | 0.75076 | 1.62507 |
| F, runner 2 | 0.88883 | 0.79828 | 1.68673 |
| F, pooled | 0.88154 | 0.77524 | 1.65775 |
| EEVDF, pooled | 0.00003136 | 0 | 0.00003224 |
| F, total events | 15,113,923 | 13,246,379 | 28,360,401 |

The independent changed-CPU tracepoint counted 99 more changes than
the instrumented paths on F, 1–43 per window. The difference can
include other callers and the tracepoint's wider window. EEVDF recorded
791 changes, including 749 during wakeup placement. All observed F
dispatch changes came from the move kfunc's remote transfer call site.
The other two remote transfer sites recorded zero calls. These are
guest-wide changes to a task's CPU assignment. Actual execution and
which tasks moved on both paths require a per-task trace.
[Wakeup source](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/kernel/sched/core.c#L4230-L4242),
[remote helper source](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/kernel/sched/ext.c#L1688-L1709).

## Estimated active time by path

Values are medians of calibrated microseconds per completed
transaction. Wakeup total adds the two intervals within each window
before taking the median. The selector includes calls that keep the
task's CPU. The changed-CPU step covers migration bookkeeping and
set_task_cpu().

| Arm and runner | Wake selector | Changed-CPU wakeup step | Wakeup total | Dispatch move call | Remote helper within move call |
| --- | ---: | ---: | ---: | ---: | ---: |
| F, runner 1 | 0.441 | 0.279 | 0.722 | 1.256 | 0.578 |
| F, runner 2 | 0.565 | 0.395 | 0.958 | 2.047 | 0.850 |
| F, pooled | 0.498 | 0.333 | 0.828 | 1.652 | 0.715 |
| EEVDF, pooled | 0.108 | 0.000031 | 0.108 | 0 | 0 |

F made 1.862 move-kfunc calls per transaction. This interval includes
rejected calls, local moves and remote moves. The last column is
already included in the move call. It times the successful remote
transfer helper after the caller has taken the source runqueue lock
and passed its checks. Earlier lock wait, other work in successful
moves, local moves and rejected calls can contribute to the gap
between these two columns. BPF queue scanning happens before the call.

The estimators weight guest monotonic time less visible KVM steal and
empty-bracket calibration by call counts per emitting CPU. Every
nonempty path in every counted window had over 99.99% call coverage.
There were 773,708 accepted samples, 32 rejected samples, and no
unsafe or escaped samples. The totals include nested samples. Lock
spinning, remaining observer overhead and VM delays that escape guest
steal accounting can remain in the estimates.

With observation disabled, F used 8.01 more guest system µs/tx and
8.14 more PG cgroup system µs/tx than EEVDF. Throughput was 24.09%
lower. The directions held in all eight unobserved pairs. In the
counted pairs the median F–EEVDF difference across the measured wake
and inclusive move intervals was 2.37 µs/tx. These estimates cover
specific paths and cannot account for the whole system CPU gap or the
effect of a policy change.
[Previous stock-kernel comparison](../schedcost/RESULTS.md).

## What to change first

On each sampled PostgreSQL activation, record the original runqueue
CPU, the wakeup assignment, and first dispatch and execution. Split
move calls by local/remote and accepted/rejected. The sequence shows
which tasks move twice before running. The outcome split measures
the cost of rejected remote calls.

If double moves are common, test keeping the original runqueue CPU
as the wakeup hint for eligible movable tasks on a registered multi-CPU
affinity list. Require this CPU to be allowed, online and usable.
Keep the normal enqueue and idle kick, DSQ and rank calculation,
dispatch comparison, locked move rechecks and CPU accounting.
Fork, migration-disabled tasks, changed or unavailable CPUs/lists
and other fallback cases keep the existing rules. For a task that
stays on the same list, the queue and key calculation can stay the
same while timing and the CPU that dispatches it can change.
[F selection and enqueue](https://github.com/Denny-Lin/lertick/blob/9b504ab4d495f68e1fb629245d2cb4c027c09e9a/src/bpf/main.bpf.c#L899-L1088).

The four-CPU PostgreSQL mask uses the kernel's default wakeup selector.
F's learned selector applies to tasks allowed on all possible CPUs.
All 16 F windows recorded zero idle-first decisions. If most dispatch
transfers are required, target the expensive move subpath while
preserving the selected task and locked rechecks. Picking a later
local task or skipping a contended queue would change ordering.
Earlier stable-head and scan trials fell within repeat variation.
[Previous move and lock experiments](../rqwait/RESULTS.md).

Require any candidate to repeat the CPU or throughput gain beyond
same-version variation with the probes off. Compare both paths
together and check the latency tail. Recheck ordering, affinity and
charging in replay, and equal- and mixed-weight service across
1–8 allowed CPUs. Include sustained unfavorable wakeup placement and
affinity-change cases. This experiment added only observation to the
diagnostic kernel. F remains the baseline.

[All 32 windows](windows.tsv), [16 observed windows](path-times.tsv),
[runner 1 raw logs](https://github.com/Denny-Lin/lertick/actions/runs/52932466951/job/163883904094),
[runner 2 raw logs](https://github.com/Denny-Lin/lertick/actions/runs/52932466951/job/163883903980).
