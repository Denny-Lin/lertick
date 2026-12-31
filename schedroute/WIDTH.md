# Compare move routes under both guest affinity masks

Run the unchanged F and EEVDF in eight-vCPU Linux 7.0 guests on
two independent hosted four-vCPU runners. Within each runner,
use the same verified observer image and F binary for two boots.
Allow PostgreSQL on CPUs 0–3 on one boot and 0–7 on the other,
with opposite boot orders across the runners. Keep the read-only
dataset, 16 clients, four client threads and 30-second windows.

Earlier full-affinity profiles found more dispatch time, but
they did not split rejected and successful move routes. Measure
whether successful local moves are frequent enough to justify a
shortcut requiring the dispatch CPU's own runqueue and preferred
queue. The total for successful local moves is an upper bound on
the eligible call count. The observer classifies the source rq
route across all DSQs and cannot identify eligible calls exactly.
It has no timing for an empty peek or count that does not enter
the move kfunc.
The repeated F and EEVDF windows with the observer off show
the overall workload difference for each boot.

Retain all trace and count-window checks, digest F and the packaged counter,
and require the observed move routes to reconcile with the
inclusive kfunc counts. Compare per completed transaction and per
call. Bracketed time subtracts visible guest steal and clock
overhead. The measurements include other scheduler activity in
the guest. The allowed CPU sets and available parallelism change
together, so these runs cannot isolate the effect of learning or
reproduce physical eight-core performance.

[Previous route run](https://github.com/Denny-Lin/lertick/actions/runs/52945010784)
and [previous full-affinity profile](https://github.com/Denny-Lin/lertick/actions/runs/52955806485).
