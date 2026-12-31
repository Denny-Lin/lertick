# SPDX-License-Identifier: GPL-2.0
"""Each trial starts from the same source. Do not stack the experiments."""
import hashlib
import sys
from pathlib import Path

def replace(src, old, new):
    if src.count(old) != 1:
        raise ValueError(old)
    return src.replace(old, new)

def local_move(src):
    a = src.index('__noinline bool move_found(')
    b = src.index('\n}', a)+2
    return replace(src, src[a:b], '''__noinline bool move_found(u64 dsq, s32 cpu, u64 vtime)
{
	struct bpf_iter_scx_dsq it;
	struct task_struct *p = NULL;
	struct scx_dispatch_q *q;
	bool moved = false;

	if (bpf_iter_scx_dsq_new(&it, dsq, 0))
		goto out;
	/*
	 * The local rq lock spans iterator initialization and this read.
	 * A task on that rq cannot have joined between the two. An arrival
	 * from another rq may be too new. In that case keep the iterator's
	 * original cutoff and use next(), including on a changed head.
	 */
	if (bpf_ksym_exists(scx_bpf_dsq_peek) &&
	    LINUX_KERNEL_VERSION >= KERNEL_VERSION(7, 0, 0) &&
	    (u32)cpu == bpf_get_smp_processor_id()) {
		p = scx_bpf_dsq_peek(dsq);
		if (p) {
			q = p->scx.dsq;
			if (!q || q->id != dsq || scx_bpf_task_cpu(p) != cpu ||
			    READ_ONCE(q->first_task) != p)
				p = NULL;
		}
	}
	if (!p)
		p = bpf_iter_scx_dsq_next(&it);
	if (p && !time_after(p->scx.dsq_vtime, vtime) &&
	    bpf_cpumask_test_cpu(cpu, p->cpus_ptr) &&
	    (!p->migration_disabled || scx_bpf_task_cpu(p) == cpu))
		moved = scx_bpf_dsq_move(&it, p,
					 SCX_DSQ_LOCAL_ON | (u32)cpu, 0);
out:
	bpf_iter_scx_dsq_destroy(&it);
	return moved;
}''')

def scan(src):
    # Four words of published list IDs, regardless of CPU count. The
    # 64-bit walk inside a nonempty word remains a numeric BPF iterator.
    return replace(src, 'bpf_for(i, 0, LIST_WORDS) {',
                   'for (i = 0; i < LIST_WORDS; i++) {')

def foundarg(src):
    src = replace(src, '__noinline u64 earliest_queue(s32 cpu, u32 plist, u64 pk, bool last)',
                  '__noinline u64 earliest_queue(s32 cpu, u32 plist, u64 pk, bool last,\n'
                  '\t\t\t      struct found_key *found)')
    src = replace(src, '\tstruct found_key *found;\n\tu32 zero = 0;\n\n\tweigh(',
                  '\tweigh(')
    src = replace(src, '''	if (sc.dsq != SCX_DSQ_INVALID) {
		found = bpf_map_lookup_elem(&found_vtime, &zero);
		if (found) {
			found->raw = sc.raw;
			found->cmp = sc.cmp;
		}
	}''', '''	if (found && sc.dsq != SCX_DSQ_INVALID) {
		found->raw = sc.raw;
		found->cmp = sc.cmp;
	}''')
    return replace(src, 'i == DISPATCH_TRIES - 1);',
                   'i == DISPATCH_TRIES - 1, found);')


def stackkey(src):
    src = foundarg(src)
    src = replace(src, '''struct {
	__uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
	__uint(max_entries, 1);
	__type(key, u32);
	__type(value, struct found_key);
} found_vtime SEC(".maps");

''', '')
    return replace(src, '''	struct found_key *found;
	u32 i, from = 0, zero = 0;

	found = bpf_map_lookup_elem(&found_vtime, &zero);
''', '''	struct found_key key = {};
	struct found_key *found = &key;
	u32 i, from = 0;
''')


