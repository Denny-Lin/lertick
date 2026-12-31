/* Local regression for the submitted source. The kernel helpers, time,
 * DSQ events and wakeups are stand-ins, derived from continuous-wrong.
 * No claims about the time taken or the kernel interleaving. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include "intf.h"
#include "cw-types.h"

enum { CK_DSQ_ID = 1, CK_TWICE, CK_ELIGIBLE, CK_MAP, CK_SLICE,
       /* layer 1 */
       CK_PREDICT, CK_PICK, CK_CYCLE, CK_IDLE, CK_NOVOTE, CK_DIAG,
       /* layer 2 */
       CK_SETUP, CK_PLACE, CK_SAMEKEY, CK_REMOTE, CK_UNSURE, CK_SERVED,
       CK_CHARGE, CK_REQUEUE, CK_BOUND,
       /* section 8 */
       CK_WRONG, CK_REFUSE };
#define CK_EXIT(id) (10 + (id))
#define CHECK_ID(id, expr) do {                                              \
	if (!(expr)) {                                                       \
		fprintf(stderr, "line %d check %d failed: %s\n", __LINE__,  \
			(id), #expr);                                        \
		exit(CK_EXIT(id));                                           \
	}                                                                    \
} while (0)
#define CHECK(expr) CHECK_ID(CK_MAP, expr)

#define Q 1000000ULL		/* the slice: 1 ms, as measured */
#define T0 (1000ULL * Q)	/* ops.init()'s clock: keys far above 0 */
#define HOST_WORDS 16		/* mask words: CPU IDs below 1024 */
#define HOST_CPUS (HOST_WORDS * 64)
#define SIM_CPUS 16		/* CPUs whose DSQs the stand-in keeps */
#define HOST_LISTS 255		/* list DSQs 1 to 254, as F's LIST_SLOTS */
#define NDSQ (1 + 2 * SIM_CPUS + HOST_LISTS)
#define MAX_Q 64		/* tasks one DSQ holds here */
#define MAX_T 16		/* tasks of a case */

#define SCX_DSQ_INVALID (1ULL << 63)
#define SCX_DSQ_LOCAL ((1ULL << 63) | 2)
#define SCX_DSQ_LOCAL_ON ((1ULL << 63) | (1ULL << 62))
#define SCX_TASK_QUEUED 1
#define SCX_KICK_IDLE 1
#define SCX_KICK_PREEMPT 2
/* the kernel's values, as Linux 7.0's vmlinux.h has them */
#define SCX_ENQ_WAKEUP 1ULL
#define SCX_ENQ_CPU_SELECTED (1ULL << 20)
#define SCX_WAKE_FORK 4ULL
#define SCX_WAKE_TTWU 8ULL
#define SCX_WAKE_SYNC 16ULL

/* the kernel's types, as far as F+C's code reads them */
struct cpumask { u64 bits[HOST_WORDS]; };
struct bpf_cpumask { struct cpumask cpumask; };
struct scx_dispatch_q { u64 id; struct task_struct *first_task; };
struct task_struct {
	struct scx_dispatch_q sampled;
	struct {
		struct scx_dispatch_q *dsq;
		u64 flags, dsq_vtime, slice, runnable_at;
		u32 weight, dsq_seq;
		s32 selected_cpu;
	} scx;
	struct { u64 sum_exec_runtime; } se;
	const struct cpumask *cpus_ptr;
	int nr_cpus_allowed;
	bool migration_disabled;
	unsigned long nvcsw;	/* voluntary switches, what C reads */
	s32 cpu;
	int pid, tgid;
	struct task_ctx ctx;
	/* the stand-in's own */
	bool no_ctx;		/* task storage missing: task_ctx() NULL */
	struct cpumask mask;	/* what cpus_ptr points at */
	u64 dsq;		/* the DSQ it waits in, or SCX_DSQ_INVALID */
	s32 on;			/* the CPU it runs on, or -1 */
	u64 served;		/* ns run, counted here, not by F */
	u64 stopped;		/* when it last stopped, or was made */
	u32 runs;
};

/* the stand-in's state */
static u32 host_n;		/* nr_cpu_ids */
static u64 host_now;		/* the clock */
static u64 host_stats[LERTICK_NR_STATS];
static struct cpumask host_online, host_possible;
static u32 host_gets, host_puts;	/* scx_bpf_get_*_cpumask() and puts */
static u32 host_errors;		/* scx_bpf_error() calls */
static u32 host_rb;		/* read_barrier() calls */
static u32 host_kicks;
static u64 host_alone;		/* F's list_alone, the one slot */
static struct found_key host_found;
static u32 host_found_lookups;
static u32 host_state_lookups;
static bool host_no_state;
static bool host_log_heads;
static int host_head_count;
static u64 host_heads[SIM_CPUS + 3];
static u32 select_mode = LERTICK_SELECT_LEARN;
static u64 slice_ns = Q;
static u32 found_vtime;
static bool tried, missed;
/* C's stand-ins */
static struct task_struct *host_current;	/* the waker */
static u32 host_this;		/* the CPU running the callback */
static s32 host_idle = -1;	/* the one idle CPU, or -1 */
static u32 host_idle_picks;	/* scx_bpf_pick_idle_cpu() calls */
static u32 host_dfl_calls;	/* scx_bpf_select_cpu_dfl() calls */
/* a DSQ whose head reads are all made unsure (no real change of head) */
static u64 unsure_dsq = SCX_DSQ_INVALID;
static u32 unsure_try[8];	/* its reads, by try of the last dispatch */
static u64 rescan_base;		/* RESCANS as that dispatch began */
/* one move refused, a forced false: this task, to this CPU, from this DSQ */
static struct task_struct *refuse_p;
static u32 refuse_cpu, refused;
static u64 refuse_dsq = SCX_DSQ_INVALID;
static s32 kick_cpu = -1;	/* the last kick's CPU and flags */
static u32 kick_flags;

struct hq { struct task_struct *t[MAX_Q]; int n; };
static struct hq hq[NDSQ];
static struct task_struct *moved_to[SIM_CPUS];
static u64 host_move_target;
static u32 host_move_calls;

static int dsq_index(u64 id)
{
	u32 lo = (u32)id;

	if (id == 0)
		return 0;
	if ((id >> 32) == 1 && lo < SIM_CPUS)
		return 1 + lo;
	if ((id >> 32) == 2 && lo < SIM_CPUS)
		return 1 + SIM_CPUS + lo;
	if ((id >> 32) == 5 && lo >= 1 && lo < HOST_LISTS)
		return 1 + 2 * SIM_CPUS + lo;
	return -1;
}

static bool test_cpu(u32 c, const struct cpumask *m)
{
	return c < HOST_CPUS && ((m->bits[c / 64] >> (c % 64)) & 1);
}

static void set_cpu(u32 c, struct cpumask *m)
{
	m->bits[c / 64] |= 1ULL << (c % 64);
}

static void host_error(const char *fmt, ...)
{
	va_list ap;

	va_start(ap, fmt);
	fprintf(stderr, "scx_bpf_error: ");
	vfprintf(stderr, fmt, ap);
	fprintf(stderr, "\n");
	va_end(ap);
	host_errors++;
}

