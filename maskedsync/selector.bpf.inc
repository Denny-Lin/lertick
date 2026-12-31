/*
 * An already published partial-affinity list uses the same DSQ whichever
 * CPU the default selector picks. On a synchronous wake the kernel can
 * prefer the waker based on idle CPUs outside the task's mask. Ask it to
 * use its normal idle search on this partial mask without that preference.
 * Pass all wake flags other than the selector's sync hint unchanged.
 */
static __always_inline bool mask_sync_wake(struct task_struct *p, u32 this,
					  u64 flags)
{
	struct task_ctx *tctx;
	struct list_slot *s;
	u32 list;

	if ((flags & (SCX_WAKE_TTWU | SCX_WAKE_SYNC | SCX_WAKE_FORK)) !=
	    (SCX_WAKE_TTWU | SCX_WAKE_SYNC) ||
	    p->nr_cpus_allowed < 2 || (u32)p->nr_cpus_allowed >= nr_possible ||
	    is_migration_disabled(p) || this == (u32)scx_bpf_task_cpu(p) ||
	    !bpf_cpumask_test_cpu(this, p->cpus_ptr))
		return false;
	tctx = task_ctx(p);
	if (!tctx || tctx->state != TASK_IN)
		return false;
	list = tctx->list;
	if (!list || list >= LIST_ALL)
		return false;
	s = bpf_map_lookup_elem(&list_slots, &list);
	if (!s || READ_ONCE(s->state) != SLOT_LIVE)
		return false;
	read_barrier();
	return slot_holds(s, p->cpus_ptr) == 1;
}