def shiftarg(src):
    src = replace(src, '''__noinline u64 shared_shift(u32 list, s32 cpu, u64 f, bool whole)
{
	struct cpu_state *st = cpu_state(cpu);''', '''__noinline u64 shared_shift(u32 list, struct cpu_state *st, u64 f, bool whole)
{''')
    for old, new in (
        ('list_shift(u32 list, s32 cpu, u64 f, bool whole)',
         'list_shift(u32 list, struct cpu_state *st, u64 f, bool whole)'),
        ('return shared_shift(list, cpu, f, whole);',
         'return shared_shift(list, st, f, whole);'),
        ('u64 at, u32 list, s32 cpu, bool whole)',
         'u64 at, u32 list, struct cpu_state *st,\n\t\t\t\t       bool whole)'),
        ('cmp = list_shift(list, cpu, f, whole);',
         'cmp = list_shift(list, st, f, whole);'),
        ('s32 cpu)\n{\n\tu64 raw, at = 0;',
         's32 cpu, struct cpu_state *st)\n{\n\tu64 raw, at = 0;'),
        ('weigh_head(sc, dsq, 0, 0, list, cpu, false);',
         'weigh_head(sc, dsq, 0, 0, list, st, false);'),
        ('weigh_head(sc, dsq, raw, at, list, cpu, true);',
         'weigh_head(sc, dsq, raw, at, list, st, true);'),
        ('u32 cpus)\n{\n\tu64 best = PREFERRED_DSQ(cpu)',
         'u32 cpus, struct cpu_state *st)\n{\n\tu64 best = PREFERRED_DSQ(cpu)'),
        ('weigh_head(sc, best, raw, at, all, cpu, whole);',
         'weigh_head(sc, best, raw, at, all, st, whole);'),
        ('weigh(&sc, CPU_DSQ(cpu), LIST_ONE + (u32)cpu, cpu);',
         'weigh(&sc, CPU_DSQ(cpu), LIST_ONE + (u32)cpu, cpu, st);'),
        ('weigh_all(&sc, LIST_ALL, cpu, cpus);',
         'weigh_all(&sc, LIST_ALL, cpu, cpus, st);'),
        ('weigh(&sc, LIST_DSQ(list), list, cpu);',
         'weigh(&sc, LIST_DSQ(list), list, cpu, st);'),
        ('list_shift(plist, cpu, pk, true);',
         'list_shift(plist, st, pk, true);'),
    ):
        src = replace(src, old, new)
    return src


def chargearg(src):
    src = replace(src, '''/* @cpu ran a task whose key it compared as @e: its progress moves up. */
static __always_inline void progress_raise(s32 cpu, u64 e)
{
	struct cpu_state *st = cpu_state(cpu);

	if (st && time_after(e, st->h))
		WRITE_ONCE(st->h, e);
}''', '''/* The CPU ran a task whose key it compared as @e: its progress moves up. */
static __always_inline void progress_raise_state(struct cpu_state *st, u64 e)
{
	if (st && time_after(e, st->h))
		WRITE_ONCE(st->h, e);
}

static __always_inline void progress_raise(s32 cpu, u64 e)
{
	progress_raise_state(cpu_state(cpu), e);
}''')
    src = replace(src, '''	u64 now = p->se.sum_exec_runtime, x, u0 = tctx->usage, v0;
	s32 cpu;''', '''	u64 now = p->se.sum_exec_runtime, x, u0 = tctx->usage, v0;''')
    src = replace(src, '''			u64 v1 = MIN(tctx->usage - tctx->join_usage, slice_ns);
			u64 z, e, h, k;

			cpu = scx_bpf_task_cpu(p);
			z   = list_z(tctx->list, cpu);
			h   = progress_of(cpu) + (v1 - v0);''', '''			struct cpu_state *st = cpu_state(scx_bpf_task_cpu(p));
			u64 v1 = MIN(tctx->usage - tctx->join_usage, slice_ns);
			u64 z, e, h, k;

			z = st ? list_zs(st, tctx->list) : 0;
			h = (st ? READ_ONCE(st->h) : 0) + (v1 - v0);''')
    return replace(src, '\t\t\tprogress_raise(cpu, e);',
                   '\t\t\tprogress_raise_state(st, e);')


