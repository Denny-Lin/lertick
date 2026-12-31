# Observe an empty preferred group once

The existing Linux 7.0 peek and count cost about 0.9–1.1 µs per
completed transaction in the pinned PostgreSQL profile. The previous
combined kfunc removed one hash lookup per miss and did not reach the
throughput gate. This experiment tests whether one coherent observation
of an entirely empty preferred group avoids enough dispatch work to
make a repeatable difference. Any nonempty group uses the original
scan, even if most of its queues are empty.
[Queue timings](https://github.com/Denny-Lin/lertick/actions/runs/52958510681).

## Safety and scope

The new kfuncs exist only in a disposable diagnostic Linux v7.0 build.
The candidate registers exactly the preferred DSQ range at the end of
its init callback. Each member is claimed while locked and must be empty.
A failed claim aborts attachment. The kernel exposes the group result
only after successful init. Each increment precedes publishing the first
task, and each decrement follows removing the last task and its head.
The same DSQ lock serializes its increments and decrements. Runtime DSQ
destruction or reuse of a registered instance is rejected. Scheduler
teardown can reclaim them.

The BPF scan checks the group where it would otherwise read the first
preferred DSQ. On a positive empty result it calls the same `weigh_head()`
with the same empty values. A possibly busy or unsupported group uses
F's head checks, order, last-try retries and shift logic. Affinity, keys,
charge and wakeup policy are unchanged. A task can arrive just after the
new observation, as it could after its DSQ was read by the original
scan. Exact decisions can differ when enqueue races the observation.
On kernels without both optional helpers, and above 64 CPU IDs, the
original path remains available. The main workload uses eight CPU IDs;
the kernel fixture checks the 64 and 65 CPU ID cases.

## Evidence and gates

- Two hosted x86 allocations. Each uses an eight-vCPU disposable guest
  with the same image for F, trial and EEVDF. F's BPF SHA-256 is pinned
  and its source remains byte-identical. Verify the loader digest and
  kfunc linkage in every loaded window. Keep EEVDF with sched_ext disabled.
- Read-only PostgreSQL 18, scale 10, 16 clients, four client threads,
  CPU mask 0–3. Each allocation runs 12 counterbalanced adjacent pairs,
  three F/F controls and EEVDF bookends, with untraced 30-second windows.
  Require at least 10/12 throughput wins on each, a median improvement
  beyond the same-runner F/F variation on each, and at least 3% pooled.
  Hold the candidate if either p99 or p99.9 has 10/12 higher paired
  values or a positive median above the same-runner F/F variation on
  either allocation. Record CPU per transaction and guest steal.
  Report absolute TPS and both tails beside the two EEVDF bookends as
  context. Same-runner controls estimate a repeat scale.
- Use a separate guest on each allocation for equal and mixed 1–8 CPU
  masks and dynamic affinity changes. Each worker must record progress.
  Preserve per-window shares and longest progress gaps. The extracted
  source replay checks the `prev` shift and exact read order when the
  group is active. Wrong results must hit their designated assertions.
- Screen all eight CPUs allowed using the same binaries and kernel,
  with six-second pairs. Any repeatable throughput, CPU or tail cost in
  this screen requires confirmation before claiming a net benefit. This
  arm tests the cost of maintaining group occupancy when preferred DSQs
  are used. The short screen cannot qualify the candidate by itself.

Even a passing result would apply to the experimental kernel. This
workflow measures a mechanism and does not change the product kernel ABI.
