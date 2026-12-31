# Compare both guest widths at the same PostgreSQL arrival rate

The previous comparison reproduced the fixed-current p99 improvement
on eight vCPUs and found no repeatable improvement on four. On both
hosts the offered rate differed between guest widths. Hold that
rate at 12,000 TPS while repeating the paired comparison. This rate
is below 35% of the lowest previously measured EEVDF capacity.

On two more four-vCPU hosted x86 allocations, boot the same observer-off
kernel and F executable at both guest widths. Use opposite boot order.
Permit all CPUs at each width. Calibrate EEVDF separately only to
validate headroom. Reject a boot before starting the paired windows
if 35% of its calibration, rounded down to 1,000 TPS, cannot support
12,000 TPS. Keep the same 32-window order, p99, p99.9, schedule lag,
system and busy CPU comparisons, actual PG work checks and kernel event
controls. Check the joint p99 and system CPU result against the
three F/F pairs and require lower values in at least ten of twelve
pairs on each allocation before treating the effect as repeatable.

Holding offered TPS constant removes one difference between guest
widths. Their relative load, application affinity width and the host
placement of extra vCPUs still differ. Same-host EEVDF bookends put
the results in context. This experiment does not test a scheduler
code change or measure wall-clock waiting for individual tasks.

[Prior width study](WIDTH-RESULTS.md).