def blockwalk(src):
    src = replace(src, '''	bool last = sc->last, whole = true;
	u32 i;''', '''	bool last = sc->last, whole = true;
	u32 block, i, j;''')
    return replace(src, '''	bpf_for(i, 0, cpus) {
		if (i != (u32)cpu &&
		    fold_head(PREFERRED_DSQ(i), cpu, &best, &raw, &at, last,
			      &whole))
			goto out;
	}''', '''	/* Each outer iteration visits up to four consecutive CPU IDs. */
	bpf_for(block, 0, cpus / 4 + (cpus % 4 != 0)) {
#ifdef __clang__
		#pragma clang loop unroll(disable)
#endif
		for (j = 0; j < 4; j++) {
			i = block * 4 + j;
			if (i >= cpus)
				break;
			if (i != (u32)cpu &&
			    fold_head(PREFERRED_DSQ(i), cpu, &best, &raw, &at,
				      last, &whole))
				goto out;
		}
	}''')


def blockcall(src):
    src = replace(src, 'u64 *at, bool last, bool *whole)',
                  'u64 *at, bool last, u64 *whole)')
    a = src.index('/*\n * Weigh the all-CPU list')
    c = src.index('static __always_inline void weigh_all(', a)
    b = src.index('\n}', c) + 2
    return replace(src, src[a:b], '''struct preferred_heads {
	u64 dsq;
	u64 raw;
	u64 at;
	u64 whole;
};

/* Walk one block. The verifier checks this work outside the scan loop. */
__noinline int preferred_block(struct preferred_heads *heads, s32 cpu,
			       u32 cpus, u32 block, bool last)
{
	u32 i, j;

	if (!heads)
		return 0;
#ifdef __clang__
	#pragma clang loop unroll(disable)
#endif
	for (j = 0; j < 4; j++) {
		i = block * 4 + j;
		if (i >= cpus)
			break;
		if (i != (u32)cpu &&
		    fold_head(PREFERRED_DSQ(i), cpu, &heads->dsq, &heads->raw,
			      &heads->at, last, &heads->whole))
			return 1;
	}
	return 0;
}

''' + src[a:c] + '''static __always_inline void weigh_all(struct scan *sc, u32 all, s32 cpu,
				      u32 cpus)
{
	struct preferred_heads heads = { .dsq = PREFERRED_DSQ(cpu), .whole = true };
	bool last = sc->last;
	u32 block;

	if (sc->unsure)
		return;
	if (fold_head(PREFERRED_DSQ(cpu), cpu, &heads.dsq, &heads.raw,
		      &heads.at, last, &heads.whole))
		goto out;
	bpf_for(block, 0, cpus / 4 + (cpus % 4 != 0)) {
		if (preferred_block(&heads, cpu, cpus, block, last))
			goto out;
	}
out:
	weigh_head(sc, heads.dsq, heads.raw, heads.at, all, cpu, heads.whole);
}''')


def barrierreg(src):
    return replace(src, '''		volatile u64 v = 0;

		v = __sync_fetch_and_or(&v, 0);''', '''		volatile u64 v = 0;
		u64 old = __sync_fetch_and_or(&v, 0);

		barrier_var(old);''')


def mapreuse(src):
    # Compose only the lookup eliminations that each loaded on both architectures.
    return chargearg(shiftarg(stackkey(src)))


