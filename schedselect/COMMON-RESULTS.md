# Wake selection at the same offered rate on four and eight guest CPUs

At the same 12,000 TPS offered rate, fixed `current` again lowered
PostgreSQL tails and system CPU per transaction on the eight-vCPU
boots. The four-vCPU comparison did not clear the repeatability
criteria. These results support keeping the default and documenting
the tested workload where the existing fixed option helped.

Two four-vCPU hosted x86 allocations ran the four- and eight-vCPU
guests in opposite order. Each enabled its full guest CPU mask for
PostgreSQL, with the same F executable and observer-off kernel.
Each boot used one EEVDF calibration for the capacity check, then
32 measured 30-second windows with 12 balanced learn/current
pairs, three learn/learn controls and two EEVDF bookends. The
unthrottled EEVDF calibration ranged from 45,337 to 100,997 TPS,
so 12,000 TPS fit the preset headroom check everywhere. All
128 measured windows passed, with no failed or skipped transactions.
Actual TPS and completed transactions per declared second were
within 0.46% of the offer. All nine sched_ext event deltas were
zero in the 120 measured F windows.

| Fixed current relative to learn | Host 1, 4 vCPU | Host 2, 4 vCPU | Host 1, 8 vCPU | Host 2, 8 vCPU |
| --- | ---: | ---: | ---: | ---: |
| p99 | −1.55% | +0.59% | −33.27% | −38.80% |
| p99.9 | +10.67% | −4.84% | −35.49% | −36.93% |
| p99 schedule lag | −2.00% | +0.55% | −39.45% | −41.08% |
| p99.9 schedule lag | +0.66% | −5.27% | −40.24% | −41.41% |
| System CPU per transaction | −0.38% | −0.93% | −8.73% | −10.70% |
| Busy CPU per transaction | +0.03% | +0.09% | −3.21% | −7.39% |
| Pairs lower on both p99 and system CPU | 5/12 | 3/12 | 12/12 | 12/12 |
| Learn idle finds per transaction | 0.00329 | 0.00379 | 0.20932 | 0.11796 |

Percentage differences are paired log-ratio medians converted to
percent. Both eight-vCPU boots passed the joint p99 and system CPU
criteria and exceeded their F/F variation on those measures.
Four-vCPU tail and CPU differences were within F/F variation.
The eight-vCPU busy CPU reduction was within F/F variation on
host 1 and outside it on host 2.

The EEVDF calibration and bookends document headroom and context.
At eight vCPUs, bookend p99 was 17.0–17.7 ms on the first host
and 1.92–1.95 ms on the second. This is a large difference between
allocations at the same offered rate. Fixing offered TPS removes
one difference between widths. It leaves different relative load,
application affinity width, guest topology and vCPU oversubscription.
The PG tail includes client schedule lag. These results provide
no per-task wait bound or performance claim for dedicated machines.

[Raw runs and artifacts](https://github.com/Denny-Lin/lertick/actions/runs/52995314593).
