/* SPDX-License-Identifier: GPL-2.0-only */
#define main original_main
#include "cw-check.c"
#undef main

static void verify(bool condition, int code)
{
	if (!condition) {
		fprintf(stderr, "local DSQ check %d failed\n", code);
		exit(code);
	}
}

static struct task_struct *queued(s32 exec, u64 mask, s32 from)
{
	struct task_struct *p;

	reset(8);
	p = make(0, mask, from, 100);
	kernel_enqueue(p, from, from, SCX_ENQ_WAKEUP);
	host_this = exec;
	return p;
}

int main(void)
{
	struct task_struct *p;
	u64 dsq, key, hot;

	p = queued(3, 0x0c, 2);
	dsq = p->dsq;
	key = p->scx.dsq_vtime;
	hot = LOCALDSQ ? SCX_DSQ_LOCAL : SCX_DSQ_LOCAL_ON | 3;
	verify(move_found(dsq, 3, key) && moved_to[3] == p && host_move_calls == 1 &&
	       host_move_target == hot, 74);

	/* The executing CPU and requested destination can differ. */
	p = queued(0, 0x07, 2);
	verify(move_found(p->dsq, 1, p->scx.dsq_vtime) && moved_to[1] == p &&
	       moved_to[0] == NULL && host_move_calls == 1 &&
	       host_move_target == (SCX_DSQ_LOCAL_ON | 1), 75);

	p = queued(0, 0x06, 2);
	verify(move_found(p->dsq, 1, p->scx.dsq_vtime) && moved_to[1] == p &&
	       host_move_target == (SCX_DSQ_LOCAL_ON | 1), 76);

	p = queued(3, 0x0c, 2);
	dsq = p->dsq;
	key = p->scx.dsq_vtime;
	verify(!move_found(dsq, 3, key - 1) && !host_move_calls && p->dsq == dsq, 77);
	verify(!move_found(dsq, 1, key) && !host_move_calls && p->dsq == dsq, 78);
	p->migration_disabled = true;
	verify(!move_found(dsq, 3, key) && !host_move_calls && p->dsq == dsq, 79);
	p->migration_disabled = false;
	refuse_p = p;
	refuse_cpu = 3;
	refuse_dsq = dsq;
	verify(!move_found(dsq, 3, key) && host_move_calls == 1 && p->dsq == dsq &&
	       refused == 1 && host_move_target == hot && moved_to[3] == NULL, 80);
	verify(move_found(dsq, 3, key) && host_move_calls == 2 && moved_to[3] == p &&
	       p->scx.dsq_vtime == key && !host_errors, 81);
	puts("local DSQ encoding and logical destination checked");
	reset(1);
	return 0;
}
