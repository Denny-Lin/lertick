// SPDX-License-Identifier: GPL-2.0
/*
 * One share window, run in a disposable 8-vCPU test guest.
 *
 *   share-guest K MODE DELAY_NS WINDOW_NS OUT
 *
 * K, 1 to 8: the workers may run on CPU 7 and CPUs 0 to K-2 (K 1: {7},
 * K 3: {0,1,7}). MODE: equal (every worker nice 0) or mixed (worker i
 * nice 3 * (i % 3): K each at 0, 3 and 6). 3K threads, each one worker;
 * the main thread keeps its CPUs and nice. The window starts DELAY_NS
 * after the program read CLOCK_MONOTONIC and lasts WINDOW_NS. OUT is a
 * new file (O_EXCL): a header line, a column line, one line per worker.
 *
 * Each worker sets its CPUs and nice, reads both back, reads the clock
 * (ready), publishes that, and sleeps to the start with an absolute
 * clock_nanosleep (no busy wait). Then it runs fixed chunks of integer
 * work, its result stored, and reads CLOCK_MONOTONIC once a chunk. At
 * the first chunk and each CK_EVERY-th it reads its CPU time
 * (CLOCK_THREAD_CPUTIME_ID), then CLOCK_MONOTONIC again: only a
 * checkpoint whose second read is still before the end is kept, so the
 * CPU time kept is all inside the window. A chunk ending at or past the
 * end is not counted, nor is a checkpoint read past it: either stops
 * the worker, the time of that read past the end written as overshoot.
 * What lies after the last kept checkpoint is not measured and not made
 * up: its time and chunks show in the line.
 *
 * Per worker, times in ns from the start: ready (negative: before it),
 * wake, first and last in-window chunk end, the longest time between
 * two in-window chunk ends, the tail (end less the last chunk end, the
 * window if none), chunks, checkpoints kept, the last one's time and
 * chunks, the CPU time from the wake to it, the overshoot, and every
 * error number; -1 or - where there is none. The first gap is
 * first_ns: the reader takes the largest of first_ns, longest_ns and
 * tail_ns.
 *
 * Nothing is dropped. A worker not ready by the start, with a clock that
 * failed or went back, no chunk or no checkpoint in the window, or not
 * done by the end plus GRACE_NS is written and flagged; a waiting time
 * alone is data, not a flag. Of a worker not done only what it
 * published before W_READY is read (after an acquire load of its
 * state). The main thread then writes OUT and exits: 0 all clean, 3 any
 * flag, 2 a failed setup or OUT not fully written. share-guest.sh runs
 * it under timeout.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

#define CHUNK	 (1U << 14)		/* multiply-adds a chunk */
#define CK_EVERY 32			/* chunks a CPU time checkpoint */
#define GRACE_NS 1000000000ULL		/* the main thread waits past the end */
#define MAXW	 24

enum { W_NEW, W_READY, W_RUN, W_DONE };

struct worker {
	/* set by the main thread before the worker starts */
	int idx, nice_set;
	/* set by the worker before it publishes W_READY */
	pid_t tid;
	int nice_read, aff_err, nice_err, ready_err;
	cpu_set_t cpus;
	uint64_t ready;
	/* set by the worker before it publishes W_DONE */
	int clk_err, back;
	uint64_t wake, cpu0, first, last, longest, chunks;
	uint64_t ck_n, ck_at, ck_chunks, ck_cpu, tcross;
	int state;			/* atomic */
	volatile uint64_t sink;
};

static struct worker w[MAXW];
static uint64_t start_ns, end_ns;
static cpu_set_t want;

static uint64_t ns_of(const struct timespec *t)
{
	return (uint64_t)t->tv_sec * 1000000000ULL + (uint64_t)t->tv_nsec;
}

static int clock_ns(clockid_t c, uint64_t *v)
{
	struct timespec t;

	if (clock_gettime(c, &t))
		return errno;
	*v = ns_of(&t);
	return 0;
}

/* sleeps to @ns on CLOCK_MONOTONIC: 0, or the error other than EINTR */
static int sleep_to(uint64_t ns)
{
	struct timespec at = { (time_t)(ns / 1000000000ULL),
			       (long)(ns % 1000000000ULL) };
	int r;

	do
		r = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &at, NULL);
	while (r == EINTR);
	return r;
}

/* @t less @base, signed */
static long long rel(uint64_t t, uint64_t base)
{
	return t >= base ? (long long)(t - base) : -(long long)(base - t);
}

