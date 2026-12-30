# SPDX-License-Identifier: GPL-2.0
"""Apply Linux 84a0d325b0b7's DSQ unlink to a disposable v7.0 checkout."""
from pathlib import Path

p = Path("linux-lab/kernel/sched/ext.c")
src = p.read_bytes()
a = src.index(b"static struct rq *move_task_between_dsqs(")
b = src.index(b"\n}", a)
before = b"""		} else {
			raw_spin_unlock(&src_dsq->lock);
			move_remote_task_to_local_dsq(p, enq_flags,"""
after = before.replace(b"\n", b"\n			dispatch_dequeue_locked(p, src_dsq);\n", 1)
if src[a:b].count(before) != 1:
    raise ValueError("unexpected v7.0 move path")
p.write_bytes(src[:a] + src[a:b].replace(before, after) + src[b:])