def prefwalk(src):
    # The current CPU was already read before this loop.
    src = replace(src, 'bpf_for(i, 0, cpus) {\n\t\tif (i != (u32)cpu &&\n'
                       '\t\t    fold_head(PREFERRED_DSQ(i)',
                  'if (cpus <= 1)\n\t\tgoto out;\n'
                  '\tbpf_for(j, 0, cpus - 1) {\n'
                  '\t\ti = j + (j >= (u32)cpu);\n'
                  '\t\tif (fold_head(PREFERRED_DSQ(i)')
    return replace(src, 'bool last = sc->last, whole = true;\n\tu32 i;',
                   'bool last = sc->last, whole = true;\n\tu32 i, j;')


def wordloop(src):
    # Four words, with the original numeric iterator for the bits.
    return replace(src, 'bpf_for(i, 0, LIST_WORDS) {',
                   '#ifdef __clang__\n\t#pragma clang loop unroll(disable)\n#endif\n'
                   '\tfor (i = 0; i < LIST_WORDS; i++) {')


def splitwalk(src):
    # Keep list processing in one BPF subprogram to limit verifier state.
    # Read each visibility word where it was read before.
    old = '''		bpf_for(j, 0, 64) {
			if (!lists || sc.unsure)
				break;
			low   = lists & -lists;
			lists ^= low;
			list  = i * 64 + bit_index(low);
			if (!scx_bpf_dsq_nr_queued(LIST_DSQ(list)))
				continue;
			weigh(&sc, LIST_DSQ(list), list, cpu);
		}'''
    helper = '''__noinline int scan_list_word(struct scan *sc, u64 lists,
			       u32 word, s32 cpu)
{
	u32 j, list;
	u64 low;

	if (!sc)
		return 0;
	bpf_for(j, 0, 64) {
		if (!lists || sc->unsure)
			break;
		low   = lists & -lists;
		lists ^= low;
		list  = (word & (LIST_WORDS - 1)) * 64 + bit_index(low);
		if (!scx_bpf_dsq_nr_queued(LIST_DSQ(list)))
			continue;
		weigh(sc, LIST_DSQ(list), list, cpu);
	}
	return 0;
}

'''
    src = wordloop(src)
    src = replace(src, old, '\t\tscan_list_word(&sc, lists, i, cpu);')
    src = replace(src, 'u32 i, j, list, cpus = scx_bpf_nr_cpu_ids();',
                  'u32 i, cpus = scx_bpf_nr_cpu_ids();')
    src = replace(src, '\tu64 lists, low;\n\tstruct scan sc =',
                  '\tu64 lists;\n\tstruct scan sc =')
    marker = '/*\n * Return the queue open to this CPU'
    return replace(src, marker, helper + marker)


def progress(src):
    # Reuse the existing padding. Leave the generic walk unchanged for larger masks.
    src = replace(src, 'u32\t\t\t   pad;', 'u32\t\t\t   members;')
    src = replace(src, 'bpf_cpumask_copy(m, p->cpus_ptr);',
                  'bpf_cpumask_copy(m, p->cpus_ptr);\n\ts->members = (u32)p->cpus_ptr->bits[0];')
    a = src.index('__noinline u64 list_progress(')
    b = src.index('\n}',a)+2
    old = src[a:b]
    new = old.replace('u32 c, n =', 'u32 i, c, n =').replace('u64 r = 0, v;',
                        'u64 r = 0, v, members = 0;\n\tbool sparse;')
    new = new.replace('bpf_for(c, 0, n) {', '''/*
	 * Use only the immutable membership of a fully published list.
	 * Keep the visibility check and live progress/shift reads in
	 * ascending CPU order. The mask is never truncated for a walk.
	 */
	if (n <= 32 && list && list < LIST_ALL) {
		struct list_slot *s = bpf_map_lookup_elem(&list_slots, &list);

		if (s && READ_ONCE(s->state) == SLOT_LIVE) {
			read_barrier();
			members = READ_ONCE(s->members);
		}
	}
	sparse = members != 0;
	bpf_for(i, 0, n) {
		if (sparse) {
			u64 low;

			if (!members)
				break;
			low = members & -members;

			members ^= low;
			c = bit_index(low);
		} else {
			c = i;
		}''')
    return replace(src, old, new)

