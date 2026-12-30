# Cost of failed remote task moves

The bulk of the sampled failure time on CPUs 0–3 of eight vCPUs was inside the kernel move. Waiting for the source runqueue lock was the largest directly identified lock component. The departure check also reduced the profiled failure count in a paired diagnostic. The uninstrumented benchmark did not find a repeatable throughput gain.

## From iterator setup to cleanup

[Eight-vCPU timing](https://github.com/Denny-Lin/lertick/actions/runs/52813963964) and [native x86-64 cross-check](https://github.com/Denny-Lin/lertick/actions/runs/52815772685). Unchanged F and its sampled timing copy used pgbench select-only at scale 10 with 16 clients and four threads. The client and server were pinned to CPUs 0–3 of eight in KVM, and to CPUs 0–1 of four on the native runner. The stage copy samples one call in 32 and uses the same iterator operations and kernel move. The table shows microseconds per sampled failed remote move.

| Environment | Window | Samples | Iterator setup and first task | Eligibility | Kernel move | Destroy iterator | Total |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 8-vCPU guest, 4 allowed | 2-phases | 4949 | 0.342 | 0.132 | 3.452 | 0.201 | 4.128 |
| 8-vCPU guest, 4 allowed | 3-phases | 5278 | 0.362 | 0.121 | 3.298 | 0.223 | 4.004 |
| Native x86-64, 2 allowed | 2-phases | 3158 | 0.216 | 0.073 | 2.040 | 0.111 | 2.439 |
| Native x86-64, 2 allowed | 3-phases | 3032 | 0.234 | 0.077 | 2.030 | 0.104 | 2.446 |

The timing copy records elapsed time and includes timestamp overhead. The stage runs and the lock profiles below used separate runner allocations, so compare the proportions within each test. Avoid subtracting the two tables from each other.

## Within the failed kernel call

[Native lock profiles](https://github.com/Denny-Lin/lertick/actions/runs/52815437794) and [8-vCPU lock profile](https://github.com/Denny-Lin/lertick/actions/runs/52815437924). On Linux 7.0, the move changes from the dispatch CPU’s runqueue lock to the task’s runqueue lock, takes the source DSQ lock, and checks whether the task still belongs to the queue. The failure path drops those locks and reacquires the dispatch CPU’s runqueue lock. [Linux v7.0 source](https://github.com/torvalds/linux/blob/v7.0/kernel/sched/ext.c#L6101-L6187)

The [raw contention tracepoints](move.bt) account for elapsed time between contention begin and end, by lock address. The unknown column is contention on an address that could not be classified. The residual includes uncontended operations, work before the tracepoint, probe overhead and possible host delays. The membership field is observed inside the entry probe after setting up a sample, so the task can leave during that setup. The probes leave the residual unattributed. Traced and untraced F windows ran in counterbalanced order to expose probe disturbance.

| Environment | Window | Failures sampled | Mean elapsed | Source rq wait | Dispatch rq wait | Source DSQ wait | Unknown lock | Residual | Source DSQ differs inside entry probe |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ubuntu-26.04-arm | pg1-01-T | 333 | 2.004 µs | 0.0% | 0.0% | 0.0% | 0.0% | 100.0% | 36.6% |
| ubuntu-26.04-arm | pg1-02-T | 351 | 2.327 µs | 0.1% | 0.0% | 0.0% | 0.0% | 99.9% | 38.5% |
| ubuntu-26.04-arm | pg3-00-T | 1512 | 1.776 µs | 2.5% | 0.0% | 0.0% | 0.0% | 97.5% | 41.4% |
| ubuntu-26.04-arm | pg3-03-T | 1428 | 1.443 µs | 2.2% | 0.1% | 0.0% | 0.0% | 97.7% | 48.9% |
| ubuntu-26.04 | pg1-01-T | 1898 | 0.921 µs | 9.8% | 0.0% | 0.0% | 0.0% | 90.2% | 94.6% |
| ubuntu-26.04 | pg1-02-T | 2036 | 0.926 µs | 10.3% | 0.0% | 0.0% | 0.0% | 89.7% | 93.7% |
| ubuntu-26.04 | pg3-00-T | 1318 | 2.052 µs | 22.6% | 0.1% | 0.2% | 4.0% | 73.1% | 69.8% |
| ubuntu-26.04 | pg3-03-T | 1281 | 1.944 µs | 22.5% | 0.1% | 0.2% | 3.7% | 73.5% | 70.3% |
| 8-vCPU guest | 2-T | 4834 | 3.263 µs | 33.3% | 1.4% | 0.7% | 6.6% | 58.1% | 66.6% |
| 8-vCPU guest | 3-T | 5080 | 3.176 µs | 30.1% | 2.0% | 0.9% | 6.4% | 60.7% | 66.0% |

The source rq was the largest identified wait on x86 and in KVM. The source DSQ accounted for less than 1% in the two final KVM windows. The ARM64 profiles attributed only a small fraction to the recorded waits. The totals do not establish what occupied the residual.

## Uninstrumented departure check

The [experimental change](../bench/candidate.py) uses the original locked iterator and eligibility checks, then checks whether its task is still on the same DSQ before calling the kernel. An observed departure forces the existing rescan. A later enqueue of the task has a sequence after the original iterator’s cutoff within the kernel’s usual sequence window. Cases missed by the extra read still use the original kernel checks.

| Environment | Faster pairs | Median TPS | Largest F repeat | CPU/tx | p99 | p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Native, 2 allowed | 9/16 | +0.05% | 1.07% | -0.13% | +0.24% | -0.65% |
| Native, 4 allowed | 7/16 | -0.30% | 1.97% | +0.40% | -0.18% | -0.13% |
| 8-vCPU guest, 4 allowed | 4/12 | -0.24% | 1.08% | +0.16% | +0.39% | -0.32% |

The original x86-64 repeat 2 stopped during package setup and contributed no measurement. Its [replacement](https://github.com/Denny-Lin/lertick/actions/runs/52814277851) passed on another runner. The [original comparison](https://github.com/Denny-Lin/lertick/actions/runs/52812406202) retained EEVDF bookends. In the guest, excluding pairs with final bypass, default-refill or keep-last events left eight pairs with a +0.07% median TPS change. Those counters cover the load and warm-up as well as the timed window.

The 48 service windows recorded 648 worker results across F, the candidate and EEVDF. Every worker had positive CPU service. On the eight-CPU equal-weight mask, the minimum/maximum weighted-service ratio moved from 99.676% to 98.900%. Across all masks the longest progress gap was 51.045 ms for F and 47.042 ms for the candidate. The test used equal and mixed weights and common masks allowing 1–8 CPUs. A progress gap includes virtualization delays.

Extracted-source replays kept the service and charging outputs identical. Ten direct move cases covered task departure, reenqueue, a loss after the extra check, the key cutoff, affinity and migration. Expecting the extra check with the original source failed at the kernel-call-count check. The kernel sequence and locking semantics remain in the real kfunc.

## Same-run check of calls avoided

[Instrumented reference and guard](https://github.com/Denny-Lin/lertick/actions/runs/52816254972). These windows check the mechanism and do not decide throughput.

| Arm | Window | Remote calls per transaction | Estimated failed remote calls per transaction | Failed kernel µs per transaction | Source DSQ differs inside probe |
| --- | --- | ---: | ---: | ---: | ---: |
| base | 1-base | 0.518 | 0.160 | 0.137 | 68.0% |
| departed | 2-departed | 0.496 | 0.144 | 0.123 | 64.0% |
| departed | 3-departed | 0.493 | 0.123 | 0.109 | 59.3% |
| base | 4-base | 0.498 | 0.146 | 0.139 | 61.7% |

In the two x86-64 pairs the departure guard reduced the sampled failure rate per transaction by 9.5% and 15.8%. Under F, a failed call whose task had already left when the entry probe read it took 0.37–0.42 µs on average. Other failures took 1.82–1.88 µs. The probe can widen the interval between the BPF guard and the membership read. Its remaining departed samples cannot be treated as misses at the BPF guard. The uninstrumented pairs determine the performance result.

Only the validated trace run appears in the timing tables. Earlier attempts found runner-specific probe availability, bpftrace argument typing and one invalid pre-lock membership counter. The signed values from the invalid counter were discarded. The corrected trace used integer membership flags and matched every elapsed-time total to its component sums. [Probe arguments](https://bpftrace.org/docs/release_025/language#rawtracepoint) and [per-CPU addresses](https://bpftrace.org/docs/release_025/stdlib#percpu_kaddr).

[Raw timing totals](timings.tsv) and [per-pair benchmark shifts](pairs.tsv). The scheduler remains F.
