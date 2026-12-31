# Share the DSQ lookup across an ordered peek and miss count

F on Linux v7.0 peeks at a user-owned vtime DSQ. After a NULL
it calls a second helper to read the queue's length. A positive
count still uses the compatibility iterator; a zero means the
scan can continue, and a negative count makes the head unsure.
Try a disposable kernel helper that uses the same immutable DSQ
lookup for the pointer and its subsequent miss count.

The prototype does not cache a task or a length. It reads the head
before the count and still takes the compatibility path on a
positive miss. The scan retains the same DSQ order, head validation,
allowed CPU checks, comparison, movement and accounting. Shortening
the interval between the two observations can change which concurrent
arrival is visible in that scan. The tested queue IDs all belong to
F and live until scheduler exit. Error handling outside those IDs is
outside this experiment. The ordinary F binary and the trial both
boot the same experimental image. The trial requires the lab symbol
and cannot serve as a standalone scheduler release.

Verify the extracted empty, error, positive-miss fallback, stale head,
affinity and migration paths. Faults that swallow the error or skip a
positive-miss reread must stop at their own checks. Also extract the
kernel helper and simulate a head being published between its two
observations. Require the candidate loader to resolve the lab kfunc
in the kernel and match both booted binaries to the build hashes.
Use two independent
x86 GitHub allocations, eight KVM vCPUs each on a four-vCPU host and
read-only PostgreSQL pinned to 0–3. Require live loader digests, valid
timed windows and positive worker service in every separate 1–8 CPU
window. The first comparison is an untraced six-second screen with
same-F repeats and EEVDF bookends. A sustained comparison needs at
least 3% pooled gain beyond the F/F variation, both runners positive,
ten of twelve faster pairs per runner, and CPU cost and tails within
their repeatability limits. Treat all results as an evaluation of a
possible kernel interface rather than a production BPF change.
