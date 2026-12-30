# Shortening the source runqueue wait

All scheduler variants start from F at `d57432d`. Changes live in
scratch builds on the `Denny-Lin/lertick` experiment branch. The product
sources, the `scx` fork and the upstream PR are outside the experiment.

The previous [lock-cost breakdown](../remote/RESULTS.md) measured about
4.0–4.1 µs per failed remote move on a 4-of-8 vCPU PostgreSQL workload.
Inside the kernel move, the named source-runqueue lock accounted for
about 30–33% of elapsed failure time in that guest. Directly named
destination-runqueue and source-DSQ waits were smaller. The tracepoints
cover queued contention and leave fast spins, unclassified addresses,
work outside the probes and possible host vCPU delays unattributed.

## Direct wait after shortening the scan

Four independent KVM runners measured F and one candidate with the same
probe. Replica 1 ran F–trial–trial–F. Replica 2 reversed it. The percentage
in the second column below is the change in sampled source-runqueue wait
per failed remote call. The third column estimates that failed-move wait per committed
transaction by scaling sampled wait by 32 and dividing by the raw PG count.
The last column is the corresponding change in estimated failed remote calls
per transaction. Each row shows the two adjacent pairs. Negative means less.

| Trial | Source wait per failed move | Source wait per PG transaction | Failed moves per transaction |
| --- | ---: | ---: | ---: |
| foundarg, runner 1 | +14.0%, −8.4% | +12.4%, −6.1% | −1.4%, +2.4% |
| foundarg, runner 2 | −44.3%, +41.1% | −44.2%, +42.3% | +0.2%, +0.8% |
| stackkey, runner 1 | −17.3%, +8.2% | −19.5%, +12.7% | −2.6%, +4.2% |
| stackkey, runner 2 | +101.8%, −33.4% | +101.4%, −34.0% | −0.2%, −1.0% |

