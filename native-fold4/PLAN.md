# Ordinary full-four preferred-queue scan

The previous native-four timing identified ordinary dispatch as the
first place to inspect. On a topology with exactly four CPU IDs, remove
the numeric iterator around the three remote preferred-queue reads in
the first three attempts. The reads are the same local-first then
ascending remote sequence. An untrustworthy head still ends an ordinary
scan immediately. Each head follows the same validation and key/tie
comparison. The fourth attempt and generic topology loop are left in
place. A four-CPU allowed mask on a larger topology still uses the
generic loop.

Replay each exact source using the existing scheduler harness. Check
reads and winners for all current-CPU positions, full and sparse queue
occupancy, empty and untrustworthy heads, equal keys, age ties, fourth
attempts, and widths 1, 2, 3, 4, 5, 8, and 16. The duplicate-third-read
negative control must stop specifically on read order. Live worker
screens compare equal and mixed nice values with three (sparse mask)
and four CPUs allowed on each four-vCPU runner. Gate using a minimum
weighted CPU-time ratio of 95%, within three points of F, and worst
service gap at most 150 ms and at most twice F's plus 25 ms.

Two native GitHub allocations, no nested VM. In each, uninstrumented F
and the candidate run eight opposite-order pairs and four F/F controls.
PostgreSQL 18 select-only, scale 10, 16 clients, four threads and
20 measured seconds. Advance only if each allocation has at least
seven strict paired wins per metric and the median change beats its
largest same-arm absolute log ratio. TPS must rise and p99 and p99.9
must both fall. If this screening gate passes, confirm at equal
offered rate before treating the improvement as robust. A rejected
screen runs no follow-up performance batch.