static void *run(void *arg)
{
	struct worker *me = arg;
	uint64_t acc = 0x9e3779b97f4a7c15ULL + (uint64_t)me->idx;
	uint64_t prev, now = 0, c = 0, m = 0;
	uint32_t j;
	int r;

	me->tid = (pid_t)syscall(SYS_gettid);
	if (sched_setaffinity(0, sizeof(want), &want))
		me->aff_err = errno;
	if (sched_getaffinity(0, sizeof(me->cpus), &me->cpus)) {
		if (!me->aff_err)
			me->aff_err = errno;
		CPU_ZERO(&me->cpus);
	}
	if (setpriority(PRIO_PROCESS, (id_t)me->tid, me->nice_set))
		me->nice_err = errno;
	errno	      = 0;
	me->nice_read = getpriority(PRIO_PROCESS, (id_t)me->tid);
	if (errno && !me->nice_err)
		me->nice_err = errno;
	me->ready_err = clock_ns(CLOCK_MONOTONIC, &me->ready);
	__atomic_store_n(&me->state, W_READY, __ATOMIC_RELEASE);

	if ((r = sleep_to(start_ns)) ||
	    (r = clock_ns(CLOCK_MONOTONIC, &me->wake)) ||
	    (r = clock_ns(CLOCK_THREAD_CPUTIME_ID, &me->cpu0))) {
		me->clk_err = r;
		goto out;
	}
	if (me->wake < start_ns) {
		me->back = 1;
		goto out;
	}
	__atomic_store_n(&me->state, W_RUN, __ATOMIC_RELEASE);
	prev = start_ns;
	for (;;) {
		for (j = 0; j < CHUNK; j++)
			acc = acc * 6364136223846793005ULL +
			      1442695040888963407ULL;
		me->sink = acc;
		if ((r = clock_ns(CLOCK_MONOTONIC, &now))) {
			me->clk_err = r;
			break;
		}
		if (now < prev) {
			me->back = 1;
			break;
		}
		if (now >= end_ns) {
			me->tcross = now;
			break;
		}
		if (!me->chunks)
			me->first = now;
		else if (now - prev > me->longest)
			me->longest = now - prev;
		prev	 = now;
		me->last = now;
		me->chunks++;
		if (me->chunks != 1 && me->chunks % CK_EVERY)
			continue;
		if ((r = clock_ns(CLOCK_THREAD_CPUTIME_ID, &c)) ||
		    (r = clock_ns(CLOCK_MONOTONIC, &m))) {
			me->clk_err = r;
			break;
		}
		if (m < now || c < me->cpu0 || c < me->ck_cpu) {
			me->back = 1;
			break;
		}
		if (m >= end_ns) {
			me->tcross = m;
			break;
		}
		me->ck_n++;
		me->ck_at     = m;
		me->ck_chunks = me->chunks;
		me->ck_cpu    = c;
	}
out:
	__atomic_store_n(&me->state, W_DONE, __ATOMIC_RELEASE);
	return NULL;
}

static int usage(void)
{
	fprintf(stderr,
		"usage: share-guest K equal|mixed DELAY_NS WINDOW_NS OUT\n");
	return 2;
}

static int num(const char *s, uint64_t *v)
{
	char *e;

	errno = 0;
	*v    = strtoull(s, &e, 10);
	return !errno && e != s && !*e;
}

/* OUT; any failed write is kept in werr */
static FILE *out;
static int werr;

#define put(...)                                   \
	do {                                       \
		if (fprintf(out, __VA_ARGS__) < 0) \
			werr = 1;                  \
	} while (0)

static void cpu_list(const cpu_set_t *s, char *b, size_t n)
{
	int c, used = 0;

	b[0] = 0;
	for (c = 0; c < CPU_SETSIZE && used < (int)n - 6; c++)
		if (CPU_ISSET(c, s))
			used += snprintf(b + used, n - used, "%s%d",
					 used ? "," : "", c);
	if (!used)
		snprintf(b, n, "-");
}

