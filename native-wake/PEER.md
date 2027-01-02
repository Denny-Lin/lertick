# Where a CPU change survives the wake

The previous [wake study](https://github.com/Denny-Lin/lertick/actions/runs/53299616718)
measured three overlapping rates. The [idle miss trial](https://github.com/Denny-Lin/lertick/actions/runs/53302633272)
reduced backend migrations but increased client migrations on both hosts.
Before trying another placement rule, count disjoint routes, including
a move back to the last CPU. Check whether the current thread at waking
has changed since the preceding completed wake with known previous CPU.

Use unchanged F and EEVDF on two independent GitHub allocations, Linux
7.0 x86-64, all four hosted vCPUs, no nested VM. Follow PLAN.md's four
saturated blocks only. PostgreSQL 18 select-only, 16 clients and four
threads. No paced phase. The stored rate is a calibration receipt only.
Keep clean and observed windows separate. Reject any mismatched block.
No performance ranking or change to the product.

For each verified thread, take the previous CPU at switch-out, target
at sched_wakeup, and actual CPU at the first switch-in. Index bits are
1 for a target change, 2 for execution away from target, 4 for a net
change. The possible codes are 0 (stay), 3 (back to old), 5 (follow a
new target), 6 (leave an unchanged target), 7 (third CPU). Bit 8 marks
a target equal to the CPU at sched_waking. Check margins against the
previous counters and the 100 us ready-wait histogram boundary.

The upper two bits mark an untracked source, first identified source,
same or different source. For this classification require the current
TID and TGID in the opposite tracked group at sched_waking. Reset
history after a completed untracked wake with known CPU. A wake with no
prior switch-out is excluded from both routing and history. No inference
about socket ownership, the kernel calling select_cpu, the sync flag or
which helper caused a particular migration. Interrupts can run in an
unrelated task's context.

Consider a new locality experiment only if on each allocation at least
three of the four observed F windows show all of the following for
pgbench. At least one in five known wakes follows a changed target that
matches the CPU at sched_waking, with a changed tracked source (index 61).
This path accounts for at least half of net changes on those same
wakes, using all known net changes as denominator. At least one in ten
of the client's known waits of 100 us or more is on that path. This
is a coverage screen, not a prediction of the gain. Do not use worker
identity in a scheduling decision. A new trial must pass replay, the
1–4 CPU service checks, clean F/F controls and all three performance
gates separately. No further runs of a rejected policy.
