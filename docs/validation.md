# Validation

The measurements below used one arm64 VM with 8 vCPUs and Linux 7.0
before the final rebase.

## Learned versus fixed wakeup choice

In each run, 16 pgbench clients each did 75,000 read-only (RO) and 1,500
read-write (RW) transactions, twice. Each value is the median log ratio
of learned to fixed over 12 paired rounds, converted back to a
percentage change. Latencies were sampled at 20%.

| Against | Throughput | CPU per transaction | RO p99 | RO p99.9 | RW p99 | RW p99.9 |
|---|---:|---:|---:|---:|---:|---:|
| `idle` | +2.50% | -2.79% | -1.17% | -5.48% | -3.14% | -3.41% |
| `current` | +6.37% | -5.48% | -21.62% | -12.60% | +8.15% | +7.59% |

The learned choice had more throughput and used less CPU time per
transaction in every round. Against `current` its RW p99 rose past the
5% limit set before the runs. The primary CPU measure sums the changes
in user, nice, system, IRQ and softirq time across the guest from
`/proc/stat`, per completed transaction. A second estimate starts from
wall time times eight vCPUs, subtracts idle, iowait and steal, and divides
by completed transactions. By that measure the CPU cost per transaction
was -6.67% against `idle` and -5.36% against `current`. No choice was
paired against itself, so the noise in these ratios is not known.

## Fairness checks

Fairness was checked in two ways:

- An offline replay of the scheduler's code, with stand-ins for the
  kernel, made all 4,102 scored predictions of each learned run wrong. A
  low-weight task kept getting CPU time, and its longest gap in replay
  steps was the same as with either fixed choice. This does not cover
  real concurrency.
- On the same 8-vCPU VM, 16 four-second tests in default `learn` mode used
  affinity masks spanning 1–8 vCPUs, with three busy workers per allowed
  CPU. Each width was tested with equal weights and with nice 0, 3 and 6.
  The lowest CPU time per `sched_ext` weight was at least 99.6% of the
  highest in every test.

## Comparison with EEVDF

Each of these ran once against EEVDF:

- hackbench took 1.7 to 1.8 times as long, and
  `perf bench sched messaging` 1.7 times.
- schbench had 5% more requests per second, but a request p99 of 30.2 ms
  against 23.4 ms.
- Read-only PostgreSQL on all 8 CPUs had 5% more throughput and a lower
  p99.9, 0.614 ms against 0.738 ms, but used 28% more CPU per
  transaction, or 16% by the second CPU measure above.
- Read-only PostgreSQL bound to 4 of the 8 CPUs had 30% less throughput,
  a higher p99.9, 0.628 ms against 0.292 ms, and used 43% more CPU per
  transaction. The pinned PostgreSQL tasks were outside the hint's scope.
- With 2,200 busy tasks pinned to two CPUs, a probe pinned to the same
  two took 1.5 s from launch to its first clock read against 0.2 s. Its
  longest gap between reads was 2.2 s against 3.3 s.