/* insert @p at @vtime: behind every task of a key not later, as the kernel */
static void host_insert(struct task_struct *p, u64 id, u64 slice, u64 vtime)
{
	int i = dsq_index(id), j;
	struct hq *q;

	CHECK_ID(CK_DSQ_ID, i >= 0);
	CHECK_ID(CK_TWICE, p->dsq == SCX_DSQ_INVALID && p->on < 0);
	q = &hq[i];
	CHECK(q->n < MAX_Q);
	p->scx.dsq_vtime   = vtime;
	p->scx.slice	   = slice;
	p->scx.runnable_at = host_now / (4 * Q);	/* a 4 ms jiffy */
	p->dsq		   = id;
	p->sampled.id = id;
	p->scx.dsq = &p->sampled;
	for (j = q->n; j > 0 && (s64)(q->t[j - 1]->scx.dsq_vtime - vtime) > 0;
	     j--)
		q->t[j] = q->t[j - 1];
	q->t[j] = p;
	q->n++;
}

static void dsq_remove(struct task_struct *p)
{
	int i = dsq_index(p->dsq), j;
	struct hq *q;

	CHECK(i >= 0);
	q = &hq[i];
	for (j = 0; j < q->n && q->t[j] != p; j++)
		;
	CHECK(j < q->n);
	for (; j + 1 < q->n; j++)
		q->t[j] = q->t[j + 1];
	q->n--;
	p->dsq = SCX_DSQ_INVALID;
	p->scx.dsq = NULL;
}

static struct task_struct *dsq_head(u64 id)
{
	int i = dsq_index(id);

	return i >= 0 && hq[i].n ? hq[i].t[0] : NULL;
}

static s32 scx_bpf_dsq_nr_queued(u64 id)
{
	int i = dsq_index(id);

	return i >= 0 ? hq[i].n : 0;
}

/* the move to @target's local DSQ: @p, the head, leaves its DSQ */
static bool host_take(struct task_struct *p, u64 target)
{
	u32 c;

	CHECK(target == SCX_DSQ_LOCAL || (target >> 32) == (SCX_DSQ_LOCAL_ON >> 32));
	c = target == SCX_DSQ_LOCAL ? host_this : (u32)target;
	host_move_target = target;
	host_move_calls++;
	CHECK(c < SIM_CPUS && dsq_head(p->dsq) == p && !moved_to[c]);
	CHECK_ID(CK_ELIGIBLE, test_cpu(c, p->cpus_ptr) &&
				      test_cpu(c, &host_online));
	/* section 8: refused once, before anything is changed */
	if (p == refuse_p && c == refuse_cpu && p->dsq == refuse_dsq &&
	    !refused) {
		refused++;
		return false;
	}
	dsq_remove(p);
	moved_to[c] = p;
	return true;
}

/*
 * The head read, standing in for F's earliest_allowed(): the first task's
 * key, 0 for none, VTIME_UNSURE for a head this CPU may not take, and,
 * made so here, for every read of unsure_dsq while it holds a task,
 * counted by try of the dispatch (RESCANS since it began).
 */
u64 earliest_allowed(u64 dsq, s32 cpu, u64 *at)
{
	struct task_struct *p = dsq_head(dsq);

	if (host_log_heads) {
		CHECK(host_head_count < SIM_CPUS + 3);
		host_heads[host_head_count++] = dsq;
	}

	if (!p)
		return 0;
	if (dsq == unsure_dsq) {
		u64 k = host_stats[LERTICK_STAT_RESCANS] - rescan_base;

		if (k < 8)
			unsure_try[k]++;
		return VTIME_UNSURE;
	}
	if (!test_cpu(cpu, p->cpus_ptr) ||
	    (p->migration_disabled && p->cpu != cpu))
		return VTIME_UNSURE;
	if (at)
		*at = p->scx.runnable_at;
	return p->scx.dsq_vtime;
}

static void host_kick(s32 cpu, u32 flags)
{
	CHECK((u32)cpu < host_n);
	host_kicks++;
	kick_cpu   = cpu;
	kick_flags = flags;
}

static void read_barrier(void)
{
	host_rb++;
}

/* the cpumask kfuncs */
#ifdef LOG_AFFINITY_CACHE
static u32 host_compare_bits;
#endif
#define bpf_cpumask_test_cpu(c, m) test_cpu((c), (m))
#define cast_mask(m) ((const struct cpumask *)(m))

static struct bpf_cpumask *bpf_cpumask_create(void)
{
	return calloc(1, sizeof(struct bpf_cpumask));
}

static void bpf_cpumask_copy(struct bpf_cpumask *d, const struct cpumask *s)
{
	d->cpumask = *s;
}

static void bpf_cpumask_release(struct bpf_cpumask *m)
{
	free(m);
}

static bool bpf_cpumask_equal(const struct cpumask *a,
			      const struct cpumask *b)
{
#ifdef LOG_AFFINITY_CACHE
	if (host_compare_bits != HOST_CPUS) {
		CHECK(host_compare_bits > 0 && host_compare_bits <= 64);
		u64 mask = UINT64_MAX >> (64 - host_compare_bits);

		return (a->bits[0] & mask) == (b->bits[0] & mask);
	}
#endif
	return !memcmp(a, b, sizeof(*a));
}

static bool bpf_cpumask_subset(const struct cpumask *a,
			       const struct cpumask *b)
{
	u32 w;

	for (w = 0; w < HOST_WORDS; w++)
		if (a->bits[w] & ~b->bits[w])
			return false;
	return true;
}

static u32 bpf_cpumask_any_and_distribute(const struct cpumask *a,
					  const struct cpumask *b)
{
	u32 c;

	for (c = 0; c < HOST_CPUS; c++)
		if (test_cpu(c, a) && test_cpu(c, b))
			return c;
	return HOST_CPUS;
}

static struct bpf_cpumask *host_xchg(struct bpf_cpumask **pp,
				      struct bpf_cpumask *v)
{
	struct bpf_cpumask *o = *pp;

	*pp = v;
	return o;
}

/* C's: the idle CPU pick, the default pick */
static s32 host_pick_idle(const struct cpumask *m)
{
	s32 c = host_idle;

	host_idle_picks++;
	if (c < 0 || !test_cpu((u32)c, m))
		return -1;
	host_idle = -1;		/* taken: Linux clears its idle bit */
	return c;
}

static s32 scx_bpf_select_cpu_dfl(struct task_struct *p, s32 prev_cpu,
				  u64 wake_flags, bool *is_idle)
{
	(void)p;
	(void)wake_flags;
	*is_idle = false;
	host_dfl_calls++;
	return prev_cpu;
}

static void *host_lookup(const void *map, u32 key);

#define __always_inline inline
#define __noinline
#define __arg_trusted
#define __kptr
#define SEC(x)
#define __uint(name, val) int (*name)[val]
#define __type(name, val) __typeof__(val) *name
#define BPF_MAP_TYPE_ARRAY 2
#define BPF_MAP_TYPE_PERCPU_ARRAY 6
#define BPF_F_MMAPABLE 1024
#define BPF_STRUCT_OPS(name, ...) name(__VA_ARGS__)
#define BPF_FOR_EACH_ITER 0
#define bpf_for(i, a, b) for ((i) = (a); (i) < (b); (i)++)
#define bpf_for_each(type, p, id, flags) \
	for ((p) = dsq_head(id); (p); (p) = NULL)
