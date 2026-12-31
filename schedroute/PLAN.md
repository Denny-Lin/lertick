# Costs of successful and rejected move paths

The [first comparison](../schedorigin/RESULTS.md) measured the inclusive
move call and its nested successful remote transfer helper. This run
tests whether the longer part of the move interval primarily comes
from attempts that take the remote source lock but fail validation.

Repeat the previous PG18 read-only plan on two x86-64 GitHub runner
allocations with 4-of-8 guest vCPUs. Use F and EEVDF with the same
kernel per job, four paired observation-off windows and four paired
observed windows per job. The independent changed-CPU counter and
existing observer are retained.

Record the actual source runqueue selected for locking, using the
variables already used by scx_dsq_move(). During dispatch this is either
the already-held local runqueue lock or an attempt to acquire the
saved remote runqueue lock. This classification survives validation
failure. A post-lock failure can reflect a stale source, a changed DSQ,
its iterator sequence cutoff or a task held by another dispatch.
Returns before this choice and calls outside dispatch get their own
buckets. The out-of-dispatch buckets cover IRQ-disabled calls; unsafe
contexts invalidate the window. F always requests the dispatch CPU's
local DSQ. An actual cross-CPU transfer on that path needs a remote
source runqueue. A remote source can also produce success without a CPU
change, such as a fallback DSQ. Transfer identity is checked against
the nested helper, which carries the enclosing call's entry sampling
setting through user-space toggles at either edge.

Time from entry to return of the same inclusive dsq_move kfunc used by
F. Use its existing timestamp bracket, count exact route and outcome
for each call, and partition its sampled raw times. Retain each
outcome's exact invocations and accepted/rejected clocks. Weight and
calibrate on each emitting CPU. Require at least 30 accepted samples,
at least 99 percent call coverage and at most 2 percent rejected samples
for the estimate of a nonempty outcome. Calls with too few timing
samples remain in the counts. The nine buckets must add to the
independent inclusive counts and sampled clocks. Verify the successful
transfer count per emitter against the nested remote helper. Report
the helper apart from the inclusive costs. Separately reweighted
outcome estimates need not add to the independently estimated
inclusive time. The estimate subtracts visible guest steal and empty
clock brackets. It retains the route bookkeeping and other work in
the caller besides lock waiting.

Compare the timing across the two allocations and against the previous
lock traces. Keep the winner, affinity and iterator rechecks intact
in any follow-up. The diagnostic patch lives only in a disposable
Linux checkout. F is identical throughout.
