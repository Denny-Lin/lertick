# Locate F cost outside the inclusive move call

The wake and move paths previously explained only part of F's system
CPU difference under read-only PostgreSQL. Measure the actual callbacks
and deferred kick work before choosing another scan or queue change.
Both arms use the same disposable v7.0 diagnostic kernel, the same
4-of-8 vCPU PostgreSQL mask and the previous paired window order.
The two Github runner allocations alternate observed and unobserved
phases and use unchanged F and EEVDF.

Bracket the sched_ext invocation of wakeup enqueue, other enqueue,
dispatch, running and stopping, including kernel callback bookkeeping.
Time the deferred kick handler on the sending CPU after its early
validity check. The handler can coalesce requests. Its time includes
target runqueue acquisition and excludes delay before delivery and
execution on the target. Dispatch includes the movement kfunc. A
difference between the two estimates is approximate since they use
separate samples, and the remainder includes work besides scanning.
Keep wake selection separate and avoid adding nested intervals.
Keep observer-off measurements and the previous ordinary-kernel
workloads as independent CPU-cost evidence.

The collector weights by calls on each emitting CPU. The clock reports
elapsed time minus visible guest steal and an empty-clock calibration.
Check continuous snapshots, positive F invocations in all six scopes,
and absence of these callbacks on EEVDF. Corroborate the combined
enqueue callback counts with F's independent BPF enqueue stat. Mark
scopes with fewer than 30 samples, low coverage or unsafe clocks
unavailable. The intervals cannot account for the entire system CPU
difference or be charged exclusively to PostgreSQL. Clock sampling adds
some cost and can alter contention; the implementation leaves the
original scheduling decisions, rq locking and diagnostics off path
unchanged in F's normal build.

After both runners, prioritize the most expensive repeatable component.
If dispatch outside the move dominates, verify a proposed shortcut's
head ordering under concurrent arrivals before benchmarking. If enqueue
or deferred work is material, look for redundant operations that keep
CPU eligibility, idle notification, sort keys and accounting intact.