#define barrier_var(v) ((void)(v))
#define barrier() __asm__ __volatile__("" ::: "memory")
#define READ_ONCE(x) (*(volatile __typeof__(x) *)&(x))
#define WRITE_ONCE(x, v) (*(volatile __typeof__(x) *)&(x) = (v))
#define time_before(a, b) ((s64)((u64)(a) - (u64)(b)) < 0)
#define time_after(a, b) time_before(b, a)
#define stat_inc(i) (host_stats[i]++)
#define task_ctx(p) ((p)->no_ctx ? NULL : &(p)->ctx)
#define is_migration_disabled(p) ((p)->migration_disabled)
#define bpf_ktime_get_ns() host_now
#define bpf_get_current_task_btf() host_current
#define bpf_get_smp_processor_id() host_this
#define scx_bpf_nr_cpu_ids() host_n
#define scx_bpf_task_cpu(p) ((p)->cpu)
#define scx_bpf_pick_idle_cpu(m, flags) host_pick_idle(m)
#define scx_bpf_kick_cpu(cpu, flags) host_kick((cpu), (flags))
#define scx_bpf_error(fmt, ...) host_error(fmt, ##__VA_ARGS__)
#define scx_bpf_dsq_insert_vtime(p, id, ns, key, flags) \
	host_insert((p), (id), (ns), (key))
#define scx_bpf_dsq_move(it, p, target, flags) host_take((p), (target))
#define scx_bpf_task_set_dsq_vtime(p, key) ((p)->scx.dsq_vtime = (key))
#define scx_bpf_task_set_slice(p, ns) ((p)->scx.slice = (ns))
#define scx_bpf_get_online_cpumask() \
	(host_gets++, (const struct cpumask *)&host_online)
#define scx_bpf_get_possible_cpumask() \
	(host_gets++, (const struct cpumask *)&host_possible)
#define scx_bpf_put_cpumask(m) ((void)(m), host_puts++)
#define bpf_map_lookup_elem(map, key) \
	host_lookup((const void *)(map), *(const u32 *)(key))
#define bpf_kptr_xchg(pp, v) host_xchg((pp), (v))

/* Only used by the direct move trial. No kernel lock or elapsed time. */
#define KERNEL_VERSION(x,y,z) ((x)*65536 + (y)*256 + (z))
#define LINUX_KERNEL_VERSION KERNEL_VERSION(7,0,0)
#define bpf_ksym_exists(name) 1
#ifdef REPLAY_AFFCACHE
static u32 host_mask_word_bytes;
#define bpf_core_field_size(field) host_mask_word_bytes
#endif
struct bpf_iter_scx_dsq { u64 id; };
static int bpf_iter_scx_dsq_new(struct bpf_iter_scx_dsq *it,u64 id,int flags)
{
	it->id = id;
	return flags;
}
static struct task_struct *scx_bpf_dsq_peek(u64 id)
{
	struct task_struct *p=dsq_head(id);
	if (p) {
		p->sampled.id = id;
		p->sampled.first_task = p;
		p->scx.dsq = &p->sampled;
	}
	return p;
}
static struct task_struct *bpf_iter_scx_dsq_next(struct bpf_iter_scx_dsq *it)
{
	return dsq_head(it->id);
}
static void bpf_iter_scx_dsq_destroy(struct bpf_iter_scx_dsq *it)
{
	it->id = SCX_DSQ_INVALID;
}
#include "cw-loop-host.h"
#include "cw-logic.h"

_Static_assert(LIST_SLOTS + 1 == HOST_LISTS, "the stand-in's list DSQs");
_Static_assert(SEL_ORDER == 1, "two groups");

static struct cpu_state *host_cs;	/* F's cpu_states, host_n of them */
static struct list_slot host_slots[LIST_SLOTS + 1];

#ifdef LOG_LIST_PROBES
static bool host_log_slot_probes;
static u32 host_slot_count, host_slot_probes[LIST_SLOTS];
#endif

static void *host_lookup(const void *map, u32 key)
{
	if (map == &cpu_states) {
		host_state_lookups++;
		return !host_no_state && key < host_n ? &host_cs[key] : NULL;
	}
	if (map == &list_slots) {
#ifdef LOG_LIST_PROBES
		if (host_log_slot_probes) {
			CHECK(host_slot_count < LIST_SLOTS);
			host_slot_probes[host_slot_count++] = key;
		}
#endif
		return key <= LIST_SLOTS ? &host_slots[key] : NULL;
	}
	if (map == &list_alone)
		return key == 0 ? &host_alone : NULL;
	if (map == &found_vtime) {
		host_found_lookups++;
		return key == 0 ? &host_found : NULL;
	}

	CHECK(!"a map with no stand-in");
	return NULL;
}

static struct task_struct tasks[MAX_T];
static struct task_struct *curr[SIM_CPUS];

/*
 * A new lifetime of the scheduler on @n CPU IDs, all possible and online,
 * as ops.init() leaves it: every CPU's progress at T0, no list published,
 * every DSQ empty, no idle CPU, no unsure DSQ, no refused move.
 */
static void reset(u32 n)
{
	u32 c, i;

	for (i = 1; i <= LIST_SLOTS; i++)
		if (host_slots[i].mask)
			free(host_slots[i].mask);
	memset(host_slots, 0, sizeof(host_slots));
	free(host_cs);
	host_cs = calloc(n, sizeof(*host_cs));
	CHECK(host_cs);
	host_n	 = n;
#ifdef REPLAY_AFFCACHE
	host_mask_word_bytes = sizeof(u64);
	cache_list_masks = cacheable_list_masks(n);
#endif
#ifdef LOG_AFFINITY_CACHE
	host_compare_bits = HOST_CPUS;
#endif
	host_now = T0;
	for (c = 0; c < n; c++)
		host_cs[c].h = T0;
	memset(&host_possible, 0, sizeof(host_possible));
	memset(&host_online, 0, sizeof(host_online));
	for (c = 0; c < n; c++) {
		set_cpu(c, &host_possible);
		set_cpu(c, &host_online);
	}
	nr_possible = n;
	memset(hq, 0, sizeof(hq));
	memset(moved_to, 0, sizeof(moved_to));
	host_move_target = SCX_DSQ_INVALID;
	host_move_calls = 0;
	memset(curr, 0, sizeof(curr));
	memset(tasks, 0, sizeof(tasks));
	memset(host_stats, 0, sizeof(host_stats));
	select_mode = LERTICK_SELECT_LEARN;
	host_alone = host_errors = host_kicks = host_found_lookups = 0;
	host_state_lookups = 0;
	host_no_state = false;
	host_log_heads = false;
	host_head_count = 0;
	host_gets = host_puts = 0;
	host_current	= NULL;
	host_this	= 0;
	host_idle	= -1;
	host_idle_picks = host_dfl_calls = 0;
	unsure_dsq	= SCX_DSQ_INVALID;
	memset(unsure_try, 0, sizeof(unsure_try));
	refuse_p   = NULL;
	refuse_cpu = refused = 0;
	refuse_dsq = SCX_DSQ_INVALID;
	kick_cpu   = -1;
	kick_flags = 0;
}

