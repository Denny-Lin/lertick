# F optimization register

Before launching a job, look up the mechanism and the workload here.
Reuse an existing result when both match. A repeat needs an explicit
reason, such as an invalid job, a missing control, a new workload, or a
change that removes a measured cost by a different mechanism. Add the
source revision, experiment plan and result or stopping reason to the
register. Keep invalid runs and failed variants in the raw evidence.

The target comparison is unchanged F on 4 of 8 guest CPUs, with a
same-kernel EEVDF reference. Unless the mechanism or decision notes
another workload, the candidate comparisons below include that target.
Performance and service are separate gates. A replay or service pass
does not qualify an otherwise inconclusive gain.

The current batch advances only when throughput, p99 and p99.9 improve
on both allocations. A tie does not count as an improvement. Keep F and
end the batch if no candidate clears the three measurements.

| Direction | Mechanism or variant | Decision | Evidence |
| --- | --- | --- | --- |
| Remote move | Local head iterator shortcut (`move`) | No repeatable gain | [Paired results](https://github.com/Denny-Lin/lertick/blob/be3f912/bench/RESULTS.md) |
| Remote move | Snapshot expected head across iterator setup | +0.29% pooled TPS in the sustained comparison, within 1.65% F/F variation | [Short](https://github.com/Denny-Lin/lertick/actions/runs/52805450796), [sustained](https://github.com/Denny-Lin/lertick/actions/runs/52848047374) |
| Remote move | Skip a head already known to have left (`departed`) | Fewer known failures in sampled pairs, no repeatable throughput gain | [Candidate and timing](https://github.com/Denny-Lin/lertick/blob/be3f912/remote/RESULTS.md) |
| Remote move | Shorter encoding for the same local destination DSQ | Opposite throughput directions across guests | [Paired run](https://github.com/Denny-Lin/lertick/actions/runs/52949208059) |
| Remote move | Kernel early unlink while already holding source DSQ lock (`84a0d325`) | Lower measured DSQ wait for successful moves. No consistent PG or hackbench gain. | [PG](https://github.com/Denny-Lin/lertick/actions/runs/52837761060), [hackbench](https://github.com/Denny-Lin/lertick/actions/runs/52842122389) |
| Dispatch scan | Remote preferred-queue tie order | Service cases pass, all-8-CPU PG performance gate missed | [Paired run](https://github.com/Denny-Lin/lertick/actions/runs/52988467525) |
| Dispatch scan | Unroll the original outer scan loop | Verifier rejected the build on both architectures | [Load attempt](https://github.com/Denny-Lin/lertick/actions/runs/52766538490) |
| Dispatch scan | Preferred order without duplicated iteration (`prefwalk`) | Below F/F variation | [Paired run](https://github.com/Denny-Lin/lertick/actions/runs/52805450796) |
| Dispatch scan | Bounded visible-word loop (`wordloop`) | Verifier rejected the build | [Load attempt](https://github.com/Denny-Lin/lertick/actions/runs/52805289035) |
| Dispatch scan | Separate scan helper without a scalar return | Verifier rejected the build | [Load attempt](https://github.com/Denny-Lin/lertick/actions/runs/52805990596) |
| Dispatch scan | Separate scan helper with a scalar return (`splitwalk`) | Gain below F/F variation, one mixed-weight service gap increased | [Paired run](https://github.com/Denny-Lin/lertick/actions/runs/52807036477) |
| Dispatch scan | Check local preferred-queue count before peeking (`owner`) | No repeatable gain | [Paired results](https://github.com/Denny-Lin/lertick/blob/be3f912/bench/RESULTS.md) |
| Dispatch scan | Group up to four consecutive CPU IDs in the scan (`blockwalk`) | Replay passed, verifier rejected the build on both architectures | [Plan and load result](https://github.com/Denny-Lin/lertick/blob/be3f912/rqwait/PLAN.md) |
| Dispatch scan | Verify the grouped scan separately (`blockcall`) | No repeatable throughput win across allocations | [Results](https://github.com/Denny-Lin/lertick/blob/be3f912/rqwait/RESULTS.md) |
| Dispatch scan | Scan result storage and shift state reuse (`foundarg`, `stackkey`, `shiftarg`) | None cleared the combined throughput, noise and tail gates | [Results by variant](https://github.com/Denny-Lin/lertick/blob/be3f912/rqwait/RESULTS.md) |
| Dispatch scan | Remove ARM read-barrier stack write-back (`barrierreg`) | Below the ARM and overall gates | [Paired results](https://github.com/Denny-Lin/lertick/actions/runs/52836678620) |
| Dispatch scan | One lookup for peek and miss count | +1.24% pooled TPS, 9/12 faster on each guest, below gate | [Paired run](https://github.com/Denny-Lin/lertick/actions/runs/52961853135) |
| Dispatch scan | Stock v7.1 direct peek versus a miss count | No repeatable benefit from changing F | [Paired run](https://github.com/Denny-Lin/lertick/actions/runs/52966000296) |
| Dispatch scan | `bpf_loop()` over preferred queues | −0.70% pooled TPS | [Paired run](https://github.com/Denny-Lin/lertick/actions/runs/52970167075) |
| Dispatch scan | Branch likelihood hint for empty DSQ | Executable BPF identical, workload unnecessary | [Object comparison](https://github.com/Denny-Lin/lertick/actions/runs/52972740136) |
| Dispatch scan | Open-coded four-attempt dispatch loop | Fewer instructions, −0.49% pooled TPS | [Paired run](https://github.com/Denny-Lin/lertick/actions/runs/52974580029) |
| Dispatch scan | One live whole-group empty observation | Keep F. TPS +1.88% and +1.49%. The first gain was inside F/F variation, and p99.9 changed −3.99% and +71.35%. No confirmation run. | [Plan](https://github.com/Denny-Lin/lertick/blob/4f620565a9dd159c146daa319f08ea9d4f43f255/dsqempty/PLAN.md), [paired run](https://github.com/Denny-Lin/lertick/actions/runs/53032212274) |
| Affinity lookup | Cached mask membership with current progress (`progress`) | No repeatable gain | [Paired results](https://github.com/Denny-Lin/lertick/blob/be3f912/bench/RESULTS.md) |
| Affinity lookup | First slot outside the numeric iterator | Below the sustained-pair gate | [Paired run](https://github.com/Denny-Lin/lertick/actions/runs/52976301239), [native ARM replacement](https://github.com/Denny-Lin/lertick/actions/runs/52980173868) |
| Affinity lookup | Reuse validated CPU ID bound | Removing calls did not yield a repeatable effect | [Paired run](https://github.com/Denny-Lin/lertick/actions/runs/52984075011) |
| Affinity lookup | Read one CPU-mask word directly during dispatch | Gains within F/F variation | [Paired run](https://github.com/Denny-Lin/lertick/actions/runs/52991052239) |
| Affinity lookup | Exact mask reuse during enqueue and enable | +0.15% and +0.32% TPS inside F/F, 1–8 CPU service checks pass | [Paired run](https://github.com/Denny-Lin/lertick/actions/runs/53025023784) |
| Wake CPU selection | Retain task's prior CPU under partial affinity | Throughput gate missed, pooled system CPU cost rose | [Paired run](https://github.com/Denny-Lin/lertick/actions/runs/52947310363) |
| Wake CPU selection | Ordinary idle search without partial-mask sync hint | Throughput gate missed | [Paired run](https://github.com/Denny-Lin/lertick/actions/runs/52953922964) |
| Wake CPU selection | Fixed `current` versus F default `learn`, unthrottled PG on all 8 CPUs | Fixed mode missed screening gate | [Paired run](https://github.com/Denny-Lin/lertick/actions/runs/52960275360) |
| Wake CPU selection | Same two modes with rate-limited PG on fully allowed four- and eight-vCPU guests | At 12,000 offered TPS, fixed `current` cut p99 by about 33% and 39% and system CPU/tx by 8.7% and 10.7% on the eight-vCPU guests. The separate four-vCPU guests had no comparable gain. Keep the default. | [Common rate](https://github.com/Denny-Lin/lertick/blob/93aa6f5/schedselect/COMMON-RESULTS.md), [23k/24k screen](https://github.com/Denny-Lin/lertick/blob/5d4593a/schedselect/OFFERED-RESULTS.md), [per-boot rates](https://github.com/Denny-Lin/lertick/blob/5f3279d/schedselect/WIDTH-RESULTS.md) |
| Wake CPU selection | Fixed `idle` and `current` versus learned, offered-rate PG on native x86 and ARM | Neither fixed mode passed on all four allocations | [Native comparison](https://github.com/Denny-Lin/lertick/actions/runs/52994358637) |
| CPU accounting | Reuse the state already read to charge execution (`chargearg`) | Within same-build throughput variation, tails mixed | [Paired results](https://github.com/Denny-Lin/lertick/actions/runs/52833310971) |
| Scan and CPU accounting | Combine dispatch result storage and shift reuse with `chargearg` (`mapreuse`) | Native and first guest effects inside F/F variation | [Paired results](https://github.com/Denny-Lin/lertick/actions/runs/52837431952), [replication](https://github.com/Denny-Lin/lertick/blob/be3f912/rqwait/RESULTS.md) |
| BPF code generation | Clang 20 `-Os` with byte-identical F source | Keep F. TPS −0.12% and +1.39%, within F/F variation. Neither allocation reached 10/12 throughput wins. | [GitHub run](https://github.com/Denny-Lin/lertick/actions/runs/53034196021) |
| BPF code generation | Clang 20 `-O3 -fno-unroll-loops` with byte-identical F source | Keep F. TPS −0.44% and −0.09%. The modest tail improvement on the first allocation did not repeat. | [GitHub run](https://github.com/Denny-Lin/lertick/actions/runs/53034196021) |
| BPF code generation | Clang 20 `-O1` with byte-identical F source | Keep F. TPS −0.27% and +0.30%, within F/F variation. p99 was higher on both allocations. | [Plan](https://github.com/Denny-Lin/lertick/blob/b4eea26f0b140a7fea2f0e8950d9ee47bb2800d7/codegen/PLAN.md), [GitHub run](https://github.com/Denny-Lin/lertick/actions/runs/53034196021) |

## Diagnostics and invalid measurements

| Direction | What was measured | Result and next decision | Evidence |
| --- | --- | --- | --- |
| Remote move | Success and failure separately, source-runqueue lock, added guest workers on CPUs 4–7, host vCPU affinity | Failed call costs more individually. Successful moves cost more in total. Early incompatibility explains little of source-lock time. Avoid another early check without new evidence. | [Outcome](https://github.com/Denny-Lin/lertick/blob/31adab5/schedroute/RESULTS.md), [source lock](https://github.com/Denny-Lin/lertick/blob/8f3a627/schedlock/RESULTS.md), [early incompatibility](https://github.com/Denny-Lin/lertick/actions/runs/52966674689), [pressure](https://github.com/Denny-Lin/lertick/blob/7e0fa61/schedlock/PRESSURE-RESULTS.md), [host affinity](https://github.com/Denny-Lin/lertick/blob/a8af7a8/schedlock/HOST-AFFINITY-RESULTS.md), [move by width](https://github.com/Denny-Lin/lertick/actions/runs/52976949456), [source lock by width](https://github.com/Denny-Lin/lertick/actions/runs/52981463754) |
| Dispatch scan | DSQ lookup/iterator and misses | Empty preferred-DSQ visits contribute measurable cost. Test the group only when its current emptiness is known. | [Breakdown](https://github.com/Denny-Lin/lertick/actions/runs/52958510681) |
| Wake CPU selection | Wake placement and dispatch migration separately, controlled offered rate and affinity width | Retaining the prior CPU lowered actual moves while clean TPS also fell. Offered-rate fixed `current` lowered failed-move and source-rq cost while actual CPU changes rose. | [Prior CPU](https://github.com/Denny-Lin/lertick/actions/runs/52951264170), [fixed current](https://github.com/Denny-Lin/lertick/actions/runs/52992410912), [hackbench](https://github.com/Denny-Lin/lertick/actions/runs/52968054909) |
| Wake CPU selection | Both CPU assignments in one wake, plus callback time | Recorded the wake and subsequent transfer separately on 4-of-8 PG. Kept the corresponding full-affinity timing in the registry. | [Origin counts](https://github.com/Denny-Lin/lertick/blob/1ad37da/schedorigin/RESULTS.md), [both assignments](https://github.com/Denny-Lin/lertick/blob/51d6c00/schedpath/RESULTS.md), [callback times](https://github.com/Denny-Lin/lertick/blob/73468ca/schedstage/RESULTS.md), [all CPUs](https://github.com/Denny-Lin/lertick/blob/77fae28/schedstage/ALL-CPUS-RESULTS.md) |
| Scheduler core | Software profiles and direct IRQ-off clocks | Four profiles rejected by their event audit. Clean timing and direct clocks show more cost in selection and full wake activation than in the initial rq lock. | [Profiles](https://github.com/Denny-Lin/lertick/actions/runs/53018000383), [clocks](https://github.com/Denny-Lin/lertick/actions/runs/53019316359) |
| Scheduler core | Earlier software-profile configurations | Rejected for symbol-tool startup/noise and perf throttle evidence. Retained separately from the four rejected windows in the final run. | [First](https://github.com/Denny-Lin/lertick/actions/runs/53015107373), [second](https://github.com/Denny-Lin/lertick/actions/runs/53016638309) |
| Scheduler core | Hardware PMU cycle/instruction attribution | Four allocations lack the first required PMU event. No timed workload in those jobs. | [PMU preflight](https://github.com/Denny-Lin/lertick/actions/runs/53026075761) |
| Scheduler core | EEVDF delayed-dequeue on/off | Reproduced the change in fair enqueue flags on both allocations. Clean TPS direction reversed across pairs. | [Run](https://github.com/Denny-Lin/lertick/actions/runs/53027882558) |

The [performance report](base-2026-12-31.md) gives the target workload,
quantitative results, and service coverage. All recordings have an
associated branch and source revision in the supporting reports or logs.
Both final batches completed. None of the four candidates improved TPS,
p99 and p99.9 reproducibly against F. The batch ended without a follow-up
run or a scheduler change.