int main(int argc, char **argv)
{
	cpu_set_t main0, main1;
	pthread_t th[MAXW];
	uint64_t k, delay, window, now = 0;
	int n, i, c, r, fd, mixed, made = 0, create_err = 0, sleep_err;
	int main0_err = 0, main1_err = 0, kept, flagged = 0, rc = 0;
	char cpus[64];

	if (argc != 6 || !num(argv[1], &k) || !num(argv[3], &delay) ||
	    !num(argv[4], &window))
		return usage();
	mixed = !strcmp(argv[2], "mixed");
	if (k < 1 || k > 8 || (!mixed && strcmp(argv[2], "equal")) ||
	    delay < 100000000ULL || !window || window > 60000000000ULL)
		return usage();
	n  = 3 * (int)k;
	fd = open(argv[5], O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0644);
	if (fd < 0) {
		perror(argv[5]);
		return 2;
	}
	out = fdopen(fd, "w");
	if (!out) {
		perror(argv[5]);
		close(fd);
		return 2;
	}
	CPU_ZERO(&want);
	CPU_SET(7, &want);
	for (c = 0; c < (int)k - 1; c++)
		CPU_SET(c, &want);
	if (sched_getaffinity(0, sizeof(main0), &main0))
		main0_err = errno;
	if ((r = clock_ns(CLOCK_MONOTONIC, &now))) {
		put("error: the clock not read (%d)\n", r);
		rc = 2;
		goto done;
	}
	start_ns = now + delay;
	end_ns	 = start_ns + window;
	for (i = 0; i < n; i++) {
		w[i].idx      = i;
		w[i].nice_set = mixed ? 3 * (i % 3) : 0;
	}
	for (i = 0; i < n; i++) {
		create_err = pthread_create(&th[i], NULL, run, &w[i]);
		if (create_err)
			break;
		made++;
	}
	sleep_err = sleep_to(end_ns + GRACE_NS);
	if (sched_getaffinity(0, sizeof(main1), &main1))
		main1_err = errno;
	/* 1 kept, 0 changed, -1 not known (a read failed) */
	kept = main0_err || main1_err ? -1 : CPU_EQUAL(&main0, &main1);
	if (made < n || sleep_err || kept != 1)
		flagged = 1;
	cpu_list(&want, cpus, sizeof(cpus));
	put("k=%llu mode=%s workers=%d made=%d create_err=%d cpus=%s "
	    "chunk=%u ck_every=%d start_ns=%llu end_ns=%llu window_ns=%llu "
	    "grace_ns=%llu sleep_err=%d pid=%d main_cpus_kept=%d "
	    "main0_err=%d main1_err=%d\n",
	    (unsigned long long)k, argv[2], n, made, create_err, cpus, CHUNK,
	    CK_EVERY, (unsigned long long)start_ns,
	    (unsigned long long)end_ns, (unsigned long long)window,
	    (unsigned long long)GRACE_NS, sleep_err, (int)getpid(), kept,
	    main0_err, main1_err);
	put("idx tid nice_set nice_read cpus aff_err nice_err ready_err "
	    "clk_err state ready_ns wake_ns first_ns last_ns longest_ns "
	    "tail_ns chunks ck_n ck_at_ns ck_chunks cpu_ns overshoot_ns "
	    "flags\n");
	for (i = 0; i < n; i++) {
		struct worker *p = &w[i];
		char flags[128]	 = "";
		int st		 = -1;

		if (i < made)
			st = __atomic_load_n(&p->state, __ATOMIC_ACQUIRE);
		if (st < W_READY) {
			/* not made, or made and not ready: nothing to read */
			put("%d - %d - - - - - - %d"
			    " - - - - - - - - - - - - %s\n",
			    i, p->nice_set, st,
			    st < 0 ? "not-made;" : "not-ready;not-done;");
			flagged = 1;
			continue;
		}
		/* published before W_READY */
		cpu_list(&p->cpus, cpus, sizeof(cpus));
		if (p->ready_err || p->ready > start_ns)
			strcat(flags, "not-ready;");
		if (!CPU_EQUAL(&p->cpus, &want))
			strcat(flags, "cpus;");
		if (p->nice_read != p->nice_set)
			strcat(flags, "nice;");
		if (p->aff_err || p->nice_err || p->ready_err)
			strcat(flags, "error;");
		if (st != W_DONE) {
			strcat(flags, "not-done;");
			put("%d %d %d %d %s %d %d %d - %d %lld"
			    " - - - - - - - - - - - %s\n",
			    i, (int)p->tid, p->nice_set, p->nice_read, cpus,
			    p->aff_err, p->nice_err, p->ready_err, st,
			    rel(p->ready, start_ns), flags);
			flagged = 1;
			continue;
		}
		/* published before W_DONE */
		if (p->clk_err)
			strcat(flags, "clock-error;");
		if (p->back)
			strcat(flags, "clock-back;");
		if (!p->clk_err && !p->back && !p->chunks)
			strcat(flags, "no-chunk;");
		if (!p->clk_err && !p->back && !p->ck_n)
			strcat(flags, "no-checkpoint;");
		if (flags[0])
			flagged = 1;
		put("%d %d %d %d %s %d %d %d %d %d %lld %lld %lld %lld %llu"
		    " %lld %llu %llu %lld %llu %lld %lld %s\n",
		    i, (int)p->tid, p->nice_set, p->nice_read, cpus,
		    p->aff_err, p->nice_err, p->ready_err, p->clk_err, st,
		    rel(p->ready, start_ns),
		    p->clk_err ? -1LL : rel(p->wake, start_ns),
		    p->chunks ? rel(p->first, start_ns) : -1LL,
		    p->chunks ? rel(p->last, start_ns) : -1LL,
		    (unsigned long long)p->longest,
		    p->chunks ? rel(end_ns, p->last) : (long long)window,
		    (unsigned long long)p->chunks, (unsigned long long)p->ck_n,
		    p->ck_n ? rel(p->ck_at, start_ns) : -1LL,
		    (unsigned long long)p->ck_chunks,
		    p->ck_n ? rel(p->ck_cpu, p->cpu0) : -1LL,
		    p->tcross ? rel(p->tcross, end_ns) : -1LL,
		    flags[0] ? flags : "-");
	}
	if (flagged)
		rc = 3;
done:
	if (ferror(out))
		werr = 1;
	if (fflush(out))
		werr = 1;
	if (fsync(fd))
		werr = 1;
	if (fclose(out))
		werr = 1;
	if (werr) {
		fprintf(stderr, "%s: not fully written\n", argv[5]);
		rc = 2;
	}
	_exit(rc);
}
