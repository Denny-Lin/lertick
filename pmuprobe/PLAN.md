# Check whether hardware counter evidence is available

The PostgreSQL software profiles cannot attribute samples reliably to
IRQ-masked code or separate extra instructions from extra stalls. Check
whether disposable GitHub hosts and their nested guests can count hardware
cycles, instructions, cache references, and cache misses. This short probe
uses synthetic counter exercise only. It neither runs PostgreSQL nor
attaches a scheduler.

Use two four-vCPU x86 hosted allocations. Each boots the checked kernel
artifact from run 53019316359 with eight guest vCPUs and the same KVM CPU
model as the diagnostic experiment. Check CPUs 0–3 in each environment.
Open each event separately in user-only and kernel-only mode. A counter
must return a nonzero value and at least 99.5% running coverage to be
reported usable. Enabled time must agree with the independent monotonic
clock within 25%, and the bracket must last at least one millisecond.
Preserve CPU model, CPU IDs, raw timings and open errors for both filters.
Filter support here means the configured event returned a covered count.
An open error records the environment's capability and errno. Workload
comparisons require measured counts.

If the workload CPUs have supported events, plan a separate paired
counter test at the same PostgreSQL settings. Per-event capability here
cannot establish coverage for grouped counters under that workload.
Retain clean timing windows, report physical event meanings separately
by CPU model, and preserve whole-guest CPU accounting for comparisons.
