# Source runqueue acquisition dominates failed remote moves

Two independent x86 GitHub runner allocations booted the same diagnostic
Linux v7.0 image with eight KVM vCPUs on a four-vCPU host. Read-only
PostgreSQL ran on guest CPUs 0–3 with unchanged F and EEVDF. Both completed
all 16 windows, eight clean and eight counted. Each runner supplied four
counted F windows. The kernel added acquisition brackets to the original
move path without changing lock order or the scheduler binary.
[GitHub Actions](https://github.com/Denny-Lin/lertick/actions/runs/52950353792)

| Bracket, calibrated elapsed µs per call | Runner 1 | Runner 2 |
| --- | ---: | ---: |
| Failed remote call, inclusive | 2.452 | 3.675 |
| Its source runqueue acquisition | 1.724 | 2.772 |
| Its source DSQ acquisition | 0.026 | 0.025 |
| Reacquire the dispatcher's runqueue after failure | 0.026 | 0.051 |
| Successful remote transfer, inclusive | 2.055 | 2.735 |
| Its source runqueue acquisition | 0.167 | 0.179 |
| Its destination runqueue acquisition | 0.022 | 0.030 |
| Its source DSQ acquisition | 0.020 | 0.017 |
| Local success, inclusive | 0.528 | 0.671 |
| Its source DSQ acquisition | 0.052 | 0.064 |

Each cell is a median of four window estimates. The source runqueue
acquisition accounted for 70.3% and 75.4% of the failed remote call on
the two runners, using medians of within-window ratios. That bracket
cost 0.631 and 1.369 estimated µs per completed transaction. The same
bracket during successful remote transfers cost 0.134 and 0.136 µs
per transaction. The original inclusive move kfunc cost 2.930 and
4.584 µs per transaction. The measured lock components accounted for
29.45% and 35.72% of that total by within-window ratios. The source
runqueue across both remote outcomes accounted for 26.4% and 32.8%.

The run counted 5,270,456 failed remote calls, 9,910,589 successful
remote transfers and 9,335,927 local successes in F. Failed calls
were 34.72% of attempts that used a remote source. EEVDF recorded no
sched_ext moves. The other six move outcomes had zero calls here.
Lock counts reconcile per emitting CPU and outcome with the original
move counts. Each reported lock site had at least 30 accepted samples
per counted F window and met the coverage and rejected-clock checks.

These intervals include the acquisition itself, fast-path overhead
and any contention, measured as elapsed time minus visible guest
steal and empty-clock calibration. They do not measure spin CPU time
alone. The source DSQ number covers the acquisition in the move kfunc
and excludes any later reacquisition inside the transfer helper.
The observer runs around these operations under their original IRQ
and lock conditions and can extend contention. Its 34.72% failure
fraction differs from the 24.37% in the earlier route observer. The
observer revision and runner allocation both changed, so the cause
of that difference is unresolved.
[Earlier route timings](https://github.com/Denny-Lin/lertick/blob/31adab5a53e3bed785727d8b7888f1b5a5994f75/schedroute/RESULTS.md)

Optimizing the destination queue encoding cannot remove this wait.
Changing the task chosen or bypassing the source lock would change the
ranking or the kernel's transfer validation. The measurements favor
reducing unnecessary exposure to remote moves while keeping those
checks. They do not justify changing F by themselves.

[Per-window lock estimates](locks.tsv)
