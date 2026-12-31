# Follow a PostgreSQL activation to its first switch-in

F made 0.882 wakeup CPU changes and 0.775 dispatch CPU changes per
transaction in the previous experiment. Both could happen to one task
before it runs. The measured opportunity is the fraction of sampled
wakeups and of wake-changing wakeups that lead to precisely one
subsequent remote dispatch move before the first switch-in.
[Previous measurement](../schedorigin/RESULTS.md).

Two hosted x86-64 allocations repeat the PG18 select-only workload
with 16 clients, four client threads, and CPUs 0–3 of an eight-vCPU
guest. F and EEVDF run adjacent pairs of 30-second windows on the same
diagnostic kernel. The kernel patch goes into a disposable checkout.

Start at the existing-task TTWU selector on v7.0 after the task has
left its old CPU. Record its actual original runqueue CPU, then open
the activation after the assignment and before ttwu_queue() can make
the task runnable. Check that the affected task belongs to the PG leaf
cgroup at the wake and at its first switch-in.
The cgroup is identified by its kernfs inode ID. Self-wake, fork,
already-runnable, and early wake-list paths are outside the denominator.

Each emitter samples independently, on the first eligible wake and
then once per 127 or 131 calls, depending on runner. The temporary
task fields use an active-window epoch. Fork clears that tag.
No PID or task addresses are exported. Carry the activation through
subsequent changed set_task_cpu() calls and track the sched_ext remote
transfer helper under its source runqueue lock. Close it once, at the
first committed switch-in, under the destination runqueue lock.
This measures placement through switch-in.

Classify as no move, wake-only, dispatch-only, one dispatch move after
wake returning to the old CPU, one dispatch move after wake to a third
CPU, multiple dispatch moves, other assignments/cohort changes, or a
broken chain. Count open-at-cut and replaced records separately. The
reader checks epoch and cgroup, selector counts per emitter, sampling
cadence and completed vs sampled counts. A broken chain invalidates
the window. Publish coverage and the double-move fraction for all
sampled activations and for the wake-changing group independently.
Suppress either fraction when fewer than 99% of its starts can be
classified. The smaller group also needs 100 sampled starts. Both
runner schedules and probe-off windows are retained. Timing inside
the move call by lock and outcome is a separate kernel experiment.

Use these counts to decide whether retaining the previous runqueue CPU
is worth a paired test. Retaining a legal previous CPU may consolidate
two assignments, but may change wake placement and later dispatch
behavior. New policy trials require ordinary enqueue and same-list
ranking/accounting, eligibility and locked rechecks, then paired
uninstrumented throughput, CPU and p99/p99.9 evidence and 1–8 vCPU
service and ordering checks. The diagnostic experiment changes
no Lertick source or scheduling policy.
