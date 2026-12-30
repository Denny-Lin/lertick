# Replication of the F move and scan trials

Keep F unchanged. The best native result was snapshot on the four-CPU mask, with 15/16 faster pairs and a +0.82% median throughput change. The largest F repeat differed by 1.07%. The eight-vCPU repeat gained 0.41%, with eight of twelve pairs faster.

Each trial starts from the same F source. The read-only benchmark is PostgreSQL 18, pgbench scale 10, 16 clients, four threads, six measured seconds and a two-second warm-up. All work ran on GitHub Actions. The [plan](PLAN.md) sets the pairing and adoption checks.

- Snapshot reads the head and its sequence across iterator setup, then falls back to the original iterator on a difference. The kernel still checks the move and the iterator cutoff.
- Prefwalk skips the redundant iteration for the local preferred queue, which was already read. It keeps the local-first, then ascending remote order.
- Splitwalk keeps the bounded walk across four visibility words and verifies the per-word scan as a separate BPF function. Its integer return satisfies Linux 7.0 and keeps the result in the caller's scan state.

## Native PostgreSQL

[First native matrix](https://github.com/Denny-Lin/lertick/actions/runs/52805289035) and [scalar split repeat](https://github.com/Denny-Lin/lertick/actions/runs/52807036477). Each candidate has two runner allocations per architecture (x86-64 and AArch64). Changes are computed by taking the median log ratio of adjacent pairs and converting it to a percentage. The F repeat column is the largest absolute adjacent F/F difference across allocations. A positive CPU or latency change is a cost increase.

| Change | Allowed CPUs | Higher TPS | Median TPS | Range of runner medians | Largest F repeat | Busy CPU/tx | p99 | p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| snapshot | 2 | 9/16 | +0.03% | -0.39% to +0.94% | 1.39% | -0.14% | -0.35% | +1.75% |
| snapshot | 4 | 15/16 | +0.82% | +0.59% to +1.10% | 1.07% | -0.87% | -0.59% | -2.06% |
| prefwalk | 2 | 2/16 | -0.64% | -2.12% to -0.26% | 1.79% | +0.62% | +2.11% | +2.58% |
| prefwalk | 4 | 12/16 | +0.60% | -0.50% to +1.55% | 2.89% | -0.62% | +0.56% | +0.83% |
| splitwalk | 2 | 11/16 | +0.20% | +0.15% to +0.78% | 2.32% | -0.36% | -1.24% | -1.90% |
| splitwalk | 4 | 10/16 | +0.34% | -0.85% to +0.56% | 1.09% | -0.27% | -0.33% | -0.26% |

The kernel version and architecture are recorded in [the individual pair data](pairs.tsv). Compare against the paired baseline inside each job. The workflows kept EEVDF at both ends of each CPU mask. Its sched_ext state was disabled. A change to the old workflow trigger also started [two additional snapshot jobs](https://github.com/Denny-Lin/lertick/actions/runs/52805288885). Their full four-CPU median TPS changes were −0.18% on ARM64 and +1.85% on x86-64, with F repeat changes of +1.45% and −2.71%. These jobs used the old ordering and are reported separately.

## Four of eight virtual CPUs

[Snapshot and preferred scan](https://github.com/Denny-Lin/lertick/actions/runs/52805450796), [scalar split scan](https://github.com/Denny-Lin/lertick/actions/runs/52807036477). The guest had eight vCPUs backed by a four-vCPU runner and PostgreSQL used CPUs 0–3. Each candidate ran 12 adjacent pairs, with one F/F pair before every block of four.

| Change | Higher TPS | Median TPS | Largest F repeat | Busy CPU/tx | p99 | p99.9 | Pairs where the faster arm had less steal |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| prefwalk | 7/12 | +0.76% | 1.77% | -0.98% | +1.33% | +5.09% | 6/8 |
| snapshot | 8/12 | +0.41% | 1.95% | -0.14% | -3.53% | -7.08% | 6/11 |
| splitwalk | 9/12 | +0.58% | 9.36% | -0.58% | +0.43% | -4.20% | 9/10 |

Steal time records the time a guest vCPU could not run on its host. Similar differences in throughput and steal can make the paired throughput changes hard to attribute. The data retains every pair. End-of-load events for both arms included a few bypass dispatches or default slice refills. Dropping pairs that contain either counter or keep-last leaves median throughput changes of +0.41% for snapshot (10 pairs), +0.97% for prefwalk (8), and +0.56% for splitwalk (6). These counters include warm-up and cannot locate each event within the measured window.

Snapshot lowered the exhausted-dispatch rate by 47.90% on the native four-CPU mask and raised it by 18.18% in the guest on CPUs 0–3. The numerator is dispatches exhausting all tries and the denominator is enqueues. The rate is distinct from the time spent moving a task.

## Service and ordering

The [ordering replay](https://github.com/Denny-Lin/lertick/actions/runs/52806231681) checked 49,536 cases in each build over 1–128 CPU IDs, including equal-key ordering and rereads of uncertain heads. The off-by-one fault failed at the order check. The longer replays compared service and charging on scripted scenarios for each build. They substitute kernel callbacks and clocks.

The guest service check used 3.6-second windows with equal weights and with nice 0, 3, and 6. Each common affinity mask allowed one to eight CPUs. Every logged worker recorded positive CPU service. The share ratio divides the smallest CPU time per unit of weight by the largest in a window. The longest gap is between work markers or the window edges and includes host time.

| Comparison | Completed windows | Worker records | F minimum ratio | Trial minimum ratio | F max gap | Trial max gap | Largest share-ratio drop in a matching mask |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| prefwalk | 48 | 648 | 98.482% | 98.643% | 59.203 ms | 48.656 ms | 0.576 pp |
| snapshot | 48 | 648 | 99.010% | 98.775% | 48.059 ms | 48.061 ms | 0.785 pp |
| splitwalk | 48 | 648 | 98.624% | 96.058% | 50.223 ms | 56.098 ms | 2.566 pp |

[All service windows](service.tsv). In the eight-CPU mixed-weight window, splitwalk's ratio was 96.058% against 98.624% for F and the longest gap was 56.10 ms against 50.22 ms. Each mask ran once per build in a particular guest, so the relative contribution of host contention is unresolved.

## Rejected builds

- [Initial bounded scan](https://github.com/Denny-Lin/lertick/actions/runs/52805289035) (wordloop). E2BIG on both architectures and in the guest. No accepted comparison.
- [Split helper returning void](https://github.com/Denny-Lin/lertick/actions/runs/52805990596) (splitwalk). EINVAL. The verifier rejects a global function without a scalar return on Linux 7.0.
- [Verifier reproducer](https://github.com/Denny-Lin/lertick/actions/runs/52806677846). Both architectures report that scan_list_word must return a scalar. The verbose bounded-loop attempt hit the reproducer timeout. Its E2BIG result comes from the actual benchmark load attempts.
