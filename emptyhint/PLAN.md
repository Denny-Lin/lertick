# Inspect BPF code generation for the empty-queue branch

In the partial-affinity PostgreSQL profile, over 99.99% of preferred
DSQ peeks returned NULL. Each NULL still needs the count check on
Linux 7.0. Try giving Clang the observed direction for this one
branch in `earliest_allowed()`. The condition still evaluates
once. The hint does not change calls, count handling, or queue order.

Build F and the trial on GitHub's x86 and ARM images with the same
compiler and workspace settings. Save the object verified to be
embedded in each loader, the source diff, and the instruction and
relocation records for the particular function. Compare those
records before spending time on performance runs. If Clang emits
the same function on both builders, end this trial.

A changed branch layout or instruction sequence permits a paired
screen against F and EEVDF. A candidate would need to pass the
existing direct-source replays and one-to-eight-CPU affinity service
checks. Each of two guests would need at least ten of twelve TPS
pair wins and a median beyond its own F/F variation, without
repeatable CPU cost or tail latency regression. Native x86 and ARM
would check for a platform regression. No adoption follows from
code generation alone.
