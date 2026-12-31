# Offered wake selection at four and eight guest CPUs

Fixed `current` lowered PostgreSQL p99 and system CPU per transaction
on both eight-vCPU boots. The four-vCPU latency and CPU effects stayed within the
same-policy repeat bands. This reproduces the workload-specific
eight-vCPU result and gives no basis to change F's default.

Two four-vCPU GitHub hosts ran otherwise matching four- and eight-vCPU
guests in opposite boot order. Each guest ran one calibrated offered
rate in 32 windows, with 12 adjacent current/learn pairs, three F/F
repeat pairs and two EEVDF bookends. The same F executable
`592285a8669` and observer-off kernel `7a668c71d677` ran throughout.
The possible and online masks and PostgreSQL affinity covered all
CPUs in each boot. All 128 windows passed raw checks, all nine
sched_ext event deltas were zero in the 120 Lertick windows, and all completed and reported rates
were within 0.45% of the target.

| Fixed current relative to learn | Runner 1, 4 vCPU | Runner 2, 4 vCPU | Runner 1, 8 vCPU | Runner 2, 8 vCPU |
| --- | ---: | ---: | ---: | ---: |
| Offered TPS | 18,000 | 18,000 | 15,000 | 14,000 |
| p99 | −12.08% | −20.92% | −45.82% | −45.47% |
| p99 lower | 7/12 | 7/12 | 12/12 | 12/12 |
| p99.9 | −13.63% | −23.10% | −40.60% | −43.12% |
| System CPU per transaction | +0.05% | +0.30% | −8.15% | −8.13% |
| Busy CPU per transaction | +0.46% | +0.17% | −4.86% | −3.43% |
| Successful learned idle searches per transaction | 0.02885 | 0.02912 | 0.14543 | 0.14884 |

At eight vCPUs both tail percentiles and both lag percentiles were
lower in 24/24 pairs and beyond the F/F range on both hosts. The
pooled p99 and p99.9 schedule lag reductions were 50.66% and 47.05%.
System CPU fell in 24/24 pairs and both median reductions were larger
than the greatest change in the corresponding F/F pairs. Busy CPU
improved at the median on both hosts, within F/F variation on one.
Four-vCPU p99 F/F differences reached 30.34% and 46.80%, and p99.9
reached 44.47% and 97.23%.

The calibration set a separate rate per boot. Guest width, application
affinity width, calibrated TPS and oversubscription differ together.
Measured CPU and steal are guest-wide, and pgbench's total latency
includes client schedule lag. The results are specific to these
nested guests and their offered workloads.

[Raw runs and artifacts](https://github.com/Denny-Lin/lertick/actions/runs/52987473340).
