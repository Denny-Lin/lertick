# What changes when a wake stays on its task CPU?

Earlier clean pairs found +39.25% and −24.76% rescans per transaction
on different runners. Neither deployed binary recorded causes.
Test whether changes in the frequency of selecting a remote preferred
DSQ or the probability of losing that selection explain the difference.
New allocations cannot recover events on the two earlier machines.

Use three GitHub ubuntu-26.04 x86-64 runners directly with all four
online and possible CPUs (0–3), Linux 7.0, no nested guest. Compare
F and the byte-identical source of the previous idle-miss candidate,
both clean and with counters, in four position-balanced blocks per
host. Include untraced EEVDF bookends. Use PG 18 select-only, scale
10, 16 clients, four threads, 12-second windows after warmup.
Keep clean and measured results separate. No performance ranking.

Count each attempt by preferred DSQ owner relative to the dispatch CPU
(local, remote, other), then by result. An unsure scan, empty iterator,
later key, ineligible member or rejected move ends an attempt in loss.
The fourth loss kicks instead of rescanning. The last unsure scan may
use a synthetic CPU DSQ and counts as other. Keep successful moves,
no candidate and prev wins separate. A kernel rejection does not prove
a specific lock race. Time from just before the scan through the move
decision with a monotonic clock. Elapsed time includes interruptions.
The attempt that loses is not the subsequent scan itself.

Check the accounting against the existing rescan and exhaustion
counters per CPU with nested snapshots and one in-flight allowance.
Compare measured versus clean changes. Examine losses per 1,000
transactions, remote move volume and losses per 1,000 remote move
attempts (reasons 1–5). Report unsure scans separately. Do not infer a causal timing effect from a counter alone.
Only consider a separate clean candidate after identifying a common
mechanism. Keep the existing service, replay, F/F and joint TPS, p99
and p99.9 gates. Never change priority, eligibility or accounting.
