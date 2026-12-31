# Source runqueue timings under two host affinity modes

In the pinned boots, the source-lock times were slightly shorter
per failed remote move on both runners. The costs per
transaction and clean throughput went in opposite directions. This
experiment provides no repeatable application gain from pinning.

Replica 1 ran the free boot first in the
[original job](https://github.com/Denny-Lin/lertick/actions/runs/52957257540/job/163961178919).
Replica 2 ran the pinned boot first in
[the retry](https://github.com/Denny-Lin/lertick/actions/runs/52960250336/job/163971083790).
The original replica 2 stopped at F loading in row 14 of its free boot.
Its partial data is excluded from the comparisons. The retry extends
the load readiness wait and retains the same workload, F executable,
observer kernel and timed protocol.

All 64 windows used the same Linux 7.0 observer kernel image.
All F windows used the same live build. The two boots per runner
used a single initramfs and matched its live
binary and guest affinity checks. QEMU vCPU threads were verified
before each boot continued. Each of guest CPUs 0–3, the PostgreSQL
affinity set, mapped to a distinct host CPU in the pinned boot.
Guest CPUs 4–7 shared those same four host CPUs. Each boot ran four
clean and four instrumented F windows, and corresponding EEVDF
windows. All used the same read-only workload for 30 seconds.

| Median over applicable F windows | Runner 1 free → pinned | Runner 2 free → pinned |
| --- | ---: | ---: |
| Failed remote source lock, µs/call | 2.045 → 1.960 | 1.735 → 1.728 |
| Failed remote source lock, µs/transaction | 0.3930 → 0.3526 | 0.6608 → 0.6629 |
| Failed remote moves per transaction | 0.1927 → 0.1792 | 0.3820 → 0.3856 |
| Inclusive DSQ move, µs/transaction | 2.323 → 2.291 | 2.926 → 2.922 |
| Wake CPU changes per transaction | 0.8737 → 0.8735 | 0.8823 → 0.8826 |
| Dispatch CPU changes per transaction | 0.7421 → 0.7387 | 0.7983 → 0.7959 |
| Clean F TPS | 69,202 → 70,158 | 66,874 → 66,118 |
| Clean F guest system CPU, µs/transaction | 16.9036 → 16.4022 | 21.1631 → 21.0506 |
| Clean F visible guest steal, µs/transaction | 0.802 → 0.685 | 0.761 → 0.720 |
| Clean EEVDF TPS | 95,624 → 95,922 | 82,515 → 82,243 |

The source-lock estimates use the per-emitter clock calibration
and visible guest-steal correction. They include the uncontended
acquire and effects of instrumentation. The per-call estimate is
formed within each window before taking the median. One boot per
mode per runner leaves restart and host differences unresolved.
These KVM results do not establish behavior on dedicated bare
metal or a change to F's default policy.
