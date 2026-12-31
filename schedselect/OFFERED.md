# Compare wake selection at a fixed offered PostgreSQL rate

In the saturated full-affinity PostgreSQL comparison, the learning
policy found an idle CPU on fewer than 1% of idle-first attempts.
It could matter more when the server has spare capacity. Compare
the existing `learn` and `current` modes of the same F executable
with all eight guest CPUs allowed. Keep the observer disabled and
use EEVDF at both ends.

On each hosted allocation, run one 12-second unthrottled EEVDF
calibration. Use 35% of its TPS rounded down to the nearest 1,000 as
the one offered rate for that entire guest. Use it for all per-window
warm-ups and 30-second measurements. Accept measured work only if
completed transactions per declared second and reported TPS both
match the intended rate within 2%, with no failed transactions and
no transaction-skip option. Keep the exact F/F and learned/fixed
window order from the saturated comparison.

Use rates of idle attempts and successful finds to decide whether
future idle placement experiments have a meaningful opportunity.
Compare busy and system CPU per completed transaction, p99 and
p99.9, and pgbench's separately recorded schedule lag. The reported
transaction latency includes the lag. Report any repeated change in
latency or CPU against each host's F/F variation.

The experiment uses a synthetic offered-rate read-only workload on
two oversubscribed hosted guests. The lag can include database,
client and host delays. It does not identify the time spent in a
particular scheduler path. The scheduler source and default policy
stay unchanged.

[Prior saturated comparison](RESULTS.md) and [pgbench rate and logging](https://www.postgresql.org/docs/18/pgbench.html).
