# Test whether vCPU placement affects source-lock timings

The earlier acquisition observer found that the source runqueue dominated
failed remote moves. Use the exact same Linux v7.0 observer image, F
source and 4-of-8 guest PostgreSQL protocol on two fresh hosted x86
allocations. Each runner boots the same initramfs twice. One boot keeps
QEMU vCPU threads free across the host's four available vCPUs. The other
pins guest vCPU i to index i mod 4 in the four allowed host CPUs.
Guest CPUs 0–3 therefore have
distinct host assignments. Guest CPUs 4–7 share them and can still run,
so this does not emulate dedicated physical CPUs.

Both QEMU guests start paused, use the same setup path, save every vCPU
thread's effective affinity, and resume only after verification. Reverse
the two boots on the second runner. Each boot has the same eight clean
and eight counted F/EEVDF windows, with no placement policy change inside
the guest. Host measurements apply to these runner placements, and can
include interference from other host work and the hypervisor.

Compare counted failed-move calls per transaction, source acquisition
time per call and per transaction, inclusive move time and its visible
guest steal. Compare clean throughput and system CPU per transaction
separately. A consistent downshift suggests sensitivity to host vCPU
placement. This test cannot show who owns a source lock or establish
why it was slow. One boot per host mode on each runner limits inference
about timing across loads and hardware.

In the first attempt, replica 1 completed both boots. Replica 2
completed the pinned boot, then failed to finish loading F before
window 14 of the free boot. Its archived loader output stops
during loading without a verifier rejection message. Retain it as
an incomplete experiment. Repeat only replica 2 with a larger
readiness budget and distinct loader failure records. No timed
window, workload, kernel image or F source changes in the retry.
