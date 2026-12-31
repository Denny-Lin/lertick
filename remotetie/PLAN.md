# Spread exact remote preferred-queue ties

Failed remote moves spent most of their measured time acquiring the
source runqueue. Test whether dispatchers choosing less often from
the same queue on an exact tie reduce conflicting attempts.

Keep the original DSQ read order, comparison key, runnable jiffy,
current CPU's own queue priority, list shifts, eligibility, move
validation and fourth-try handling. Among two remote preferred
heads of the same key and jiffy, prefer the first CPU after the
dispatcher in CPU ID order, wrapping at the end. With the existing
ascending scan it is sufficient to replace a tied head below the
dispatcher when the newly read one is above it.

Which tied task moves can change. A different queue may be unstable
between the snapshot and the move, and a single trace can contain
different moves and waits. The base ordering and service reasoning
retain the same assumptions about visible, eligible heads and
progress. Check that older and smaller keys stay ahead, the local
queue wins an exact tie, and the fourth try still rereads and skips.
Check the exact scan sequence and sparse IDs in replay. Apply the
same fair-service regression windows at one to eight allowed CPUs.

Use fully affinity-eligible PG tasks for any timing screen. With
PG pinned to four CPUs in an eight-CPU guest those workers instead
use their shared partial-mask list. Before any adoption, require
improved paired performance past F/F variability, reduced failed
remote moves, and the service checks passing.

[Lock acquisition evidence](https://github.com/Denny-Lin/lertick/actions/runs/52981463754).
