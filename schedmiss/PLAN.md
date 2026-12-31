# Locate the observations preceding a failed move

The previous lock measurements find the source runqueue acquisition
accounts for the largest share of elapsed time on rejected remote
moves. They leave open whether the task was already no longer a
valid candidate before the acquisition. A move still taking the
old locks after a read mismatch can be a very different optimization
target from a move which becomes invalid while those locks are taken.

Use the existing two-runner 4-of-8 vCPU PostgreSQL experiment and
unchanged F. On remote moves from dispatch, collect the first
observed reason in the kernel's original check order at three points.

1. With the dispatch runqueue still locked, just before releasing
   it to get the source runqueue.
2. After acquisition and its ending clock read, with the source
   runqueue locked and before acquiring the source DSQ lock.
3. With both source locks held, immediately before real validation.

The first two snapshots are hints. Reads within one snapshot need
not refer to the same instant. Membership, enqueue sequence, holding
state and task CPU are never used by this observer to change the move.
The last snapshot's compatibility is checked against the actual
decision on each sampled move, and reason priority matches the
original predicate. These are snapshots before
and after lock acquisition. They cannot locate the first change at
an exact instant or separate spinning from all host scheduling.

Count every selected remote sample by the three observations. Keep
the accepted source-rq lock clock sums in the same cells, with guest
steal as a separate part. Reconcile the complete count and clock
partition against the existing source-rq brackets per CPU and
outcome. Record probe-off F and EEVDF as separate timing controls.
The observer keeps the original lock order, predicate and BPF source.
Its extra reads can change how often races are observed. Use the
resulting opportunity estimate to decide whether a narrower move
experiment is worth attempting.
