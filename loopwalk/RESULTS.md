# Preferred queue traversal with the BPF loop helper

Keep F. The `bpf_loop()` version preserved the tested traversal and
worker service. It came out ahead in 8 of 24 guest throughput pairs.
Its pooled PostgreSQL change was −0.70%.

[GitHub Actions run 52970167075](https://github.com/Denny-Lin/lertick/actions/runs/52970167075)
tested `1bd77606cb0eaf3d4f838334cd943784201777fe`. The baseline BPF
source SHA-256 was
`de552c3acc8bf143c64eebe98b71598ea794560786c3b19c4d5178fdd299f890`
and the generated trial was
`d1e6865e69e73fcd37c1d414d2b8437c306899a5b0a80ad4909b431f843cb687`.
Each row uses adjacent paired windows, balanced in order, against F.
EEVDF ran at each end with sched_ext disabled. Changes are medians
of paired log ratios converted to percentages. F/F is the largest
absolute log change converted the same way. Lower CPU or latency
is better.

| Environment | Faster TPS pairs | TPS | F/F | Busy CPU/tx | p99 | p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Native, 2 allowed | 10/16 | +0.34% | 1.84% | −0.85% | −0.53% | +2.50% |
| Native, 4 allowed | 4/16 | −0.57% | 2.30% | +0.62% | +0.02% | −1.00% |
| Guest 1, 4 of 8 | 6/12 | +0.09% | 7.09% | −0.09% | −1.32% | +12.50% |
| Guest 2, 4 of 8 | 2/12 | −1.04% | 3.17% | +0.96% | −0.46% | −3.46% |
| Guests pooled | 8/24 | −0.70% | — | +0.61% | −1.32% | −0.68% |

There were 96 native and 64 guest PostgreSQL windows. Native x86-64
and AArch64 each had two allocations. The guests used eight scheduler
vCPUs on four-vCPU hosted runners, with server and client affinity on
CPUs 0–3. Native four-CPU medians fell on three of four allocations.
The largest decrease was −3.22% on AArch64. Guest system CPU per
transaction rose 1.77% pooled. Both guests missed the
[predeclared throughput gate](PLAN.md) of ten wins in twelve pairs
and a median beyond each guest's F/F variation.

All 80 loaded native PG rows held the nine observed scheduler events
constant between readiness and the end of measurement. The guest
driver sampled those counters cumulatively before normal unload,
after warm-up and measurement. A few bypass dispatches, default
slice refills, or keep-last events appeared in both arms. The
activation counts and durations are consistent with kernel startup
bypass. The guest snapshots alone cannot locate each event. Removing
pairs with any of those three counts leaves +1.38% (2 pairs) and
−1.04% (10 pairs). Both rows remain in the primary results. [Linux
v7.0 startup bypass](https://github.com/torvalds/linux/blob/v7.0/kernel/sched/ext.c#L5170-L5281)

## Service and ordering

The same native source replay outputs matched for both builds. The
direct preferred-queue test exercised 49,536 cases per build or
fallback mode across 1–128 CPU ID slots. It checked own-queue-first
visitation, remote ordering, ties and unsure reads. Both a skipped
last ID and a missing fallback failed the designated check.

All 1,296 worker records in 96 service windows had positive CPU
time. Both guests ran matching allowed masks from one to eight CPUs
with equal and mixed nice values under F, the trial and EEVDF.
For F and the trial, the lowest weighted share ratios across all
masks and both guests were 98.632% and 98.566%. The longest work
gaps across those windows were 64.934 ms and 58.446 ms. In the worst
matching share comparison the trial fell 0.259 percentage points
at seven equal-weight CPUs. A work gap includes time the guest
could not run on its host. These windows test service and shares for
the recorded masks. Physical eight-core timing and behavior under
arbitrary affinity changes remain unmeasured here.
