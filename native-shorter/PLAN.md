# Compare two preferred queues after an idle miss

A wakee's existing CPU can already have a longer preferred queue.
Try that CPU only when it is eligible, online and its preferred DSQ
looks strictly shorter than the one handling the wake. Do this only
on a failed idle search, under the same wake eligibility as F. The
counts are hints and can race. They never restrict dispatch. No fixed
pressure threshold, no task identity, no changes to votes, charging,
keys, scan order, retries, eligibility or slices. Queue membership can
affect the winner of a tie and concurrent scan outcomes.

Run only if at least two complete four-CPU diagnostic allocations show
that remote preferred move failures account for more than half of
failed attempts for both instrumented policies, pooling the four
windows of each policy per host. Divide remote preferred reasons
1–4 by all reasons 0–4 on all queues, including fourth losses.
This identifies a cost to target. It cannot establish the cause.
The hypothesis is that avoiding an already busy destination reduces
rescans, increases throughput and shortens latency versus unchanged F.

On two new four-vCPU Linux 7.0 runners, run both sources through the
old replay, including wrong predictions. Force all searches to miss
with actual counts and again with synthetic pressure at selection only.
Check real replay queue membership, eligibility, handling of negative
counts, key and service separately. Four mutants must fail at their own
checks. Use the established 1–4 allowed CPU equal and mixed nice service
screens. All four CPUs stay online, with no nested guest.

On each runner compare default F with the trial, both using learned
placement. PG 18 select only, scale 10, 16 clients and four threads.
Use 8 clean 20-second pairs and 4 clean F/F controls per runner, 10%
transaction sampling. Require TPS up, p99 and p99.9 down on each runner,
each with at least 7 wins and median signed log gain beyond the largest
absolute F/F log difference. Report rescans and CPU time per transaction.
Two untraced EEVDF windows bracket the run as context, using separate
fresh clusters. They are not scored. No other run on a missed gate.
Even a pass needs equal-rate tests before adoption.
