# How often can an exact tie change a preferred choice?

Same key at wakeup does not establish competition at dispatch. Compare
unchanged F and the earlier keep-on-idle-miss variant on two GitHub
ubuntu-26.04 x86 runners. Use all four hosted vCPUs under Linux 7.0,
without a guest. Each host has four balanced blocks of clean F, clean
retention and their two measured counterparts. EEVDF bookends. PG 18
select-only, scale 10, 16 clients, four threads, 12-second windows.
The old retention policy is a diagnostic control only.

Use only the actual head reads in the scan. In the measured builds
record whether the best preferred key appeared once, multiple times
with one earliest runnable jiffy, or multiple times with a tie at
that earliest jiffy. Cross-tabulate these three states against owner
wins and remote wins with an empty local queue, a later local key
or just a later local jiffy. Keep incomplete preferred folds, other
queue classes, uncertain scans, no candidate and prev wins separate.
Read snapshots around the counters for per-CPU checks of rescans and
exhaustions. A moved head can differ from the one observed. These
measurements describe the scan leading to each move, not the task
that eventually ran. The snapshots cover system-wide dispatches.

Only investigate a change in exact tie order if, in at least three
of four measured F windows on **each** allocation, at least 20% of
all successful preferred selections had an observed exact tie and
at least 10% of all successful preferred selections had a local win
in such a tie. Include incomplete preferred folds in the denominator
only. Never relax key or jiffy order. Measure probe perturbation and
do not rank performance with these binaries. A candidate would need
a separate clean run, a service check and a replay of the change.
