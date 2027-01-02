# Lend a turn only on an exact tie

In [the scan study](https://github.com/Denny-Lin/lertick/actions/runs/53314777447)
exact ties including the local winner preceded 77% and 59% of successful
preferred moves. Most losses came after strictly earlier remote keys.
Do not bypass any earlier key to avoid a retry.

Keep all four preferred queues. Within the all-CPU list only, if the
local head would win a tie on both raw key and runnable jiffy, allow the
neighbor with ID cpu XOR 1 to take that tie when its observed queue
contains at least two more tasks. The pair relation limits how many
local winners can volunteer for one neighbor. It implies no hardware
topology. No CPU is excluded from an existing scan. Counts can change,
but have no effect on priority keys, ages, shifts, eligibility or charges.
Another DSQ and the running task still compete as before. Extra reads
and more remote moves may cost more than any improvement in the tails.

Run the original checks, including 90 long wake sequences. In 30 of
these the learner makes 4,102 wrong predictions per sequence.
Check all 3,600 combinations of local and remote depths, relative keys,
relative ages, unrelated depth and CPU. Require the 120 expected changes
and six faulty variants to fail at their respective checks. Also check
a missed read on the last try, an actual move in the replay, one task
per queue through 16 IDs, and 12 tasks over 4,200 slices, equal and mixed
weights in both dispatch orders. Require normalized minimum/maximum of
at least 95% and no more than three percentage points below F. Cap
consecutive missed slices at 32 and at four above F. Kernel behavior
and clocks are stand-ins.

On two GitHub allocations with four online vCPUs and no nested guest,
check equal and mixed nice shares at widths 1 through 4 before measuring.
For every trial group require min/max normalized CPU time at least 95%
and within three points below F or better. The worst service gap must
be at most 150 ms and at most twice F plus 25 ms.

Compare default F with this one change on Linux 7.0 x86-64. PostgreSQL
18 select only, scale 10, 16 clients, four threads, 20 seconds per
window and 10% sampling. Use eight balanced pairs and four F/F pairs
per host. On each host require higher TPS and lower p99 and p99.9,
each winning at least seven pairs with median signed log gain above
the largest absolute F/F log difference. Report CPU cost and rescans
separately. EEVDF bookends give context only. Stop on a missed gate.
A pass would still need matched-rate tail tests and broader fairness
checks before adoption.