/* task @i, allowed on the CPUs of @m (IDs below 64), on CPU @cpu, enabled */
static struct task_struct *make(u32 i, u64 m, s32 cpu, u32 weight)
{
	struct task_struct *p = &tasks[i];

	CHECK(i < MAX_T);
	memset(p, 0, sizeof(*p));
	p->mask.bits[0]	    = m;
	p->cpus_ptr	    = &p->mask;
	p->nr_cpus_allowed  = __builtin_popcountll(m);
	p->cpu		    = cpu;
	p->pid		    = (int)i + 1;
	p->tgid		    = (int)i + 1;
	p->scx.weight	    = weight;
	p->scx.flags	    = SCX_TASK_QUEUED;
	p->scx.selected_cpu = -1;
	p->dsq		    = SCX_DSQ_INVALID;
	p->on		    = -1;
	p->stopped	    = host_now;
	lertick_enable(p);
	return p;
}

/* a task's new start on CPU @c at the clock: ops.running() there */
static void start(struct task_struct *p, s32 c)
{
	CHECK_ID(CK_TWICE, p->on < 0 && p->dsq == SCX_DSQ_INVALID);
	CHECK_ID(CK_ELIGIBLE, test_cpu(c, p->cpus_ptr));
	p->cpu	  = c;
	p->on	  = c;
	host_this = (u32)c;
	p->runs++;
	lertick_running(p);
	curr[c] = p;
}

/*
 * CPU @c's slice end (or its pick from idle): F's dispatch with the task
 * that ran as @prev, then, if a task was moved here, the switch:
 * ops.stopping() and ops.enqueue() of @prev, ops.running() of the next.
 * Returns the retries F asked for (a slice of 1).
 */
static u32 schedule_cpu(s32 c)
{
	struct task_struct *prev = curr[c], *next;

	host_this   = (u32)c;
	moved_to[c] = NULL;
	if (prev)
		prev->scx.slice = 0;
	rescan_base = host_stats[LERTICK_STAT_RESCANS];
	memset(unsure_try, 0, sizeof(unsure_try));
	lertick_dispatch(c, prev);
	next	    = moved_to[c];
	moved_to[c] = NULL;
	if (!next) {
		if (!prev)
			return 0;
		CHECK_ID(CK_SLICE, prev->scx.slice == slice_ns ||
					   prev->scx.slice == 1);
		return prev->scx.slice == 1;
	}
	if (prev) {
		lertick_stopping(prev, true);
		curr[c]	      = NULL;
		prev->on      = -1;
		prev->stopped = host_now;
		host_this     = (u32)c;
		lertick_enqueue(prev, 0);
	}
	start(next, c);
	return 0;
}

/* one slice of the clock: each CPU of @cpus (a mask) that runs a task ran Q */
static void tick(u64 cpus)
{
	u32 c;

	host_now += Q;
	for (c = 0; c < host_n; c++) {
		if (!((cpus >> c) & 1) || !curr[c])
			continue;
		curr[c]->se.sum_exec_runtime += Q;
		curr[c]->served += Q;
	}
}

/* @p, running, goes to sleep: ops.stopping() with runnable false */
static void sleep_task(struct task_struct *p)
{
	s32 c = p->on;

	CHECK(c >= 0 && curr[c] == p);
	host_this = (u32)c;
	lertick_stopping(p, false);
	curr[c]	     = NULL;
	p->on	     = -1;
	p->stopped   = host_now;
	p->scx.flags = 0;
}

/*
 * The kernel's part of a wakeup of @p, which select_cpu already picked
 * @cpu for: @p's CPU and selected_cpu set to @sel and @cpu, then
 * ops.enqueue() with @enq_flags on @cpu's run queue.
 */
static void kernel_enqueue(struct task_struct *p, s32 sel, s32 cpu,
			   u64 enq_flags)
{
	p->scx.selected_cpu = sel;
	p->cpu		    = cpu;
	p->scx.flags	    = SCX_TASK_QUEUED;
	host_this	    = (u32)cpu;
	lertick_enqueue(p, enq_flags);
}

/* a sync wakeup of @p by @w, current on CPU @on, @w's nvcsw @nv: the pick */
static s32 sync_wake(struct task_struct *w, s32 on, struct task_struct *p,
		     unsigned long nv)
{
	host_current = w;
	host_this    = (u32)on;
	w->nvcsw     = nv;
	u32 calls = host_idle_picks;
	s32 cpu = lertick_select_cpu(p, p->cpu, SCX_WAKE_TTWU | SCX_WAKE_SYNC);
	tried = host_idle_picks != calls;
	CHECK_ID(CK_PICK, host_idle_picks == calls + (tried ? 1 : 0));
	return cpu;
}

/* Hand-derived table from continuous-wrong. The observed action comes
 * from a real idle helper call, even when it found no idle CPU. */
enum { ARM_ALT, ARM_N, KIND_OWN, KIND_REF };
struct want {
	unsigned long nv;
	s8 v0, v1;
	u8 group, known, seen, valid, owned, last, arm, kind, judged, error;
};

static const struct want seq[10] = {
	/* nv	v0  v1 grp known seen valid owned last arm  kind  jd err */
	{ 100,	 0,  0, 0, 0, 1, 0, 0, 0, ARM_N,   KIND_REF, 0, 0 },
	{ 101,	 0,  0, 0, 0, 2, 1, 0, 0, ARM_N,   KIND_REF, 0, 0 },
	{ 102,	-1,  0, 0, 1, 3, 1, 1, 0, ARM_N,   KIND_OWN, 0, 0 },
	{ 102,	 0,  0, 1, 1, 3, 1, 0, 0, ARM_N,   KIND_REF, 1, 1 },
	{ 102,	 0,  1, 1, 3, 3, 1, 1, 1, ARM_ALT, KIND_OWN, 0, 0 },
	{ 103,	 0,  0, 0, 3, 3, 1, 1, 0, ARM_N,   KIND_OWN, 1, 1 },
	{ 103,	 1,  0, 1, 3, 3, 1, 1, 0, ARM_N,   KIND_OWN, 1, 1 },
	{ 103,	 1,  1, 1, 3, 3, 1, 1, 1, ARM_ALT, KIND_OWN, 1, 1 },
	{ 104,	 1,  0, 0, 3, 3, 1, 1, 1, ARM_ALT, KIND_OWN, 1, 1 },
	{ 105,	 0,  0, 0, 3, 3, 1, 1, 0, ARM_N,   KIND_OWN, 1, 1 },
};

/* a case's one completion line, from its end */
static void done(const char *name)
{
	printf("done %s\n", name);
}

/* the unsure DSQ's reads in the last dispatch, by try: 1, 1, 1, 2 */
static bool tries_1112(void)
{
	static const u32 want[8] = { 1, 1, 1, 2 };

	return !memcmp(unsure_try, want, sizeof(want));
}

