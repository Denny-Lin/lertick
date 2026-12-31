# Wakeup and dispatch can both move the same task

Both runner allocations found double assignments within a single
PostgreSQL activation. Among activations that changed CPU on wakeup,
the median share with one further dispatch transfer before first
switch-in was **36.05%** on runner 1 and **17.78%** on runner 2.
These pass the 15% test-launch threshold on both allocations.

Each runner booted an eight-vCPU guest on a four-vCPU x86-64 host.
PG18 read-only was pinned to guest CPUs 0–3. Each runner measured
four F/EEVDF pairs with the observer enabled and four with it off.
All 32 windows completed. Both jobs used unmodified F, whose loader
hash starts with 592285a8669a, and the same Linux v7.0 observer image.
[Method and scope](PLAN.md),
[GitHub run](https://github.com/Denny-Lin/lertick/actions/runs/52944012719).

| F observed windows | Runner 1 | Runner 2 |
| --- | ---: | ---: |
| Eligible selector-path wakes in the PG cohort | 8,305,559 | 20,032,344 |
| Sampled activations | 65,408 | 152,926 |
| Sampled with a changed wake CPU | 34,433 | 70,210 |
| Classifiable with a changed wake CPU | 34,432 | 70,210 |
| Returned to the original CPU | 4,186 | 4,180 |
| Moved to a third CPU | 8,091 | 8,438 |
| Median double-move share among all classified activations | 18.98% | 8.20% |
| Median double-move share among classified wake changes | 36.05% | 17.78% |

The two outcomes both require exactly one sched_ext remote transfer
after wakeup and before first switch-in. The four F window rates
among classified wake changes were 34.07–36.47% on runner 1 and
16.87–19.45% on runner 2. Three F samples were still open at the
observation cut. One was a wake change. There were zero inconsistent,
superseded, other-assignment or multiple-transfer F samples. Coverage
in the changed stratum was at least 99.98% in every F window. EEVDF
had 41 changed wake assignments in its sampled activations and zero
sched_ext transfers.

The cohort is the PG leaf cgroup on existing-task wakeups that reach
Linux's selector. A switch-in marks the first committed kernel choice.
The records capture CPU assignments through that point and exclude
wakeups that bypass the selector. They do not measure subsequent CPU
service.

## Follow-up

Retaining the old CPU can eliminate both assignments in the return
case if dispatch still chooses that CPU. In the third-CPU case it
can eliminate the first assignment under the same assumption. A
different wakeup placement can change the later dispatch choice.
The measured cohort includes wakeups outside the candidate's exact
eligibility rule.

The trial uses the old CPU only when the task's current affinity still
matches its published multi-CPU list and the old CPU remains eligible.
It keeps F's queue and key rules, move validation and accounting.
Check any benefit against paired repeats, latency and CPU service
before considering changes to F.

[Per-window results](windows.tsv),
[runner 1](https://github.com/Denny-Lin/lertick/actions/runs/52944012719/job/163921652385),
[runner 2](https://github.com/Denny-Lin/lertick/actions/runs/52944012719/job/163921652069).
