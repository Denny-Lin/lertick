# Observe the same workload with all eight vCPUs allowed

Reuse the exact callback observer image and build the unchanged F source.
PostgreSQL gets all eight guest CPUs. The guest still runs on a hosted
four-vCPU x86 runner, so this is a full-affinity test under
oversubscription. PostgreSQL keeps the same dataset, 16 clients and
four client threads. Observer-off and counted windows retain their
paired F/EEVDF order.

F's selected-CPU learner can act on full-affinity wakeups in this
configuration. Record its observed idle-first and idle-found rates.
Compare F and EEVDF within each runner before contrasting with the
earlier partial-affinity results. CPU allocation and the set of
eligible placements both differ between the two configurations, and
the GitHub hosts differ. Their contrast cannot isolate a learning
effect. The mask-specific per-CPU metrics cover CPUs 0–7; cgroup
metrics still count the server and its clients separately from other
guest tasks.

Recheck the independent CPU assignment total, wake and dispatch
partition, callback clocks, loader identity and end of every window.
The only changes here are to the diagnostic workload and readers.
