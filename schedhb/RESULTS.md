# Wake and dispatch moves under hackbench

Wake selection and dispatch each accounted for about half of F's
CPU changes. The measured DSQ move calls used substantially more
elapsed time than the wake selection and wake transfer intervals
combined. As in PostgreSQL, most rejected remote moves still looked
compatible before attempting to acquire the source runqueue lock.

[The run](https://github.com/Denny-Lin/lertick/actions/runs/52968054909)
used two four-vCPU x86 GitHub runners with eight guest vCPUs and
unchanged F. The 64-group, 1,000-message process-mode workload
used guest CPUs 0–3. All 32 windows passed. The kernel, F and
hackbench identities matched the saved manifests. All warm-up and
measured processes drained from their workload cgroup. The
nine recorded kernel `SCX_EV_*` counters did not increase in
any measured F window.

| Median per completed observed run | Runner 1 F | Runner 1 EEVDF | Runner 2 F | Runner 2 EEVDF |
| --- | ---: | ---: | ---: | ---: |
| CPU changes counted by perf | 787,067 | 11,039 | 695,675 | 9,574 |
| Changes in wake placement | 408,268 | 10,767 | 360,179 | 9,184 |
| Changes in sched_ext dispatch | 378,799 | 0 | 335,496 | 0 |
| Wake CPU selection, ms | 239.5 | 120.5 | 104.8 | 73.2 |
| Wake-time CPU reassignment, ms | 221.9 | 10.3 | 136.1 | 5.9 |
| Inclusive DSQ move kfunc, ms | 1,702.6 | 0 | 1,129.1 | 0 |
| Source rq acquisition in failed remote moves, ms | 381.1 | 0 | 255.4 | 0 |

Wake placement accounted for 51.81% and 51.67% of per-window
attributed F changes. The trace and the named paths differ by
zero or one change in F and by 136–494 in EEVDF. The residual is
unattributed. The medians of separate counts need not sum.

Only 575 of 4,668 and 326 of 3,897 selected failed remote moves
already looked incompatible before dropping the dispatcher's
runqueue lock (12.32% and 8.37%). The early cohort accounted for
median source-lock estimates of about 24.0 and 13.5 ms per run. None
of the successful moves in the selected samples had an incompatible
early snapshot. The snapshots are concurrent hints, and these
costs cannot establish savings from an early reject.

With the probes off, F took 13.58% and 10.26% longer than EEVDF
in hackbench's reported time. F took longer in all eight adjacent
pairs. The external window, including setup before hackbench's own
timer, was 14.60% and 10.91% longer. Effects are medians of paired
log ratios converted to percent.

The counts cover the whole guest while the workload runs. The
timings are sampled elapsed intervals adjusted for visible guest
steal and empty-clock calibration. The lock brackets include
uncontended acquisitions, and CPUs can execute them concurrently.
The source rq row is part of the inclusive move. These data do
not measure individual task waiting or attribute the slowdown
between F and EEVDF to one component.
