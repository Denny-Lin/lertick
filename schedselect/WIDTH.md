# Repeat the offered-load wake comparison at two guest CPU counts

The earlier run found lower PostgreSQL tails and system CPU per
transaction with fixed current CPU selection on two four-vCPU
hosts running eight-vCPU guests. Repeat both policies in otherwise
matching four- and eight-vCPU guests on each of two more hosted
allocations. Reverse boot order on the second host.

Keep all guest CPUs allowed to the workload at each width. Use the
same F executable, observer-off kernel, 12-second EEVDF calibration,
30-second measurements, adjacency and F/F repeats. Recalibrate the
offered rate separately for each guest using the same calculation.
Check actual guest possible/online CPUs, server affinity, map shape,
live executable and selector, transaction count and CPU times.

Compare the current-vs-learn effect within each boot, then check
whether its direction and repeatability hold at both widths.
Report idle-find rates, schedule lag, end-to-end tails, and CPU
per completed transaction. Both guest CPU count and offered TPS
can differ between matched boots. The comparison cannot assign a
change exclusively to vCPU contention.

[Prior offered run](https://github.com/Denny-Lin/lertick/actions/runs/52981292122).