All 16 windows were matched to the loader binary hash and the
counterbalanced order. The raw trace maps reconcile per CPU and return
value. Every runner reverses the direction of the wait result across its
two adjacent pairs. Probe totals show no repeatable reduction for either
change. The separate untraced benchmarks judge throughput. [Trace run](https://github.com/Denny-Lin/lertick/actions/runs/52831054600)

## Untraced PostgreSQL comparisons

PG18 read-only ran at scale 10 with 16 clients, four threads and six
measured seconds. Each native candidate ran on two x86-64 and two ARM64
runner allocations. The native rows pool the adjacent log ratios, take
the median and convert to a percentage. CPU per transaction divides
runner- or guest-wide busy CPU time by completed PG transactions. The
CPU time excludes idle, I/O wait and steal. Each KVM run uses a 4-of-8 vCPU
mask on a four-vCPU runner. EEVDF bookends and repeated F windows share
the same benchmark, kernel and machine within each job.

| Trial | Native allowed CPUs | Faster pairs | TPS | Largest F/F | CPU/tx | p99 | p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [foundarg](https://github.com/Denny-Lin/lertick/actions/runs/52829537465) | 2 | 9/16 | +0.47% | 3.27% | -0.17% | -0.60% | +2.47% |
| [foundarg](https://github.com/Denny-Lin/lertick/actions/runs/52829537465) | 4 | 7/16 | -0.18% | 6.18% | +0.22% | +0.91% | +0.41% |
| [stackkey](https://github.com/Denny-Lin/lertick/actions/runs/52829537465) | 2 | 7/16 | -0.18% | 3.03% | +0.13% | -0.88% | -0.28% |
| [stackkey](https://github.com/Denny-Lin/lertick/actions/runs/52829537465) | 4 | 9/16 | +0.27% | 1.74% | -0.23% | +0.67% | +0.76% |
| [shiftarg](https://github.com/Denny-Lin/lertick/actions/runs/52831690938) | 2 | 6/16 | -0.31% | 0.89% | +0.57% | +0.36% | -2.55% |
| [shiftarg](https://github.com/Denny-Lin/lertick/actions/runs/52831690938) | 4 | 6/16 | -0.24% | 2.34% | +0.20% | +2.36% | +2.89% |
| [chargearg](https://github.com/Denny-Lin/lertick/actions/runs/52833310971) | 2 | 8/16 | +0.01% | 2.69% | -0.19% | -0.43% | +4.32% |
| [chargearg](https://github.com/Denny-Lin/lertick/actions/runs/52833310971) | 4 | 8/16 | -0.05% | 4.06% | +0.02% | +0.34% | -0.84% |
| [blockcall](https://github.com/Denny-Lin/lertick/actions/runs/52835140418) | 2 | 9/16 | +0.04% | 2.51% | -0.21% | +1.85% | +4.70% |
| [blockcall](https://github.com/Denny-Lin/lertick/actions/runs/52835140418) | 4 | 9/16 | +0.25% | 3.43% | -0.39% | +2.10% | +1.81% |
| [barrierreg](https://github.com/Denny-Lin/lertick/actions/runs/52836678620) | 2 | 6/16 | -0.61% | 1.04% | +0.63% | +0.16% | +1.98% |
| [barrierreg](https://github.com/Denny-Lin/lertick/actions/runs/52836678620) | 4 | 9/16 | +0.38% | 1.28% | -0.42% | -1.18% | -0.04% |
| [mapreuse](https://github.com/Denny-Lin/lertick/actions/runs/52837431952) | 2 | 9/16 | +0.12% | 2.42% | +0.14% | +0.16% | +0.00% |
| [mapreuse](https://github.com/Denny-Lin/lertick/actions/runs/52837431952) | 4 | 10/16 | +0.64% | 1.26% | -0.68% | -2.98% | -1.20% |

No native candidate clears the predefined replication, baseline-noise
and tail gates. The ARM-targeted barrier trial also misses its separate
criteria. Removing four stack writes left the four fetched OR barriers
at the same call sites. The emitted BPF differs only in those stores and
adjusted branch offsets. At two allowed CPUs, the pooled ARM gain was
0.17% against 1.04% F/F, and the x86 control lost about 1.00%.

| First eight-vCPU guest | Faster pairs | TPS | Largest F/F | CPU/tx | p99 | p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [foundarg](https://github.com/Denny-Lin/lertick/actions/runs/52829537465/job/163535425829) | 3/12 | -0.67% | 6.92% | +0.07% | +2.58% | +18.32% |
| [stackkey](https://github.com/Denny-Lin/lertick/actions/runs/52829537465/job/163535425337) | 6/12 | -0.06% | 4.55% | +0.22% | -1.38% | -5.72% |
| [shiftarg](https://github.com/Denny-Lin/lertick/actions/runs/52831690938/job/163550254413) | 7/12 | +0.15% | 1.94% | -0.23% | -1.43% | -4.16% |
| [chargearg](https://github.com/Denny-Lin/lertick/actions/runs/52833310971/job/163548241613) | 8/12 | +0.31% | 3.06% | -0.49% | -1.07% | +7.10% |
| [blockcall](https://github.com/Denny-Lin/lertick/actions/runs/52835140418/job/163554458957) | 9/12 | +1.42% | 0.69% | -0.75% | -2.37% | -6.60% |
| [barrierreg](https://github.com/Denny-Lin/lertick/actions/runs/52836678620/job/163559644890) | 10/12 | +0.93% | 4.28% | -0.90% | -0.41% | -2.49% |
| [mapreuse](https://github.com/Denny-Lin/lertick/actions/runs/52837431952/job/163562204083) | 10/12 | +1.48% | 2.36% | -0.83% | -3.55% | -16.35% |

The grouped preferred-queue walk (blockcall) was the only initial guest
trial with a median above its F/F noise. Two additional allocations test
whether the result repeats. Native tails rose with this candidate. In the seven initial
guest pairs where it had equal or higher steal, median TPS increased
0.67%, below the 0.69% F/F change. The five lower-steal pairs had a
2.87% median increase. In that guest the eight-CPU mixed service share
ratio was 98.89% on F and 98.47% on blockcall. Its largest progress gap
was 52.77 ms on F and 75.07 ms on blockcall. The two fresh allocations gave −0.46% (4/12 faster) and +0.33%
(8/12 faster). All three give +0.33% in 21/36 pairs against a largest
F/F difference of 4.08%. CPU/tx fell 0.15%, p99 fell 1.43% and p99.9
fell 1.16% across the pairs. The eight-CPU mixed share and gap both
worsened in two allocations and improved in one. The three throughput
gates all fail. Keep F. [Guest replication](https://github.com/Denny-Lin/lertick/actions/runs/52838030275)

The combined lookup changes (mapreuse) gave +1.48% on the initial guest
against +/−2.36% F/F noise. The faster arm also had less steal
in ten of twelve pairs. The eight-CPU mixed share was
99.55% on F and 98.81% on mapreuse, with gaps of 48.63 and 63.40 ms.
The two fresh allocations gave +0.45% (9/12 faster) and +0.75% (9/12).
All three guest medians were positive, and 28/36 pairs were faster.
The pooled gain was +0.96%, with CPU/tx down 0.75%, p99 down 1.04% and
p99.9 down 4.97%. The largest absolute F/F was 11.27%, and stays above
the gain at 2.36% even without that one control. The mixed eight-CPU gap
improved in the two fresh runs. A separate 30-second repeat tests whether
the small timing signal holds beyond the controls. [Guest replication](https://github.com/Denny-Lin/lertick/actions/runs/52839830592)

Each completed scheduler-candidate guest suite checked all 48 equal-
and mixed-weight service windows for F, the trial and EEVDF across the 1–8 CPU masks.
The grouped walk also passed 49,536 scripted order cases per build from
1 to 128 simulated CPU IDs. The rotation fault failed at the read-order
check. The number of simulated CPU IDs does not extend the live test
coverage. [Ordering test](https://github.com/Denny-Lin/lertick/actions/runs/52838503357)

## Isolate the kernel's redundant DSQ lock

Two x86-64 hosted runners booted a matched Linux v7.0 pair. The kernel
variant applies the one-line upstream DSQ unlink in successful remote
moves. The old code drops the DSQ lock and the later dequeue takes it
again while holding the source runqueue lock. The trial does the unlink
before the first release. Both images ran the same F binary, with no
change to queue selection, accounting or move eligibility. [Upstream change](https://github.com/torvalds/linux/commit/84a0d325b0b709962772e66a804677ceaca417e2)

| Hosted runner and adjacent boot pair | PG TPS | Source runqueue queued wait per failed move | Source DSQ queued wait per successful move |
| --- | ---: | ---: | ---: |
| 1, boots 5–6 | +2.83% | -68.67% | -30.47% |
| 1, boots 7–8 | -0.43% | +200.10% | -26.44% |
| 2, boots 5–6 | +0.16% | +99.73% | -44.79% |
| 2, boots 7–8 | -0.25% | -73.28% | -57.71% |

Each throughput observation is the median of three untraced windows in
one boot. Same-image paired controls varied by up to 2.85%. The fourth
window in each boot traces queued lock wait. The smaller source DSQ
number averages only 0.15–0.33 ns saved over all sampled successful
moves, since the named DSQ lock seldom waits. Four to fifteen sampled
DSQ contention events were seen among successful moves per A/B traced
window.
The trace measures wait by lock address and cannot attribute the source
lock hold time directly. [Paired kernel run](https://github.com/Denny-Lin/lertick/actions/runs/52837761060)

p99 and p99.9 for all 48 untraced windows were recomputed from archived
duration samples and every recorded PG transaction succeeded. Scheduler events
held steady within the windows. The separate service tests covered both
images and EEVDF across 128 worker windows and 1,728 workers on 1–8
allowed CPUs. Every worker received CPU service. The worker ratios and
gaps are measurements in these guests.

The earlier kernel attempts stopped at a stale build-config version
check, an incorrect shared-library filename in the initramfs packer,
or a kernel built without the module listing bpftrace needs. None
completed a paired plan. The successful run verifies both kernel image
hashes, the exact one-line delta and an unchanged F loader.
[Config diagnosis](https://github.com/Denny-Lin/lertick/actions/runs/52833606623),
[packer run and kernel build](https://github.com/Denny-Lin/lertick/actions/runs/52834159086),
[tracer dependency run](https://github.com/Denny-Lin/lertick/actions/runs/52837142351)

## How much the long samples matter

The follow-up PG traces doubled the diagnostic window to 12 seconds.
The F scheduler binary, kernel images and six-second untraced runs
stayed the same. Across the 16 traced boots, between 0.10% and 0.43%
of sampled failed moves incurred more than 16 µs of queued source-runqueue
wait. These samples contributed 52%–92% of the measured source-runqueue
wait among failed moves in those windows.

| Hosted runner and adjacent boot pair | PG TPS | Uncapped source wait per failure | Source wait capped at 16 µs per sample | DSQ queued wait per success |
| --- | ---: | ---: | ---: | ---: |
| 1, boots 5–6 | -2.23% | +82.98% | +70.58% | -81.93% |
| 1, boots 7–8 | -1.70% | +67.49% | +0.45% | -67.41% |
| 2, boots 5–6 | -0.23% | -56.81% | -27.85% | -55.79% |
| 2, boots 7–8 | +2.47% | -1.38% | -18.74% | -57.56% |

The cap makes the sensitivity to long samples explicit. The source
wait still moves in opposite directions across the runners. Same-image
untraced throughput varied by up to 4.91%, and the DSQ improvement
remains localized to successful moves. [Tail sensitivity run](https://github.com/Denny-Lin/lertick/actions/runs/52842638335)

## Cross-check the kernel change under hackbench

The same matched v7.0 images and F loader ran hackbench pinned to CPUs
0–3 of each eight-vCPU guest. Each boot used three untraced runs and a
separate traced run, all with 64 groups and 1,000 messages per sender.

| Hosted runner and adjacent boot pair | Hackbench wall time | Busy CPU per run | Source runqueue queued wait per failed move | Source DSQ queued wait per successful move |
| --- | ---: | ---: | ---: | ---: |
| 1, boots 5–6 | +2.23% | +2.30% | +115.23% | -66.66% |
| 1, boots 7–8 | -2.68% | -2.33% | +8.58% | -45.33% |
| 2, boots 5–6 | +3.00% | +3.84% | +6.20% | -17.10% |
| 2, boots 7–8 | -3.29% | -3.48% | -41.23% | -59.68% |

Negative wall time is faster. The largest absolute same-image control
difference was 10.18%. The estimate of queued source wait per traced invocation scales the
sampled sum by 32 and includes both successful and failed moves. It
fell in one of four pairs
(-7.96%). It rose by 30.13%, 43.89% and 157.12% in the others. The
localized DSQ improvement repeats on hackbench, while wall time and
source-runqueue wait do not consistently improve.

All 64 saved windows matched the expected images, F binary, CPU mask
and workload. Event counters were stable within the windows. All 1,728
worker records in separate equal- and mixed-weight checks had positive
CPU service across 1–8 allowed CPUs. Those checks did not measure
individual hackbench delays.
[Paired kernel and hackbench run](https://github.com/Denny-Lin/lertick/actions/runs/52842122389)

## Sustained and cross-workload lookup comparisons

The thirty-second PostgreSQL guest windows used the same 4-of-8 vCPU
mask and job order as the short comparison. They ran on two fresh hosted
allocations. Ratios are mapreuse against F, with every planned window
represented.

| Guest | Faster TPS pairs | TPS | Largest F/F | CPU/tx | p99 | p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 3/12 | -0.51% | 1.68% | +0.66% | +0.55% | -0.10% |
| 2 | 7/12 | +0.25% | 1.37% | -0.09% | 0.00% | +2.35% |
| Pooled | 10/24 | -0.27% | 1.68% | +0.11% | +0.35% | +0.88% |

The short-window throughput signal did not repeat. All workers received
CPU service in the 96 separate service windows. At eight allowed CPUs,
the mixed-weight share measure improved from 99.15% to 99.28% and from
98.69% to 98.74% across the two allocations. Their largest progress gaps
rose from 57.547 to 59.271 ms and from 48.055 to 52.054 ms respectively.
These gap observations include guest scheduling delays.
[Sustained guest run](https://github.com/Denny-Lin/lertick/actions/runs/52843278338)

The same thirty-second PG duration on two x86-64 and two ARM64 native
runner allocations also missed the throughput gate at both widths.
Two of four allocations gave positive medians at each width.

| Native allowed CPUs | Faster TPS pairs | TPS | Largest F/F | CPU/tx | p99 | p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 5/16 | -0.35% | 1.55% | +0.25% | +0.09% | +0.34% |
| 4 | 8/16 | -0.01% | 1.36% | +0.01% | +0.34% | +0.24% |

All 96 saved windows matched the preregistered order and duration. The
80 F and mapreuse windows matched each job's loader hashes. The 16
EEVDF bookends ran with sched_ext disabled. The scheduler sources matched
across jobs. The two ARM64 trial binaries differed, and each matched the
one loaded in its job. No recorded scheduler events changed between
the saved loader snapshots. Routine PG artifacts retain the reported
percentiles and sample counts. [Sustained native run](https://github.com/Denny-Lin/lertick/actions/runs/52844940829)

The untraced native hackbench comparison tested the same lookup
changes under message passing. All 96 measurements used 64 groups and
1,000 messages per sender, with a separate 8-group warm-up in every
window. All four jobs completed. The 80 F and mapreuse loads matched
their respective build hashes and had unchanged measured-window events.
The two ARM64 F executables differed despite matching scheduler sources.
Each measured command exited successfully and used taskset with the
expected affinity mask.

| Native allowed CPUs | Faster pairs | Lower runner medians | Wall time | Largest F/F | Busy CPU per run |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 | 11/16 | 3/4 | -0.59% | 7.41% | -0.56% |
| 4 | 7/16 | 1/4 | +0.15% | 1.71% | +0.13% |

Negative wall time is faster. CPU cost is the runner's busy CPU time for
the fixed work. Neither width met the repeatability gate. This comparison
measures runtime rather than individual task wait.
[Native hackbench run](https://github.com/Denny-Lin/lertick/actions/runs/52846885033)
and [paired raw metrics](native-hackbench.tsv).

## Sustained stable-head move confirmation

Snapshot, which keeps the kernel's sequence cutoff and falls back to the
locked iterator when head validation fails, was the strongest short-run
four-CPU mover at +0.82% TPS in 15/16 pairs against 1.07% F/F. The
same snapshot source was tested in fresh thirty-second windows.

| Native allowed CPUs | Faster TPS pairs | Positive runner medians | TPS | Largest F/F | CPU/tx | p99 | p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 11/16 | 2/4 | +0.23% | 2.14% | -0.32% | -0.12% | -1.73% |
| 4 | 7/16 | 1/4 | -0.14% | 3.83% | +0.14% | +0.44% | -0.16% |

Neither native width clears the gate. The four-CPU gain from the short
comparison did not repeat. All 96 native windows used the 30-second
plan, and the 80 F and snapshot loads matched their per-job build
hashes. The two ARM64 F builds differed despite matching source hashes.

The 4-of-8 vCPU guest median TPS changes were +0.29% and +0.25%, with
7/12 faster pairs on each allocation. The pooled change was +0.29%
in 14/24 pairs against 1.65% F/F. CPU per transaction fell 0.31%, p99
fell 0.14%, and p99.9 fell 0.02%. Neither guest threshold for gain
size or number of faster pairs was reached. All workers had positive
service in the separate 96 windows. Across the two eight-CPU mixed-weight comparisons, service share and
maximum progress gap moved in opposite directions between runners.
[Sustained snapshot run](https://github.com/Denny-Lin/lertick/actions/runs/52848047374)

## Decision

Keep F. The source runqueue was the largest named wait component for
failed remote moves in the eight-vCPU guest. Shortening the scan or
avoiding an iterator read did not show a repeatable application gain.
The matched-kernel change consistently reduced queued source-DSQ wait
during successful moves. Source-runqueue wait and application time
varied across runners. Neither the six-second leads nor the
thirty-second confirmations justified changing the scheduler.

The Linux scheduler tests cover the specific workloads, kernels and
affinity masks in this report. Worker service under 1–8 allowed vCPUs
and extracted-source replays check behavior relevant to fairness.
A runtime benchmark does not establish each task's waiting time.

[PG paired metrics](pairs.tsv), [service windows](service.tsv),
[source-lock traces](source-wait.tsv) and
[native hackbench paired metrics](native-hackbench.tsv).
