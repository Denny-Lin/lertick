# Reuse of the validated CPU ID bound

Keep F. This change removed ten generated calls to read the CPU ID
bound, and full throughput comparisons stayed within the overall
same-build variation or diverged by allocation. Both the x86-64
and ARM64 builds attached and detached. The compiler emitted 11
CPU ID bound call relocations in F and one in the candidate, in
`lertick_init`. The sparse CPU fixture and changed online mask
passed. Using possible CPU count as the bound failed the designated
wake-selection check. The ordinary replays agreed.

Each PostgreSQL measurement ran for 30 seconds. Changes are the
median paired log ratio converted to percent. The F/F column
converts the largest absolute log ratio of the planned F/F pairs.

| Context | CPUs allowed | Faster pairs | Median TPS | F/F |
| --- | ---: | ---: | ---: | ---: |
| Native x86-64 | 2 | 5/8 | +0.20% | 1.04% |
| Native x86-64 | 4 | 5/8 | +0.22% | 2.24% |
| Native ARM64 | 2 | 3/8 | −0.67% | 2.33% |
| Native ARM64 | 4 | 4/8 | −0.28% | 2.09% |
| Eight-vCPU guest 1 | 4 | 4/12 | −0.77% | 3.85% |
| Eight-vCPU guest 2 | 4 | 7/12 | +0.84% | 3.16% |

The ARM64 four-CPU medians were +2.57% and −2.52% on the two hosts.
The ARM64 allocations built the same sources but produced different
object and executable hashes. Live identities matched each job's
packaged executables. The source and the reported measurements do
not assign the throughput divergence to the artifact difference.
The x86-64 executables matched by arm across jobs.

Pooled guest change was −0.36% TPS, +0.37% busy CPU per transaction,
−0.20% system CPU per transaction and −1.16% p99.9. Guest 2's apparent
p99.9 decrease was sensitive to pairs with nonzero default-slice
refill, bypass dispatch or keep-last counters sampled before unload.
Restricting to the six pairs without those counts gave +0.31% p99.9.
The counters include activity outside the timed windows.

All 96 service windows completed and all 1,296 worker records showed
positive CPU time. The worst matching drop in minimum-to-maximum
weight-normalized CPU time was 0.78 percentage points on guest 1 and
0.41 on guest 2. Both occurred in the six-CPU mixed-weight mask.

[Smoke and sparse-ID replay](https://github.com/Denny-Lin/lertick/actions/runs/52983259358)
and [paired workload and service results](https://github.com/Denny-Lin/lertick/actions/runs/52984075011).
