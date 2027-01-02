# scx_lertick

An experimental Linux scheduler built on [sched_ext](https://github.com/sched-ext/scx).

## Overview

- **Base:** A fixed time slice (1 ms by default), with weighted
  virtual-time accounting and queue ordering. All three wakeup modes
  use the same rules. Fairness rests on the base without a periodic
  starvation guard.
- **Learning:** On eligible synchronous wakeups, the default policy
  learns whether to try an idle CPU first from the waker's voluntary
  context switches. The same binary offers two fixed choices for
  comparison.

| Mode | Policy | Eligible synchronous wakeup |
| --- | --- | --- |
| `learn` | Learned, default | Learns whether to try an idle CPU first. |
| `current` | Fixed | Suggests the CPU handling the wakeup. |
| `idle` | Fixed | Tries an idle CPU first, then falls back to the CPU handling the wakeup. |

See [scheduler design](docs/design.md) for eligibility, accounting and
queue ordering.

## Build and run

Requires Linux 6.19 or later with sched_ext. Use the build dependencies
listed in the [scx installation guide](https://github.com/sched-ext/scx/blob/main/INSTALL.md).
This repository contains the scheduler directory. Build it in the scx
workspace as shown below.

```sh
git clone -b scx_lertick https://github.com/Denny-Lin/scx.git
cd scx
cargo build --locked --release -p scx_lertick
sudo target/release/scx_lertick
```

Pass `--select-cpu current` or `--select-cpu idle` to select a fixed
mode. Ctrl-C returns tasks to the kernel's own scheduler.

The scheduler is proposed in [sched-ext/scx#3994](https://github.com/sched-ext/scx/pull/3994).
The earlier design and installer are on the [old-version branch](https://github.com/Denny-Lin/lertick/tree/old-version).

## Typical Use Case

Server workloads with frequent synchronous wakeups, such as PostgreSQL
with many clients on the same machine.

## Results

After checking fair CPU shares and continued progress, compare mixed
workloads first by how long runnable tasks wait, then by throughput and
CPU cost per job. For PostgreSQL, check p99 and p99.9 at the same load,
then throughput within the latency target and CPU time per transaction.

Before the final rebase, one 8-vCPU arm64 VM ran 12 paired PostgreSQL
rounds alternating read-only and read-write transactions. Median paired
throughput with `learn` was 2.50% higher than fixed `idle` and 6.37% higher
than fixed `current`.
Read-write p99 exceeded the preset limit against `current`.

In a separate read-only PostgreSQL comparison run directly on two
four-vCPU GitHub runners, `scx_lertick` in its default `learn` mode had
7.2% and 16.8% lower throughput than EEVDF. Tail latency varied by runner. See
[validation](docs/validation.md) for the four-vCPU results, the separate
arm64 VM results and fairness checks.

## Development

- **Base:** Improve PostgreSQL throughput and CPU cost under full and
  partial CPU affinity. Separately, test whether adapting selected fixed
  settings can reduce manual tuning while preserving the fairness rules.
- **Learning:** Improve read-write tail latency against fixed `current`,
  try different learning methods and evaluate additional choices one at a
  time against fixed alternatives on the same base.

## Production Ready?

This is for testing. Fairness checks covered 1–8 vCPUs on one arm64 VM
with Linux 7.0. Larger configurations still need validation.
The scheduler does not apply cgroup weights.

[Documentation index](docs/README.md)
