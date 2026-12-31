# Successful transfers dominate aggregate move time

In each GitHub allocation, a rejected remote move took more time
per call than a successful remote move. Successful transfers ran
more often and contributed more time in total on both allocations.

The two four-vCPU x86-64 runners booted eight-vCPU Linux v7.0 guests,
each with PG18 read-only pinned to CPUs 0–3. The same unmodified F
binary ran in both guests. Each job completed four F/EEVDF pairs
with the observer enabled and four with it off, for 32 windows.
[GitHub run](https://github.com/Denny-Lin/lertick/actions/runs/52945010784),
[method](PLAN.md).

| F outcome | Calls across eight observed F windows | Runner 1 µs/tx | Runner 2 µs/tx | Runner 1 µs/call | Runner 2 µs/call |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rejected after entering the remote source-lock route | 5,354,022 | 0.325 | 0.709 | 1.776 | 1.902 |
| Successful remote transfer | 16,612,631 | 0.945 | 1.169 | 1.208 | 1.455 |
| Successful local move | 10,630,963 | 0.111 | 0.174 | 0.236 | 0.310 |
| Inclusive kfunc | 32,597,616 | 1.423 | 2.109 | — | — |

Times are medians of per-window estimates after subtracting visible
guest steal and empty-clock calibration. On the remote-source route,
24.37% of calls were rejected across both allocations. The rejection
route represented 23.09% and 33.60% of the inclusive time in the two
runner medians, calculated from ratios within each window. The other
six outcome categories recorded zero calls. EEVDF recorded no move
kfunc calls.

The route partitions matched all seven raw inclusive count or clock
fields on every CPU and in every observed window. Remote success
counts also matched the nested transfer helper on every emitter.
There were 253,320 accepted and eight rejected samples across the
nonempty route counters. Minimum timing coverage was 99.9954%.
Estimates weight the outcome samples separately, so the normalized
estimates need not add exactly to the independently timed inclusive
estimate.

## Lock-path interpretation

Rejected calls here selected a foreign source runqueue lock and failed
the validation before transfer. The timing includes the attempted
source lock, the DSQ lock and checks, and reacquiring the dispatch
runqueue lock. A remote lock route does not show whether that lock
was contended on a particular call.

The successful remote transfer bracket includes the nested helper.
That helper begins after obtaining the source lock and passing the
checks, and includes changing the task's CPU and obtaining the
destination runqueue lock. Its medians were 0.708 and 0.885 µs/tx.
The time outside this helper still includes work beyond the source
lock acquire. The outcome times do not price waiting for a lock alone.
[Lock and validation sequence](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/kernel/sched/ext.c#L6101-L6187).

Measure whether existing wakeup moves can be avoided before changing
dispatch selection. Keep the winning task, iterator cutoff and
eligibility checks. A smaller independent dispatch trial can compare
queue ID encodings that resolve to the same destination and keep the
same move and ranking. That trial can affect destination lookup cost
on successful moves, while the source lock and validation still run.

[Per-window outcome data](windows.tsv),
[runner 1](https://github.com/Denny-Lin/lertick/actions/runs/52945010784/job/163926233488),
[runner 2](https://github.com/Denny-Lin/lertick/actions/runs/52945010784/job/163926233320).