def owner(src):
    # No remote or fallback list is read as empty on the count alone.
    return replace(src, '\t\tp = scx_bpf_dsq_peek(dsq);\n\t\tif (!p) {', '''		/*
		 * Only this rq enqueues to its own preferred DSQ, under
		 * the lock held by dispatch. An error or a positive count
		 * keeps the original peek, recheck, and iterator fallback.
		 */
		if (dsq == PREFERRED_DSQ(cpu) &&
		    (u32)cpu == bpf_get_smp_processor_id() &&
		    !scx_bpf_dsq_nr_queued(dsq))
			return 0;
		p = scx_bpf_dsq_peek(dsq);
		if (!p) {''')

def departed(src):
    a = src.index('__noinline bool move_found(')
    b = src.index('\n}', a) + 2
    old = src[a:b]
    new = replace(old, 'bpf_for_each(scx_dsq, p, dsq, 0) {\n',
                  'bpf_for_each(scx_dsq, p, dsq, 0) {\n'
                  '\t\tstruct scx_dispatch_q *q;\n\n')
    new = replace(new, '\t\treturn scx_bpf_dsq_move(BPF_FOR_EACH_ITER, p,',
                  '''		/*
		 * Once this iterator's task has left the DSQ, even a
		 * reenqueue here is past the iterator's cutoff. The
		 * kernel still handles races after this observation.
		 */
		q = READ_ONCE(p->scx.dsq);
		if (!q || q->id != dsq)
			return false;
		return scx_bpf_dsq_move(BPF_FOR_EACH_ITER, p,''')
    return replace(src, old, new)


def snapshot(src):
    # A peek cannot authorize the move. Keep an iterator and the kernel's cutoff.
    a = src.index('__noinline bool move_found(')
    b = src.index('\n}', a)+2
    return replace(src, src[a:b], '''__noinline bool move_found(u64 dsq, s32 cpu, u64 vtime)
{
	struct bpf_iter_scx_dsq it;
	struct task_struct *p = NULL;
	struct scx_dispatch_q *q;
	u32 seq = 0;
	bool moved = false;

	if (bpf_ksym_exists(scx_bpf_dsq_peek) &&
	    LINUX_KERNEL_VERSION >= KERNEL_VERSION(7, 0, 0)) {
		p = scx_bpf_dsq_peek(dsq);
		if (p) {
			seq = READ_ONCE(p->scx.dsq_seq);
			q = p->scx.dsq;
			if (!q || q->id != dsq)
				p = NULL;
			read_barrier();
		}
	}
	if (bpf_iter_scx_dsq_new(&it, dsq, 0))
		goto out;
	/*
	 * A changed or requeued head needs the original locked iterator.
	 * A move still checks the iterator's cutoff and membership in the
	 * kernel. Never retry with a different task after a rejected move.
	 */
	if (p) {
		q = p->scx.dsq;
		if (!q || q->id != dsq || READ_ONCE(q->first_task) != p)
			p = NULL;
		else {
			read_barrier();
			if (READ_ONCE(p->scx.dsq_seq) != seq)
				p = NULL;
		}
	}
	if (!p)
		p = bpf_iter_scx_dsq_next(&it);
	if (p && !time_after(p->scx.dsq_vtime, vtime) &&
	    bpf_cpumask_test_cpu(cpu, p->cpus_ptr) &&
	    (!p->migration_disabled || scx_bpf_task_cpu(p) == cpu))
		moved = scx_bpf_dsq_move(&it, p,
					 SCX_DSQ_LOCAL_ON | (u32)cpu, 0);
out:
	bpf_iter_scx_dsq_destroy(&it);
	return moved;
}''')

