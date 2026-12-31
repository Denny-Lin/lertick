# Reuse the affinity list during enqueue

The common wakeup path cost F an additional 1.26–1.50 µs per completed
transaction on two hosted allocations. Both activation frequency and
time per call were higher. Test whether removing repeated list lookups
reduces this cost during pinned PostgreSQL. The prior first-slot trial
removed the initial iterator but still looked up and checked the slot.

The candidate starts at F `d57432db2e20`. Cache a successful partial-list
lookup on a task only when the kernel's CPU ID span fits one 64-bit word
and CO-RE confirms that word's size. Use the full raw word as the lookup
key, including bits that select the low-byte probe start. The per-task
cache is one list ID in existing padding and one eight-byte word. A slot
returned successfully is immutable, as are the preceding slots known to
hold different masks. Read the current mask on each eligible enqueue or
enable while the task's own runqueue is locked. Other geometries, failed
lookups, missing storage and changed raw words follow the original
lookup. Keep the existing single-CPU, migration and all-possible rules
before the cache. Dispatch always uses the original lookup, including
after dropping and reacquiring its runqueue lock. Preserve key, shift,
charge, queue and move rules.

Compile the extracted-source replays for both builds on GitHub before
any benchmark. Check raw-byte aliases, mask changes, holes, publication
states, collisions, the 64/65 boundary and simulated narrower words.
The corrupted raw key, width guard and bypassed enqueue memo must
each fail its own check.
Use fresh eight-vCPU guests for equal and mixed workers with 1–8 allowed
CPUs. While each of F, the candidate and EEVDF is still selected, run four
workers changing among single, partial and full affinity masks. Require
each worker's 448 changes and checked wakeups to complete.

Use the existing 30-second read-only PostgreSQL comparisons, 12 paired
windows on each of two eight-vCPU guest allocations with CPUs 0–3 allowed,
and native x86-64 and ARM64 controls. Compare against same-guest F, F/F
repeat variation and EEVDF bookends. A candidate needs at least 10 of 12
guest pairs in the improving direction on each allocation and a median
throughput or CPU-per-transaction gain beyond its corresponding F/F
variation. Require no repeatable loss on the other metric or p99/p99.9,
and review worker service, share and maximum gap against baseline. Use
actual loader digests and retain negative and incomplete runs.
