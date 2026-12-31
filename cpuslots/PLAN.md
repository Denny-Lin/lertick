# Reuse the checked CPU ID bound

The loader sets the read-only CPU ID bound when sizing the CPU
maps. F checks this matches the kernel's bound in its init hook
before it creates queues. Reuse that value in wake selection,
affinity checks, progress reads and dispatch scanning. Keep the
kernel check and the reads of the possible and online masks.
Ordinary CPU online and offline transitions stay within the boot
CPU ID range.

The hypothesis is lower cost in frequently called paths that
currently query the same bound repeatedly. The arm keeps the same
affinity rules, queue scan order, retry limit and CPU accounting.
First require the existing replay and load checks on x86 and ARM,
the sparse-ID replay and its wrong-bound control, and BPF relocation
evidence that only the init call remains. Follow with the established
30-second F/candidate pairs and 1–8 CPU service checks only if the
short checks pass.

[Linux boot CPU ID setup](https://github.com/torvalds/linux/blob/v7.0/kernel/smp.c#L979-L989).