/* the learner of @w and the pick for @p as @e has them, count @e->nv + @d */
static void check_event(const struct task_struct *w,
			const struct task_struct *p, const struct want *e,
			unsigned long d, int id)
{
	const struct sel_learn *sl = &w->ctx.sl;

	CHECK_ID(id, sl->count == e->nv + d);
	CHECK_ID(id, sl->votes[0] == e->v0 && sl->votes[1] == e->v1);
	CHECK_ID(id, sl->group == e->group && sl->known == e->known &&
			     sl->seen == e->seen && sl->valid == e->valid);
	(void)p;
	CHECK_ID(CK_PICK, tried == (e->arm == ARM_ALT));
}

/*
 * The table: events 1 to 10, no idle CPU, so X and K both return this
 * CPU (0); then the increments 0, 0, 1, 1 three times from event 10, the
 * state of event 6 with a count 2 higher each time: X, K, K, X, each
 * prediction wrong at the next event (judged from the action and following count).
 */
static void case_table(void)
{
	struct task_struct *w, *p;
	unsigned long nv = 105;
	int i, k;

	reset(4);
	w = make(0, 0xf, 0, 100);
	p = make(1, 0xf, 1, 100);
	for (i = 0; i < 10; i++) {
		CHECK_ID(CK_PICK, sync_wake(w, 0, p, seq[i].nv) == 0);
		check_event(w, p, &seq[i], 0, CK_PREDICT);
	}
	for (k = 1; k <= 3; k++) {
		static const unsigned long inc[4] = { 0, 0, 1, 1 };

		for (i = 0; i < 4; i++) {
			nv += inc[i];
			CHECK_ID(CK_PICK, sync_wake(w, 0, p, nv) == 0);
			/* events 7 to 10, counts 2k higher */
			check_event(w, p, &seq[6 + i], 2 * (unsigned long)k,
				    CK_CYCLE);
			CHECK_ID(CK_CYCLE, tried != (inc[(i + 1) % 4] == 0));
		}
	}
	/* K tried the idle pick: events 5, 8 and 9, then 2 a cycle */
	CHECK_ID(CK_PICK, host_idle_picks == 3 + 6);
	CHECK_ID(CK_PICK, host_dfl_calls == 0);
	done(__func__);
}

/*
 * K with an idle CPU and without: the table again, then one more cycle
 * with CPU 3 idle at its first K. That K takes CPU 3 (helper succeeds); the
 * next K finds none and returns this CPU (helper fails), its arm still
 * ARM_ALT.
 */
static void case_idle(void)
{
	struct task_struct *w, *p;
	int i;

	reset(4);
	w = make(0, 0xf, 0, 100);
	p = make(1, 0xf, 1, 100);
	for (i = 0; i < 10; i++)
		sync_wake(w, 0, p, seq[i].nv);
	CHECK_ID(CK_IDLE, sync_wake(w, 0, p, 105) == 0);	/* X */
	host_idle = 3;
	CHECK_ID(CK_IDLE, sync_wake(w, 0, p, 105) == 3);	/* K, idle */
	CHECK_ID(CK_IDLE, tried && host_idle == -1);
	CHECK_ID(CK_IDLE, sync_wake(w, 0, p, 106) == 0);	/* K, none */
	CHECK_ID(CK_IDLE, tried);
	CHECK_ID(CK_IDLE, sync_wake(w, 0, p, 107) == 0);	/* X */
	CHECK_ID(CK_IDLE, !tried);
	done(__func__);
}

/* two learners alike, field by field (their padding is not compared) */
static bool same_sl(const struct sel_learn *a, const struct sel_learn *b)
{
	return a->count == b->count && !memcmp(a->votes, b->votes, sizeof(a->votes)) &&
	       a->group == b->group && a->known == b->known &&
	       a->seen == b->seen && a->valid == b->valid;
}

/*
 * Wakeups that must leave the waker's votes alone, each with a count that
 * would move them: a target allowed on 2 of the 4 CPUs (not C's: the
 * default pick, prev_cpu 1), an async wakeup (this CPU, KIND_OTHER), a
 * target without task storage (this CPU), and a self-wakeup, a defensive
 * branch only: Linux v7.0 core.c lines 4099-4122 return early for it.
 */
static void case_novote(void)
{
	struct task_struct *w, *p, *q, *r;
	struct sel_learn wl, pl;
	int i;

	reset(4);
	w = make(0, 0xf, 0, 100);
	p = make(1, 0xf, 1, 100);
	q = make(2, 0x3, 1, 100);
	r = make(3, 0xf, 1, 100);
	r->no_ctx = true;
	for (i = 0; i < 6; i++)
		sync_wake(w, 0, p, seq[i].nv);
	wl = w->ctx.sl;
	pl = p->ctx.sl;
	CHECK_ID(CK_NOVOTE, sync_wake(w, 0, q, 200) == 1);
	CHECK_ID(CK_NOVOTE, host_dfl_calls == 1);
	CHECK_ID(CK_NOVOTE, !tried);
	CHECK_ID(CK_NOVOTE, same_sl(&w->ctx.sl, &wl));
	host_current = w;
	w->nvcsw     = 201;
	CHECK_ID(CK_NOVOTE, lertick_select_cpu(p, 1, SCX_WAKE_TTWU) == 0);
	CHECK_ID(CK_NOVOTE, host_stats[LERTICK_STAT_IDLE_FIRST] == 1);
	CHECK_ID(CK_NOVOTE, same_sl(&w->ctx.sl, &wl));
	CHECK_ID(CK_NOVOTE, sync_wake(w, 0, r, 202) == 0);
	CHECK_ID(CK_NOVOTE, same_sl(&w->ctx.sl, &wl));
	CHECK_ID(CK_NOVOTE, sync_wake(p, 0, p, 203) == 0);	/* p wakes p */
	CHECK_ID(CK_NOVOTE, !tried);
	CHECK_ID(CK_NOVOTE, same_sl(&p->ctx.sl, &pl) &&
				    same_sl(&w->ctx.sl, &wl));
	done(__func__);
}

/* Fixed arms must use the same eligibility test, ignore history and
 * leave it unchanged. Exercise the negative outcome of an idle pick. */
static void case_fixed(void)
{
	struct task_struct *w, *p, *q;
	struct sel_learn before;
	int i;

	reset(4);
	w = make(0, 0xf, 0, 100);
	p = make(1, 0xf, 1, 100);
	q = make(2, 0x3, 1, 100);
	for (i = 0; i < 5; i++)
		sync_wake(w, 0, p, seq[i].nv);
	before = w->ctx.sl;
	host_idle = 3;
	select_mode = LERTICK_SELECT_CURRENT;
	CHECK_ID(CK_DIAG, sync_wake(w, 0, p, 102) == 0 && !tried && host_idle == 3);
	select_mode = LERTICK_SELECT_IDLE;
	CHECK_ID(CK_DIAG, sync_wake(w, 0, q, 110) == 1 && !tried && host_idle == 3);
	CHECK_ID(CK_DIAG, sync_wake(w, 0, p, 110) == 3 && tried && host_idle == -1);
	CHECK_ID(CK_DIAG, sync_wake(w, 0, p, 111) == 0 && tried);
	CHECK_ID(CK_DIAG, host_stats[LERTICK_STAT_IDLE_FIRST] == 3);
	CHECK_ID(CK_DIAG, host_stats[LERTICK_STAT_IDLE_FOUND] == 1);
	CHECK_ID(CK_DIAG, same_sl(&before, &w->ctx.sl));
	done(__func__);
}

