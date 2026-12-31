# Try the first affinity slot without a numeric iterator

F starts its CPU-list hash walk at the low byte of the allowed mask.
On the contiguous 8-vCPU guest with server and client bound to CPUs
0–3, the common partial mask has its own first slot. F still sets
up, advances and destroys a numeric iterator for this lookup.
Enqueue and dispatch can do list lookups while holding a runqueue
lock. Avoiding that work may shorten that interval.

Move the first probe outside the loop. Its claim, mask compare
and publication sequence stay the same. Continue at offset 1
only after the old path would have continued, on a live slot
with a known different mask. Preserve wraparound, failed-claim
and unpublished behavior. Keep the dispatch queue scans and move
checks as before.

Compare both builds on the direct fairness replay and on partial
mask collisions that wrap 254 to 1 to 2. Check the barriers, exact
lookups, publication bits and stops on claimed or unreadable
slots. Require the restart-at-zero and unreadable-as-different
faults to fail independently. Record the compiled BPF instructions
and relocations for list_find. Try a short load on both architectures
before benchmarking.

If the check passes, time 30-second read-only PostgreSQL on two
hosted 4-of-8 vCPU guest allocations against F, F/F and EEVDF.
Check native x86-64 and AArch64 and run the 1–8 CPU worker masks.
The native four-CPU PG case also exercises all-CPU tasks, for
which the list lookup is bypassed. Require at least 10/12 faster
guest pairs on each allocation and a median outside its F/F
variation, without repeatable CPU cost or tail latency regression.
