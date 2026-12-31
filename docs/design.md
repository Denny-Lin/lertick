# Scheduler design

Each task is charged for its run time in inverse proportion to its
weight, clamped to 25 to 400 (about nice -6 to +6). It waits with a vtime
key worked out from those charges, and a CPU tries to run the earliest
key it can read reliably. At enqueue, a waking task's key is normally
less than two slices behind the furthest progress observed for its CPU
list. This limits the credit it gains from sleeping. The slice is 1 ms
by default.

The learned choice applies to a synchronous wakeup of a task that can
migrate and may run on every possible CPU, with at least two CPUs
allowed. Each waker thread has two vote counters, one for when its
voluntary switch count changed between two such wakeups and one for
when it stayed the same. They predict whether the count will
change before the next one. If not, the scheduler tries to claim an idle
CPU. Otherwise, with too little history, or when no idle CPU is found,
it suggests the CPU handling the wakeup. Another CPU can still run the
task.

If such a task is woken without the synchronous flag, the scheduler
suggests the CPU handling the wakeup. The kernel picks the CPU for a new
task's first wakeup, and for every wakeup of a task that cannot migrate
or may not run on every possible CPU.

Every wakee is still queued by key, and no key or charge takes the
prediction as an input. A wakee can wait in a different queue after a
wrong prediction, but every CPU's complete scan visits that queue. The
order is not strict. Among other things, the queue can decide ties, and
on the last of four attempts a CPU can skip a head it cannot read
reliably and run a later key. No rule bounds a single wait. See the [BPF source comments](../src/bpf/main.bpf.c) for implementation details.
