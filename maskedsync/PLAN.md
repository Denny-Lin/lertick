# Keep Linux idle selection for stable partial masks

On Linux v7.0 the synchronous wake branch can select an allowed waker
based on any idle CPU in its idle mask, including a CPU outside the
wakee's affinity. With PostgreSQL pinned to 0–3 in an eight-vCPU guest,
CPUs outside the workload mask can keep that condition true. Keeping
the old CPU on all eligible wakes can instead leave genuinely idle
allowed CPUs to the later dispatch. Test asking Linux to use the
ordinary idle search for the affected subset.

From F, clear only the default selector's sync hint for a synchronous
regular wake of an existing task already represented by an exact live
partial list, when the waker is allowed and differs from the task's
current runqueue CPU. The kernel keeps final selection and affinity
validation, the original wake flags and the existing placement for
full-mask, fresh, fork and unregistered tasks. Clearing this hint also
omits the synchronous check of the previous idle CPU before SMT
preference. It is a selection change and can move work to a different
allowed CPU. All tasks still go through the original enqueue, list key,
dispatch and accounting. The partial list has one shared DSQ.

Test selector flags, same-list rank and accounting in the extracted
source, and test the unchanged full-mask fixed and learned paths.
The selector stub returns the supplied previous CPU. Supply two legal
wakeup placements directly when testing enqueue and dispatch. Check
each fault's exact failure and exercise equal and mixed nice weights
on 1–8 allowed vCPUs in both guests. This does not simulate the kernel's
idle selection or prove a bound on wait time.

Use the existing host-matched six-second PostgreSQL screen with two
eight-vCPU guest allocations and two native allocations per
architecture. Keep F/F and EEVDF controls and check the loader hash.
The candidate qualifies for 30-second confirmation only if both guest
medians improve, at least ten of twelve pairs are faster on each,
the pooled median is at least 3% and beyond the largest F/F change,
and CPU/transaction, p99, p99.9 and service show no regression needing
investigation. Report 2-of-4 and 4-of-4 native separately; the latter
has no eligible pinned PostgreSQL tasks. If the screen is positive,
use the kernel observer to confirm the wake and dispatch movement
effects before any proposal to change F.
