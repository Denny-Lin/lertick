# Check the dispatch affinity bit directly on one-word masks

Dispatch checks task affinity when reading a trusted nonempty head
and before a move. On a 64-bit kernel with every CPU ID below 64,
test the same bit of the same mask directly. Keep the kernel helper
for larger ID spaces, invalid IDs and kernels with narrower mask
words. Use the loader's CPU ID bound, which F already verifies
against the kernel in init.

Keep the key and head verification ahead of the affinity check,
and the migration-disabled read after it. Preserve the short
circuit, original read barriers and core move checks. The experiment
changes the implementation of the same eligibility predicate.

Require the boundary and fallback C checks and their controls,
existing direct replays, and native x86-64 and ARM64 build and
attach checks. Inspect the generated instructions before running
any performance comparison. The fixture's simulated 32-bit word
only checks which branch is taken.

[Kernel mask helper](https://github.com/torvalds/linux/blob/v7.0/kernel/bpf/cpumask.c#L186-L201).