/*
 * Layer 2, the world of the first two cases, on 4 CPUs: A (all CPUs,
 * weight 100) runs on CPU 0; P1 (CPU 1 only) runs on CPU 1; L (CPU 1 only)
 * is queued there later; U (all CPUs) waits in CPU 2's preferred DSQ,
 * whose head reads are all made unsure; T (all CPUs, weight 25) ran one
 * slice on CPU 3 early and sleeps, its position T0 + 5Q (first key T0 +
 * Q, then a slice at weight 25: 4Q), CPU 3's progress T0 + Q. A's first
 * key is then T0 + 2Q, P1's T0 + Q. After 10 slices CPU 0's progress is
 * T0 + 12Q, CPU 1's T0 + 11Q, and L's first key T0 + 12Q.
 */
struct world {
	struct task_struct *a, *p1, *l, *u, *t;
};

static void build(struct world *x)
{
	int r;

	reset(4);
	x->a  = make(0, 0xf, 0, 100);
	x->p1 = make(1, 0x2, 1, 100);
	x->l  = make(2, 0x2, 1, 100);
	x->u  = make(3, 0xf, 2, 100);
	x->t  = make(4, 0xf, 3, 25);
	host_this = 3;
	lertick_enqueue(x->t, 0);
	CHECK_ID(CK_SETUP, x->t->dsq == PREFERRED_DSQ(3));
	schedule_cpu(3);
	CHECK_ID(CK_SETUP, curr[3] == x->t);
	tick(1 << 3);
	sleep_task(x->t);
	CHECK_ID(CK_SETUP, x->t->ctx.usage == 4 * Q && x->t->ctx.frac == 0);
	host_this = 0;
	lertick_enqueue(x->a, 0);
	host_this = 1;
	lertick_enqueue(x->p1, 0);
	schedule_cpu(0);
	schedule_cpu(1);
	CHECK_ID(CK_SETUP, curr[0] == x->a && curr[1] == x->p1);
	for (r = 0; r < 10; r++) {
		tick(0x3);
		schedule_cpu(0);
		schedule_cpu(1);
		CHECK_ID(CK_SETUP, curr[0] == x->a && curr[1] == x->p1);
	}
	host_this = 1;
	lertick_enqueue(x->l, 0);
	host_this = 2;
	lertick_enqueue(x->u, 0);
	CHECK_ID(CK_SETUP, x->l->dsq == CPU_DSQ(1) &&
				   x->u->dsq == PREFERRED_DSQ(2));
	unsure_dsq = PREFERRED_DSQ(2);
}

/*
 * T's wakeup by A on CPU 0: with A's learner cold, C picks X, this CPU 0,
 * and enqueue() puts T in CPU 0's preferred DSQ. With @k, A's learner is
 * set to the table's event 4 (count 102) and A's count stays 102: event 5,
 * K, which takes the idle CPU 3, and T waits in CPU 3's preferred DSQ.
 */
static void wake_t(struct world *x, bool k)
{
	static const struct sel_learn ev4 = {
		.count = 102, .group = 1, .known = 1, .seen = 3, .valid = 1,
	};
	s32 cpu;

	if (k) {
		x->a->ctx.sl = ev4;
		host_idle    = 3;
	}
	cpu = sync_wake(x->a, 0, x->t, k ? 102 : 100);
	CHECK_ID(CK_PLACE, cpu == (k ? 3 : 0));
	CHECK_ID(CK_PLACE, tried == k);
	kernel_enqueue(x->t, cpu, cpu, SCX_ENQ_WAKEUP | SCX_ENQ_CPU_SELECTED);
	CHECK_ID(CK_PLACE, x->t->dsq == PREFERRED_DSQ(cpu));

}

/*
 * The same state, the same clock, the other arm: T's key, position,
 * usage, weight and list are F's alone (a woken task's key is its
 * position raised to its list's progress less a slice, read over every
 * CPU of the list: T0 + 12Q - Q = T0 + 11Q); only the DSQ differs.
 */
static void case_samekey(void)
{
	struct world x;
	u64 vt, pos, usage, now;
	u32 w, list;

	build(&x);
	wake_t(&x, false);
	vt    = x.t->scx.dsq_vtime;
	CHECK_ID(CK_SAMEKEY, vt == T0 + 11 * Q);
	pos   = x.t->ctx.pos;
	usage = x.t->ctx.usage;
	w     = x.t->ctx.w;
	list  = x.t->ctx.list;
	now   = host_now;
	build(&x);
	wake_t(&x, true);
	CHECK_ID(CK_SAMEKEY, host_now == now);
	CHECK_ID(CK_SAMEKEY, x.t->scx.dsq_vtime == vt && x.t->ctx.pos == pos);
	CHECK_ID(CK_SAMEKEY, x.t->ctx.usage == usage && x.t->ctx.w == w &&
				     x.t->ctx.list == list && list == LIST_ALL);
	done(__func__);
}

/*
 * T, woken by X into busy CPU 0's preferred DSQ at T0 + 11Q (see build()):
 * L's key T0 + 12Q, and P1's T0 + 12Q at its slice end. CPU 1's slice
 * ends: tries 1 to 3 read U's DSQ once each and end unsure; the last
 * reads it twice, leaves it out, and takes T from CPU 0's preferred DSQ:
 * reads 1, 1, 1, 2 by try, U still there. T runs one slice on CPU 1 and
 * is charged once: at weight 25, Q * 100 * 256 / 25 = 1,024,000,000, so
 * usage plus 4,000,000, frac 0. T's position is then T0 + 15Q, past L's
 * T0 + 12Q: at the next slice end (reads 1, 1, 1, 2 again) L runs, and T
 * is queued again in CPU 1's preferred DSQ at T0 + 15Q, 3 slices past its
 * list's progress, so put_back_key() keeps key_budget()'s key.
 */
