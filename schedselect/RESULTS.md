# Existing learned and fixed wake placement

The fixed `current` mode did not pass the screening gate. Keep F's
default. The [tested revision](https://github.com/Denny-Lin/lertick/tree/730db406a39f4b7d0c2627835c28b465acf5fc76)
ran in [Actions](https://github.com/Denny-Lin/lertick/actions/runs/52960275360)
on two independent hosted x86 allocations. Each ran an eight-vCPU
KVM guest on four host vCPUs. Each PostgreSQL process could use CPUs
0–7. All 64 six-second, scale-10 read-only windows were valid.

Both modes used the same F executable and Linux 7.0 guest image.
The raw logs verify the actual argv and binary SHA before each
loaded window, both BPF stats snapshots, no scheduler bypass in the
measurement, and fresh loads with normal unloads. Tracing was off.
EEVDF served as the first and last windows on each runner.

| Fixed `current` relative to F's `learn` | Runner 1 | Runner 2 |
| --- | ---: | ---: |
| Paired TPS | +0.77% | +3.04% |
| Faster adjacent pairs | 8 of 12 | 9 of 12 |
| Largest absolute learned/learned TPS log difference, converted to % | 2.45% | 10.73% |
| Guest busy CPU per transaction | −0.36% | −2.68% |
| Guest system CPU per transaction | +0.90% | −2.30% |
| p99 latency | −1.49% | −5.07% |
| p99.9 latency | −3.69% | −0.72% |
| Visible guest steal per transaction | −0.40% | −1.94% |

Each effect is the median of the log ratios of the 12 adjacent
pairs, converted to percent. The pooled TPS effect was +1.20%,
with 17 of 24 pairs faster. The plan required at least 10 of 12
faster and a gain outside measured same-mode variation on each
runner. Neither runner met either condition. Guest steal per
transaction spans 37.41–46.02 µs across both modes and runners.
The paired medians for raw guest steal ticks were +6.5 and −1
at 100 Hz. Changes in steal per transaction also depend on throughput.

Across the 18 learning windows on each runner, the idle-first path
found a CPU in 17,603 of 3,442,418 attempts (0.51%) and 13,308 of
3,286,795 attempts (0.40%). The fixed mode recorded zero attempts.
The A/B compares the combined cost and placement effects of
prediction and idle search. It leaves their individual contributions
unresolved, and covers this PostgreSQL case on 8-vCPU KVM guests.