def localdsq(src):
    # These encodings resolve to the same DSQ on the executing CPU.
    return replace(src, '''		return scx_bpf_dsq_move(BPF_FOR_EACH_ITER, p,
					SCX_DSQ_LOCAL_ON | (u32)cpu, 0);''',
                   '''		return scx_bpf_dsq_move(BPF_FOR_EACH_ITER, p,
					(u32)cpu == bpf_get_smp_processor_id() ?
					SCX_DSQ_LOCAL : SCX_DSQ_LOCAL_ON | (u32)cpu, 0);''')


def loopwalk(src):
    first = src.index('static __always_inline void weigh_all(')
    end = src.index('\n}', first) + 2
    return replace(src, src[first:end], '''struct preferred_loop {
	u64 best, raw, at;
	s32 cpu;
	bool last, whole;
};

static long preferred_loop_step(u64 i, void *data)
{
	struct preferred_loop *walk = data;

	if (i == (u32)walk->cpu)
		return 0;
	return fold_head(PREFERRED_DSQ(i), walk->cpu, &walk->best, &walk->raw,
			 &walk->at, walk->last, &walk->whole);
}

static __always_inline void weigh_all(struct scan *sc, u32 all, s32 cpu,
				      u32 cpus)
{
	struct preferred_loop walk = { .best = PREFERRED_DSQ(cpu), .cpu = cpu,
				       .last = sc->last, .whole = true };
	u32 i;

	if (sc->unsure)
		return;
	if (fold_head(walk.best, cpu, &walk.best, &walk.raw, &walk.at,
		      walk.last, &walk.whole))
		goto out;
	/* On error the helper did not run the callback. */
	if ((s32)bpf_loop(cpus, preferred_loop_step, &walk, 0) < 0) {
		bpf_for(i, 0, cpus) {
			if (preferred_loop_step(i, &walk))
				break;
		}
	}
out:
	weigh_head(sc, walk.best, walk.raw, walk.at, all, cpu, walk.whole);
}''')


def slotfirst(src):
    introduction = "/*\n * The ID of @p's list of more than one CPU and not all:"
    src = replace(src, introduction, '''/*
 * Probe one slot. A live slot with a different mask allows the next
 * probe (-1); every other result is final for this lookup.
 */
static __always_inline int probe_list_slot(struct task_struct *p,
					  const struct cpumask *want,
					  u32 id, u32 claim)
{
	struct list_slot *s = bpf_map_lookup_elem(&list_slots, &id);
	u32 st;
	int eq;

	if (!s)
		return 0;
	st = READ_ONCE(s->state);
	if (st == SLOT_FREE) {
		if (!claim)
			return 0;
		if (__sync_val_compare_and_swap(&s->state, SLOT_FREE,
						SLOT_CLAIMED) != SLOT_FREE)
			return 0;
		return list_publish(s, id, p) ? id : 0;
	}
	if (st != SLOT_LIVE)
		return 0;
	read_barrier();
	eq = slot_holds(s, want);
	if (eq < 0)
		return 0;
	if (eq)
		return id;
	return -1;
}

''' + introduction)
    first = src.index('__noinline u32 list_find(')
    end = src.index('\n}', first) + 2
    return replace(src, src[first:end], '''__noinline u32 list_find(struct task_struct *p __arg_trusted, u32 claim)
{
	const struct cpumask *want;
	u32 i, id, start;
	int hit;

	if (!p)
		return 0;
	want  = p->cpus_ptr;
	start = want->bits[0] & 0xff;
	if (!start || start > LIST_SLOTS)
		start = 1;
	hit = probe_list_slot(p, want, start, claim);
	if (hit >= 0)
		return hit;
	bpf_for(i, 1, LIST_SLOTS) {
		id = start + i;
		if (id > LIST_SLOTS)
			id -= LIST_SLOTS;
		hit = probe_list_slot(p, want, id, claim);
		if (hit >= 0)
			return hit;
	}
	return 0;
}''')