static void case_remote(void)
{
	struct world x;

	build(&x);
	wake_t(&x, false);
	CHECK_ID(CK_SETUP, x.t->scx.dsq_vtime == T0 + 11 * Q &&
				   x.l->scx.dsq_vtime == T0 + 12 * Q);
	tick(0x3);
	schedule_cpu(1);
	CHECK_ID(CK_REMOTE, curr[1] == x.t && x.t->on == 1);
	CHECK_ID(CK_UNSURE, tries_1112() && x.u->dsq == PREFERRED_DSQ(2));
	CHECK_ID(CK_REQUEUE, x.p1->dsq == CPU_DSQ(1) && x.l->dsq == CPU_DSQ(1));
	CHECK_ID(CK_CHARGE, x.t->ctx.usage == 4 * Q);	/* its early slice */
	tick(0x3);
	schedule_cpu(1);
	CHECK_ID(CK_UNSURE, tries_1112() && x.u->dsq == PREFERRED_DSQ(2));
	CHECK_ID(CK_SERVED, x.t->served == 2 * Q && x.t->runs == 2);
	CHECK_ID(CK_CHARGE, x.t->ctx.usage == 8 * Q && x.t->ctx.frac == 0);
	CHECK_ID(CK_REQUEUE, curr[1] == x.l && x.t->on < 0);
	CHECK_ID(CK_REQUEUE, x.t->dsq == PREFERRED_DSQ(1) &&
				     x.t->scx.dsq_vtime == T0 + 15 * Q);
	CHECK_ID(CK_SETUP, !host_errors);
	done(__func__);
}

/*
 * case_remote with T's move refused once (section 8): a forced false from
 * the move, a branch check only, not a timing Linux must reach. CPU 1's
 * last try finds T as before (reads 1, 1, 1, 2), and its move from CPU 0's
 * preferred DSQ fails before anything changes. The tries are used up: one
 * retry counted, CPU 1 kicked with SCX_KICK_PREEMPT (P1 is still queued
 * and running on), P1 given a slice of 1; T still waits. The kick lands:
 * CPU 1 dispatches again at the same time, P1's run not charged again,
 * and takes T (reads 1, 1, 1, 2). T then runs a slice, charged once,
 * 4,000,000; U and L still wait. Charges, against the service counted
 * here: P1 ran 10 slices in build(), 10Q; its 11th is charged once, at
 * the first dispatch, 11Q; the second dispatch and P1's stop, with no
 * time between, leave it 11Q. T has 4Q before it runs and 8Q after. One
 * kick is sent. The second dispatch is called by hand: the kick's
 * delivery, an interrupt, is not played.
 */
static void case_remote_fail(void)
{
	struct world x;
	u64 retries, kicks;

	build(&x);
	wake_t(&x, false);
	refuse_p   = x.t;
	refuse_cpu = 1;
	refuse_dsq = PREFERRED_DSQ(0);
	retries	   = host_stats[LERTICK_STAT_DISPATCH_RETRIES];
	kicks	   = host_kicks;
	CHECK_ID(CK_CHARGE, x.p1->ctx.usage == 10 * Q);
	CHECK_ID(CK_CHARGE, x.p1->served == 10 * Q);
	tick(0x3);
	CHECK_ID(CK_REFUSE, schedule_cpu(1) == 1);
	CHECK_ID(CK_REFUSE, host_kicks == kicks + 1);
	CHECK_ID(CK_CHARGE, x.p1->ctx.usage == 11 * Q);
	CHECK_ID(CK_CHARGE, x.p1->served == 11 * Q);
	CHECK_ID(CK_REFUSE, refused == 1 && tries_1112());
	CHECK_ID(CK_REFUSE,
		 host_stats[LERTICK_STAT_DISPATCH_RETRIES] == retries + 1);
	CHECK_ID(CK_REFUSE, kick_cpu == 1 && kick_flags == SCX_KICK_PREEMPT);
	CHECK_ID(CK_REFUSE, curr[1] == x.p1 && x.p1->scx.slice == 1);
	CHECK_ID(CK_REFUSE, x.t->dsq == PREFERRED_DSQ(0) && x.t->on < 0);
	CHECK_ID(CK_REFUSE, x.u->dsq == PREFERRED_DSQ(2) &&
				    x.l->dsq == CPU_DSQ(1));
	schedule_cpu(1);		/* the kick lands: no time has passed */
	CHECK_ID(CK_REFUSE, curr[1] == x.t && refused == 1 && tries_1112());
	CHECK_ID(CK_REFUSE, x.p1->dsq == CPU_DSQ(1) && x.p1->on < 0);
	CHECK_ID(CK_CHARGE, x.p1->ctx.usage == 11 * Q);
	CHECK_ID(CK_CHARGE, x.p1->served == 11 * Q);
	CHECK_ID(CK_CHARGE, x.t->ctx.usage == 4 * Q);	/* its early slice */
	tick(0x3);
	schedule_cpu(1);
	CHECK_ID(CK_SERVED, x.t->served == 2 * Q && x.t->runs == 2);
	CHECK_ID(CK_CHARGE, x.t->ctx.usage == 8 * Q && x.t->ctx.frac == 0);
	CHECK_ID(CK_REFUSE, x.u->dsq == PREFERRED_DSQ(2));
	CHECK_ID(CK_SETUP, !host_errors);
	done(__func__);
}

/*
 * Section 8: the wrong cycle through real service. W (all CPUs, weight
 * 100) runs on CPU 0 all along and wakes T; P1 (CPU 1 only, weight 50, 2Q
 * a slice) runs on CPU 1; CPUs 2 and 3 are idle. T (all CPUs, weight 100)
 * gets 11 sync wakeups from W, W's learner never reset: events 1 to 10 of
 * the table, then event 11 (count 105 again), event 7's state with the
 * count 2 higher, which judges event 10. The inputs, per event: W's nvcsw
 * and the idle CPU (wrong_in[]); the clock moves Q at each tick. Each
 * wakeup is queued on the CPU returned and dispatched, run, served one slice, put to sleep and charged once,
 * Q at weight 100: T's usage is e x Q before event e's select (e from 0)
 * and as it starts to run, and (e + 1) x Q once it stops, as are its
 * served time and sum_exec_runtime; frac stays 0. X, and K given no idle
 * CPU (events 5 and 9: the case sets none; CPUs 2 and 3 run no task in
 * this stand-in), return busy CPU 0, and CPU 1's dispatch at its slice
 * end takes T from CPU 0's preferred DSQ. T's first key is first_key()'s,
 * its list's progress + Q; from its second wakeup on, the wake floor, its
 * list's progress less Q; both below P1's next key. K with CPU 3 idle
 * (event 8) returns CPU 3, which takes T. Each of seven forecasts is checked
 * against the following real count input (the last one at event 11). A wrong prediction is only that: nothing here says a
 * pick is slower.
 */
static const struct { unsigned long nv; s32 idle, cpu; } wrong_in[11] = {
	{ 100, -1, 0 }, { 101, -1, 0 }, { 102, -1, 0 }, { 102, -1, 0 },
	{ 102, -1, 0 },			/* event 5, K: no idle CPU */
	{ 103, -1, 0 }, { 103, -1, 0 },
	{ 103, 3, 3 },			/* event 8, K: CPU 3 idle, taken */
	{ 104, -1, 0 },			/* event 9, K: no idle CPU */
	{ 105, -1, 0 }, { 105, -1, 0 },
};


