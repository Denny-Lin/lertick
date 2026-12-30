# Dispatch cost replication

Each trial starts from F (d57432d), built from the same scheduler sources.
Snapshot tests whether the stable-head check reduces repeated attempts to
move a task. Prefwalk removes the unused iteration for the CPU scanned first.
Wordloop replaces the numeric iterator over four visibility words with a
bounded C loop, retaining the iterator over set bits. The visibility words,
head checks, tie order, move cutoff and accounting rules are preserved.

Run each candidate twice on separately allocated Ubuntu 26.04 x86-64 and
AArch64 runners with PostgreSQL read-only pinned to CPUs 0–1 and 0–3.
In each case, compare four adjacent F/candidate pairs in balanced order,
an F repeat and two EEVDF windows. Each run keeps the original raw results.
Compare TPS, busy CPU per transaction, p99 and p99.9. Kernel-dependent wins
are reported separately. Use the median log ratio per runner and mask.

The test for a reproducible win on a given mask is positive TPS in all
four runner medians, a pooled median greater than the largest absolute F
repeat, and at least 12 of 16 faster pairs. Median CPU cost, p99 and p99.9
must not increase. Inspect scheduler events and steal time on outliers.

Before recommending a change, require successful extracted-source replays
with unchanged service and accounting and the specified negative controls.
Repeat the tests for service under equal and mixed weights on 1–8 CPUs
and confirm throughput on a guest with 8 vCPUs and PostgreSQL pinned to
CPUs 0–3. Candidate and baseline must pass independently. Keep results
exploratory if timing differences follow steal time or queue transitions
cannot be shown to preserve the base policy.

## Follow-up to the bounded-loop load failure

When wordloop failed to load with E2BIG on both architectures, isolate its
per-word scan in a BPF subprogram (splitwalk). Read each word once in the
original order and pass that value to the helper. The helper walks the same
set bits with the original skip, key, and retry comparisons. The masked word
index agrees with the four values passed by the caller. Use the same hosts,
pairing and service checks for this isolated follow-up.

The v7.0 BTF verifier requires a scalar return for a global BPF subprogram.
After the first splitwalk build failed with EINVAL, test the same helper
with an integer return. The caller still obtains the result in scan state.
Keep the first build's logs separately.