def affinity_cache(src):
    src = replace(src, '\tu8   state; /* TASK_NEW, TASK_FRESH or TASK_IN */',
                  '\tu8   state; /* TASK_NEW, TASK_FRESH or TASK_IN */\n'
                  '\tu8   mask_list; /* memo for a live partial affinity list */')
    src = replace(src, '\tstruct sel_learn sl;',
                  '\tstruct sel_learn sl;\n\tu64  mask_word; /* exact mask for mask_list */')
    src = replace(src, 'static u32 nr_possible;',
                  'static u32 nr_possible;\nstatic bool cache_list_masks;')
    src = replace(src, '/*\n * The CPU list @p waits with, as an ID:', '''/* A complete cpumask comparison fits in one 64-bit word here. */
static __always_inline bool cacheable_list_masks(u32 n)
{
	return n && n <= 64 &&
	       bpf_core_field_size(((struct cpumask *)0)->bits[0]) == sizeof(u64);
}

/*
 * The CPU list @p waits with, as an ID:''')
    src = replace(src, 'static __always_inline u32 list_of(struct task_struct *p, s32 cpu,\n'
                       '\t\t\t\t   bool claim, bool *alone)\n{\n\tu32 id;',
                  '''static __always_inline u32 list_of(struct task_struct *p, s32 cpu,
				   struct task_ctx *tctx, bool claim, bool *alone)
{
	struct task_ctx *memo;
	u64 mask = 0;
	u32 id;''')
    src = replace(src, '\tid = list_find(p, claim);\n\tif (id)\n\t\treturn id;',
                  '''	/*
	 * The rq lock keeps this mask stable through list_find(). A live
	 * slot and all slots it passed are immutable. Keep the entire word,
	 * including bits outside the active IDs that affect the probe start.
	 */
	memo = cache_list_masks ? tctx : NULL;
	if (memo) {
		mask = READ_ONCE(p->cpus_ptr->bits[0]);
		if (memo->mask_list && memo->mask_word == mask)
			return memo->mask_list;
	}
	id = list_find(p, claim);
	if (id) {
		if (memo) {
			memo->mask_word = mask;
			memo->mask_list = (u8)id;
		}
		return id;
	}''')
    src = replace(src, 'list_of(p, cpu, true, &alone)',
                  'list_of(p, cpu, tctx, true, &alone)')
    src = replace(src, 'list_of(prev, cpu, false, &alone)',
                  'list_of(prev, cpu, NULL, false, &alone)')
    src = replace(src, 'list_of(p, scx_bpf_task_cpu(p), true, &alone)',
                  'list_of(p, scx_bpf_task_cpu(p), tctx, true, &alone)')
    return replace(src, '\tpossible    = scx_bpf_get_possible_cpumask();',
                   '\tcache_list_masks = cacheable_list_masks(n);\n'
                   '\tpossible    = scx_bpf_get_possible_cpumask();')


variants = {
    'affcache': affinity_cache,
    'slotfirst': slotfirst,
    'loopwalk': loopwalk,
    'foundarg': foundarg, 'stackkey': stackkey, 'shiftarg': shiftarg, 'chargearg': chargearg, 'blockwalk': blockwalk, 'blockcall': blockcall, 'barrierreg': barrierreg, 'mapreuse': mapreuse,
    'snapshot': snapshot, 'prefwalk': prefwalk, 'wordloop': wordloop,
    'splitwalk': splitwalk, 'departed': departed, 'move': local_move, 'scan': scan,
    'progress': progress, 'owner': owner, 'localdsq': localdsq,
}
base = Path('base.c').read_bytes()
if hashlib.sha256(base).hexdigest() != 'de552c3acc8bf143c64eebe98b71598ea794560786c3b19c4d5178fdd299f890':
    raise ValueError('source mismatch')
for case in sys.argv[1:]:
    Path(case+'.c').open('x').write(variants[case](base.decode()))
