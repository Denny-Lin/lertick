# Hold PostgreSQL affinity fixed and vary guest CPU pressure

Earlier eight-vCPU guests showed much longer source-runqueue
acquisition when PostgreSQL could run on all CPUs. Keep this
workload on CPUs 0–3 in both boots. In the busy boot, add one shell
worker on each of CPUs 4–7, pinned for its lifetime. The quiet boot
has no workers. Both use the same F executable, lock-observer
kernel, 30-second clean and counted windows and EEVDF controls.
Reverse boot order across two hosted four-vCPU runners.

The busy workers each use a single-CPU DSQ under F. The experiment
checks the workers' identities, exact CPU masks and CPU service
between snapshots just before and after each PostgreSQL window.
Compare the failed remote
attempt rate, source acquisition time per failure and per completed
transaction, plus the other measured lock brackets. Report total
values and values grouped by emitting CPUs 0–3 and 4–7. Neither
emitter group identifies PostgreSQL tasks by itself.

Adding the workers changes guest scheduling, caches and visible
steal together. A substantial repeatable increase would show the
effect can occur with fixed application affinity and this hardware
setup. It would leave the host scheduling history of individual lock
holders unresolved.

[Prior lock-width run](https://github.com/Denny-Lin/lertick/actions/runs/52981463754).
