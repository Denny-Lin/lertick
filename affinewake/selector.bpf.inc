/*
 * A wake hint for a movable task that will still queue on its published
 * partial-affinity list. The same DSQ accepts the task from any CPU of
 * that list. Check the full mask in the immutable slot before using it.
 */
static __always_inline s32 affine_previous(struct task_struct *p, u64 flags)
{
	const struct cpumask *online;
	struct task_ctx *tctx;
	struct list_slot *s;
	s32 old;
	u32 list;
	bool usable;

	if (!(flags & SCX_WAKE_TTWU) || (flags & SCX_WAKE_FORK) ||
	    p->nr_cpus_allowed < 2 || (u32)p->nr_cpus_allowed >= nr_possible ||
	    is_migration_disabled(p))
		return -1;
	tctx = task_ctx(p);
	if (!tctx || tctx->state != TASK_IN)
		return -1;
	list = tctx->list;
	if (!list || list >= LIST_ALL)
		return -1;
	s = bpf_map_lookup_elem(&list_slots, &list);
	if (!s || READ_ONCE(s->state) != SLOT_LIVE)
		return -1;
	read_barrier();
	if (slot_holds(s, p->cpus_ptr) != 1)
		return -1;
	old = scx_bpf_task_cpu(p);
	if ((u32)old >= scx_bpf_nr_cpu_ids() || !bpf_cpumask_test_cpu(old, p->cpus_ptr))
		return -1;
	online = scx_bpf_get_online_cpumask();
	usable = bpf_cpumask_test_cpu(old, online);
	scx_bpf_put_cpumask(online);
	return usable ? old : -1;
}