static void case_wrong(void)
{
	struct task_struct *w, *p1, *t;
	int errors = 0;
	int e;

	reset(4);
	w  = make(0, 0xf, 0, 100);
	p1 = make(1, 0x2, 1, 50);
	t  = make(2, 0xf, 1, 100);
	t->scx.flags = 0;		/* T sleeps until its first wakeup */
	host_this = 0;
	lertick_enqueue(w, 0);
	host_this = 1;
	lertick_enqueue(p1, 0);
	schedule_cpu(0);
	schedule_cpu(1);
	CHECK_ID(CK_SETUP, curr[0] == w && curr[1] == p1);
	for (e = 0; e < 11; e++) {
		const struct want *x = e < 10 ? &seq[e] : &seq[6];
		const u64 had = (u64)e * Q;	/* e slices so far */
		s32 cpu, run;

		CHECK_ID(CK_CHARGE, t->ctx.usage == had && t->ctx.frac == 0);
		CHECK_ID(CK_SERVED, t->served == had &&
					    t->se.sum_exec_runtime == had);
		host_idle = wrong_in[e].idle;
		if (x->judged) {
			missed = tried != (wrong_in[e].nv == wrong_in[e-1].nv);
			errors += missed;
			CHECK_ID(CK_WRONG, missed);
		}
		cpu = sync_wake(w, 0, t, wrong_in[e].nv);
		check_event(w, t, x, e < 10 ? 0 : 2, CK_WRONG);
		CHECK_ID(CK_WRONG, cpu == wrong_in[e].cpu);
		kernel_enqueue(t, cpu, cpu,
			       SCX_ENQ_WAKEUP | SCX_ENQ_CPU_SELECTED);
		CHECK_ID(CK_WRONG, t->dsq == PREFERRED_DSQ(cpu));
		if (cpu == 0) {
			/* busy CPU 0: CPU 1's slice ends first and takes T */
			tick(0x3);
			schedule_cpu(1);
			CHECK_ID(CK_WRONG, curr[1] == t);
			schedule_cpu(0);
			run = 1;
		} else {
			schedule_cpu(cpu);	/* the idle CPU picks T */
			CHECK_ID(CK_WRONG, curr[cpu] == t);
			run = cpu;
		}
		CHECK_ID(CK_WRONG, curr[0] == w);

		/* started, not yet charged: nothing added at the run */
		CHECK_ID(CK_CHARGE, t->ctx.usage == had && t->ctx.frac == 0);
		tick(0x3 | 1ULL << run);
		sleep_task(t);
		CHECK_ID(CK_SERVED, t->served == had + Q &&
					    t->se.sum_exec_runtime == had + Q);
		CHECK_ID(CK_CHARGE, t->ctx.usage == had + Q);
		CHECK_ID(CK_CHARGE, t->ctx.frac == 0);
		/* the others' slices end: P1 back on CPU 1, W on CPU 0 */
		schedule_cpu(1);
		schedule_cpu(0);
		CHECK_ID(CK_WRONG, curr[0] == w && curr[1] == p1);
	}
	CHECK_ID(CK_WRONG, errors == 7);
	CHECK_ID(CK_CHARGE, t->ctx.usage == 11 * Q);
	CHECK_ID(CK_SERVED, t->served == 11 * Q);
	CHECK_ID(CK_SETUP, !host_errors);
	done(__func__);
}

/*
 * T2, bound to CPU 2, waits there with its first key, CPU 2's progress +
 * Q; B2 (all CPUs, weight 25: 4Q a slice) runs on CPU 2. B2 wakes N1 and
 * N2 (all CPUs, new) with sync wakeups: its learner is cold, C picks X,
 * CPU 2, and both wait in CPU 2's preferred DSQ, their first keys the
 * all-CPU list's progress + Q. Keys: B2's first key is T0 + Q, and its
 * first two slices take CPU 2's progress to T0 + 9Q, so T2's, N1's and
 * N2's keys are all T0 + 10Q, queued at the same jiffy. At the end of
 * B2's third slice T2 runs: CPU 2's own DSQ is weighed first and wins the
 * tie, and B2's key is then T0 + 13Q. N1 and N2 still wait. T2 runs one
 * slice, charged Q exactly at weight 100; at the next slice end N1 (T0 +
 * 10Q, queued before N2) runs before T2 (T0 + 11Q), which is queued again
 * on CPU 2. The sync TTWU wakeups here stand for a new task's first
 * queueing as a wakeup; a real fork carries SCX_WAKE_FORK and never
 * reaches C.
 */
static void case_bound(void)
{
	struct task_struct *b2, *t2, *n1, *n2;
	s32 cpu;
	int r;

	reset(4);
	b2 = make(0, 0xf, 2, 25);
	t2 = make(1, 0x4, 2, 100);
	n1 = make(2, 0xf, 0, 100);
	n2 = make(3, 0xf, 1, 100);
	host_this = 2;
	lertick_enqueue(b2, 0);
	schedule_cpu(2);
	CHECK_ID(CK_SETUP, curr[2] == b2);
	for (r = 0; r < 2; r++) {
		tick(1 << 2);
		schedule_cpu(2);
		CHECK_ID(CK_SETUP, curr[2] == b2);
	}
	host_this = 2;
	lertick_enqueue(t2, 0);
	CHECK_ID(CK_SETUP, t2->dsq == CPU_DSQ(2));
	cpu = sync_wake(b2, 2, n1, 100);
	CHECK_ID(CK_PLACE, cpu == 2 && !tried);
	kernel_enqueue(n1, cpu, cpu, SCX_ENQ_WAKEUP | SCX_ENQ_CPU_SELECTED);
	cpu = sync_wake(b2, 2, n2, 101);
	CHECK_ID(CK_PLACE, cpu == 2 && !tried);
	kernel_enqueue(n2, cpu, cpu, SCX_ENQ_WAKEUP | SCX_ENQ_CPU_SELECTED);
	CHECK_ID(CK_PLACE, n1->dsq == PREFERRED_DSQ(2) &&
				   n2->dsq == PREFERRED_DSQ(2));
	CHECK_ID(CK_BOUND, t2->scx.dsq_vtime == T0 + 10 * Q &&
				   n1->scx.dsq_vtime == T0 + 10 * Q &&
				   n2->scx.dsq_vtime == T0 + 10 * Q);
	CHECK_ID(CK_BOUND, n1->scx.runnable_at == t2->scx.runnable_at &&
				   n2->scx.runnable_at == t2->scx.runnable_at);
	tick(1 << 2);
	schedule_cpu(2);
	CHECK_ID(CK_BOUND, curr[2] == t2);
	CHECK_ID(CK_BOUND, n1->dsq == PREFERRED_DSQ(2) &&
				   n2->dsq == PREFERRED_DSQ(2));
	tick(1 << 2);
	schedule_cpu(2);
	CHECK_ID(CK_SERVED, t2->served == Q && t2->runs == 1);
	CHECK_ID(CK_CHARGE, t2->ctx.usage == Q && t2->ctx.frac == 0);
	CHECK_ID(CK_BOUND, curr[2] == n1 && t2->dsq == CPU_DSQ(2));
	CHECK_ID(CK_SETUP, !host_errors);
	done(__func__);
}

int main(void)
{
	setvbuf(stdout, NULL, _IONBF, 0);
	/* layer 1 */
	case_table();
	case_idle();
	case_novote();
	case_fixed();
	/* layer 2 */
	case_samekey();
	case_remote();
	case_remote_fail();
	case_wrong();
	case_bound();
	printf("all checks passed\n");
	return 0;
}
