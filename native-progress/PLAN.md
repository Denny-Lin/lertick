# Full-mask progress reads without an iterator on small machines

[Previous windows](https://github.com/Denny-Lin/lertick/actions/runs/53319757552)
with clean F recorded 1.641 to 1.891 system-wide requests for list
progress per transaction. Both single and paired list reads count. Measure whether saving the numeric iterator on full-mask
reads can improve TPS and both tails. The earlier sparse-membership
experiment applied to restricted lists only.

Keep all original decisions, including learning. With at most eight
CPU IDs, when the list includes every CPU, use a bounded loop with
an unroll request. Read the original maps, H and Z afresh in CPU ID
order. No cached summary. Keep the generic path for larger systems
and for affinity lists. No topology or CPU limit is added.

Replay the same dispatch, charge, continuous wrong prediction, exact
queue winner, route, and membership checks on both sources. Require
matching outputs. Add an oracle with 3,428 checks of list progress,
including wrap, CPU ID counts through 1,024, missing state, and the
order of CPU lookups. Force five faults independently and require
each to stop at its own check. The replay uses helper stand-ins and
cannot measure runtime or actual compiler unrolling.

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
