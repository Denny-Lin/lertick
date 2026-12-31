# Try a different iterator for preferred dispatch queues

F reads the dispatch CPU's preferred queue first, then reads the
other preferred queues in ascending CPU ID order. Leave this
ordering, head validation, last-try reread, list shift and move
alone. Replace the numeric iterator used for the remaining IDs
with the existing synchronous BPF loop helper. On Linux versions
which inline the helper, the fast path may use fewer kernel calls.
A callback and its saved registers can also cost more.

The loop uses the runtime CPU ID count, including sparse ID
spaces. The callback omits only the local queue already read.
The helper checks its flags and loop limit before invoking the
callback, so the original numeric traversal remains valid on a
negative return. Read the return as a signed 32-bit status to
cover how the verifier emits the inlined error. The callback stops
where the current preferred scan stops. No CPU count limit or new
scheduling decision is introduced.

The direct extracted-source test checks 1–128 simulated CPU IDs,
including every local position, exact read order, equal keys,
age, and both uncertain-head outcomes. Compare F with the trial
on normal, signed-error and zero-extended-error paths. Omitting
the last ID and disabling the fallback must fail their respective tests.
Keep the existing adverse-learning replay and live affinity
service checks for all widths from one through eight.

Screen clean PostgreSQL against F and EEVDF on two hosted guest
allocations and on the existing x86 and ARM native matrix. A
sustained confirmation needs each guest to win at least ten of
twelve pairs with median TPS beyond its same-F variation,
without repeatable busy CPU or latency regression. The source
must load on both architectures. Preserve F if the checks or
the performance gate fail.

[Linux v7.0 helper semantics](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/kernel/bpf/bpf_iter.c#L727-L751)
and [verifier inlining](https://github.com/torvalds/linux/blob/v7.0/kernel/bpf/verifier.c).
