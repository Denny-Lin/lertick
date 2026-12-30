# Where F spends time on read-only PostgreSQL

F denotes the unchanged Lertick scheduler used as the baseline. None of the trials cleared the performance checks for adoption.

On four of eight vCPUs, moving the selected task was the largest measured cost. On all four CPUs of a hosted runner, finding the task cost more in all eight samples. Reading list progress cost the least in every sample.

## Four of eight virtual CPUs

The [timing run](https://github.com/Denny-Lin/lertick/actions/runs/52766269449) pinned the server and clients to CPUs 0–3. The table gives elapsed microseconds per completed transaction across all CPUs. The two timing columns are separate windows. The percentages divide the mean for each component by the sum of those three means.

| Component | First | Second | Share of measured time |
| --- | ---: | ---: | ---: |
| Move the task, including the iterator and failed attempts | 4.653 | 5.710 | 54% |
| Find the earliest eligible queue head | 3.986 | 3.916 | 41% |
| Read progress, including reads inside the search | 0.446 | 0.464 | 5% |

Two separately instrumented windows showed 3.85 and 3.90 µs per transaction in remote move calls, including 2.29 and 2.34 µs returning false. Scans saw about 20 empty queues per transaction. These probes add overhead, so the table uses only the light timers. Neither set isolates lock contention.

In the same guest, uninstrumented F completed 39.2k and 39.9k transactions/s, versus 45.5k and 47.0k with sched_ext disabled. Busy CPU time was 101 and 99 µs per transaction for F and 79 and 84 µs for the kernel baseline. The timers alone cannot explain the CPU cost difference. Both F windows recorded zero idle-first decisions. [Wakeup selection](../src/bpf/main.bpf.c#L899-L911) requires a task allowed on every possible CPU. This pinned test exercises the scheduling base.

## One change per build

Each [candidate](candidate.py) starts from F. `move` skips one iterator step on a stable local head. `progress` caches mask membership and reads live progress. `owner` checks whether the local preferred queue is empty before peeking. `snapshot` rechecks the head and its sequence across iterator setup to skip a step even on remote queues. All retain the kernel move check. Unrolling the outer scan [failed at BPF load](https://github.com/Denny-Lin/lertick/actions/runs/52766538490) on both architectures with E2BIG. It has no performance result.

[Guest comparison](https://github.com/Denny-Lin/lertick/actions/runs/52768298619) with the same affinity and no component timers. Each change is relative to its neighboring F run. Higher TPS and lower costs are desirable.

| Change | TPS | Busy CPU/tx | p99 | p99.9 | Higher TPS |
| --- | ---: | ---: | ---: | ---: | ---: |
| F repeated once | +0.77% | −1.30% | +10.28% | +21.10% | — |
| move | +0.27% | −0.64% | −0.50% | −0.97% | 2/4 |
| progress | −0.56% | +0.52% | +4.06% | +6.89% | 1/4 |
| owner | +0.67% | −0.83% | −0.37% | −3.12% | 3/4 |

All three median TPS changes were smaller in magnitude than the one repeat of F. That repeat is only a noise check. The progress trial raised p99 in every pair. The owner trial had one p99.9 increase of 96%. In this separate guest F's median was 62.6k transactions/s and the kernel bookends were 79.4k and 85.7k. Compare within each job, as absolute runner speeds varied widely.

The guest captured scheduler events once after each load, including warm-up. Rows 17 (owner) and 25 (progress) each showed two bypass dispatches and two default slice refills. Their timing within the load is unknown. Dropping both affected pairs changes the respective median TPS deltas to +0.10% and −0.73%. In the separate timing run the first base row recorded one keep-last event and the second deep row showed four bypass dispatches and four default refills. Neither light timing row showed those events.

### Four-CPU hosts

The ranges below cover the four separate job and mask combinations per change, x86-64 and AArch64 with two or four CPUs allowed. Each trial ran separately.

| Trial | Median TPS changes | Observation |
| --- | ---: | --- |
| [move](https://github.com/Denny-Lin/lertick/actions/runs/52765779970) | −0.36% to +0.98% | p99.9 rose in both x86 comparisons |
| [progress](https://github.com/Denny-Lin/lertick/actions/runs/52767022345) | −0.69% to +0.81% | Both two-CPU comparisons lost throughput |
| [owner](https://github.com/Denny-Lin/lertick/actions/runs/52767387785) | −0.93% to +0.86% | The x86 two-CPU comparison cost 4.57% more busy time per transaction |
| [snapshot](https://github.com/Denny-Lin/lertick/actions/runs/52769138353) | +0.13% to +0.62% | Higher TPS in 12 of 16 pairs, lower busy time in all four medians |

With snapshot, dispatches exhausting all four tries per enqueue fell in 15 of 16 pairs. The paired F runs saw only 28 to 96 such events per million enqueues when aggregated by host and mask. Changes in that rare event alone do not establish a speedup. An iterator may see concurrent replacement or requeue, so checking head identity and sequence in a fixture leaves a separate concurrency question.

### 12-pair confirmation on four of eight vCPUs

The [confirmation run](https://github.com/Denny-Lin/lertick/actions/runs/52771158264) missed the [predeclared threshold](../pin8/PLAN.md). Snapshot won 11/12 throughput pairs with a median +1.83%. The largest absolute baseline repeat change was 3.05%. Busy CPU per transaction fell 0.50%, p99 fell 6.42% and p99.9 fell 49.49% by paired median.

| Block | Paired TPS | F repeat TPS | Paired busy CPU/tx |
| --- | ---: | ---: | ---: |
| 1 | +0.25% | −3.05% | −0.12% |
| 2 | +5.56% | +0.28% | −0.48% |
| 3 | +1.96% | −0.70% | −1.77% |

In all 12 pairs the higher-throughput window also had fewer aggregate guest steal ticks. The three largest throughput gains coincided with 1.27–1.52 fewer seconds of steal time summed across the eight virtual CPUs. This association makes attribution uncertain. Exhausted dispatches per enqueue rose 5.12% by paired median, and rescans per enqueue rose in all 12 pairs. The proposed explanation for the gain did not hold in this configuration.

[Per-pair changes](confirmation.tsv) include all rows. Removing pairs with any final bypass dispatch count leaves six comparisons with a +0.60% median TPS change. Keep F unchanged.

## CPU service checks

[Set I](https://github.com/Denny-Lin/lertick/actions/runs/52767522873) and [set II](https://github.com/Denny-Lin/lertick/actions/runs/52770165633) each used an eight-vCPU guest. Each policy ran 16 windows of 3.6 seconds. All measured workers used the same mask within each window, from CPU 7 alone to all eight CPUs, with three workers per allowed CPU. One window per width used equal nice levels and one mixed 0, 3 and 6.

Every worker recorded positive CPU service. The ratio is the smallest thread CPU time per unit of weight divided by the largest in the same window (weights 100, 51, 27). A gap spans the start, successive work markers or the end, including time the virtual machine was off CPU. Measuring runqueue wait would require tracing the task state separately. The minimum ratio and maximum gap may come from different windows.

| Set | Build | Workers | Lowest ratio | Longest gap (ms) |
| --- | --- | ---: | ---: | ---: |
| I | F | 216 | 98.301% | 56.412 |
| I | move | 216 | 98.879% | 54.058 |
| I | progress | 216 | 98.567% | 71.931 |
| I | owner | 216 | 98.645% | 54.712 |
| I | EEVDF | 216 | 34.748% | 149.806 |
| II | F | 216 | 98.902% | 66.397 |
| II | snapshot | 216 | 98.614% | 56.047 |
| II | EEVDF | 216 | 19.337% | 156.056 |

[All service windows](shares.tsv) include both kernel baselines. These short shared-mask tests can detect a missing worker or uneven service in this setup. They cannot establish a bound on waiting or equal shares under arbitrary concurrent affinity changes.

In set I the shutdown message split the final column heading. The old pipeline masked a reader failure. The [archive check](../guest/check-archive.py) pins the original log hash, rejoins only that header, compares the first 79 results and rejects nine corrupted inputs. Its first version assumed checkpoints started at chunk 32. The [worker](../guest/share.c) records chunk 1, then 32, 64 and so on. The corrected reader checked all 80 windows and the fresh run checked 48.

The [scripted replay](../replay/wrong-long.c) exercised 90 combinations per build, with 2–16 CPU slots, two dispatching CPUs, both dispatch orders and three selection modes. It includes runs with 4,102 wrong choices in 4,106 wakeups. The service and charging outputs matched F under the scripted schedules. A separate [snapshot test](../replay/snapshot.c) covered 13 transitions, including requeue, affinity changes and move rejection. These tests substitute the kernel and do not model real lock timing.

## How to read the data

- [Window data](measurements.tsv) contains pgbench results, system CPU tick deltas, scheduler counters, and timer inputs. A dash means unavailable. In a light timing run unused detail slots remain zero. The `end_*` columns are final guest counters since load. The other scheduler counters are differences across the measurement.
- The reference is [the standalone source at d57432d](https://github.com/Denny-Lin/lertick/tree/d57432db2e2045d22ee7dee907a259755cf890ec), using its default learned placement. The build checks the BPF file against SHA-256 `de552c3acc8bf143c64eebe98b71598ea794560786c3b19c4d5178fdd299f890`. `E` is Linux with sched_ext disabled. The GitHub runners used Ubuntu 26.04 on x86-64 or AArch64. The eight-vCPU Linux 7.0.0-56-generic x86 guest used KVM on a four-vCPU host. It tests eight scheduler-visible CPUs with oversubscription. It cannot reproduce the timing of an eight-core physical machine.
- [Native timings 1](https://github.com/Denny-Lin/scx/actions/runs/52764518193) and [2](https://github.com/Denny-Lin/lertick/actions/runs/52765779674) used four-vCPU hosts. When restricted to two CPUs, move was larger in five of eight light samples. [Instrumentation](diag.py) records a count and nanoseconds per slot. For slot i, compute (nsᵢ − nᵢ × ns9/n9) / (1000 × transactions) to get microseconds per transaction. Sum slots 0–4 for progress, 5+6−4 for search and 7+8 for move. Slot 4 is nested. Only `deep` times the empty, uncertain and valid head paths (10–12) and local, remote-success and remote-failure calls (13–15). Instrumentation and time off CPU can affect these elapsed times.
- PostgreSQL 18.7 used the select-only pgbench workload, scale 10, 16 clients, four threads and two seconds of warm-up per window. The eight-vCPU timing run used eight seconds without latency sampling. Other runs used six seconds with 10% sampling. Busy time sums user, nice, system, IRQ and softirq ticks over the whole system and divides by clock ticks per second and actual transactions. It includes unrelated work.
- [Four-pair comparisons](pairs.tsv) report percentage differences from the adjacent F run. Half ran F first. Median changes use the exponential of the median log ratio. A/A compares a second baseline to the first. A positive change in latency or busy time is a regression. In [the confirmation table](confirmation.tsv), retry and rescan compare counts per enqueue. The [native driver](paired.py) and [guest driver](../pin8/init) preserve the order. Run and job IDs identify the Actions logs and artifacts, which expire.
