# SPDX-License-Identifier: GPL-2.0-only
"""Install measurement calls in the disposable, pinned Linux checkout."""
from pathlib import Path
import re
import shutil


SCHED = Path("linux-lab/kernel/sched")


def replace_once(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"unexpected v7.0 source near {before!r}")
    return text.replace(before, after, 1)


path = SCHED / "core.c"
text = replace_once(path.read_text(), '#include "sched.h"\n',
                    '#include "sched.h"\n#include "schedorigin.h"\n')
text = replace_once(text, """		cpu = select_task_rq(p, p->wake_cpu, &wake_flags);
		if (task_cpu(p) != cpu) {
			if (p->in_iowait) {""", """		{
			struct origin_stamp origin = origin_begin(ORIGIN_SELECT);

			cpu = select_task_rq(p, p->wake_cpu, &wake_flags);
			origin_end(ORIGIN_SELECT, origin);
		}
		if (task_cpu(p) != cpu) {
			struct origin_stamp origin = origin_begin(ORIGIN_WAKE_MOVE);

			if (p->in_iowait) {""")
text = replace_once(text, """			psi_ttwu_dequeue(p);
			set_task_cpu(p, cpu);
		}""", """			psi_ttwu_dequeue(p);
			set_task_cpu(p, cpu);
			origin_end(ORIGIN_WAKE_MOVE, origin);
		}""")
path.write_text(text)

path = SCHED / "ext.c"
text = replace_once(path.read_text(), '#include "ext_idle.h"\n',
                    '#include "ext_idle.h"\n#include "schedorigin.h"\n')
calls = list(re.finditer(r"^(\t+)(move_remote_task_to_local_dsq\([^;]+\);)$", text, re.M))
if len(calls) != 3 or [text[:m.start()].rfind("static ") for m in calls] != [
        text.index("static bool consume_remote_task("),
        text.index("static struct rq *move_task_between_dsqs("),
        text.index("static void dispatch_to_local_dsq(")]:
    raise ValueError("unexpected remote transfer callers")
for match, kind in reversed(list(zip(calls, ("ORIGIN_CONSUME", "ORIGIN_DSQ", "ORIGIN_LOCAL"),
                                    strict=True))):
    indent, call = match.groups()
    call = call.replace("\n", "\n\t")
    timer = ("origin_begin_period(ORIGIN_DSQ, period)" if kind == "ORIGIN_DSQ"
             else f"origin_begin({kind})")
    block = (f"{indent}{{\n{indent}\tstruct origin_stamp origin = {timer};\n"
             f"\n{indent}\t{call}\n"
             f"{indent}\torigin_end({kind}, origin);\n{indent}}}")
    text = text[:match.start()] + block + text[match.end():]
text = replace_once(text, """static bool scx_dsq_move(struct bpf_iter_scx_dsq_kern *kit,
			 struct task_struct *p, u64 dsq_id, u64 enq_flags)
{""", """static bool scx_dsq_move(struct bpf_iter_scx_dsq_kern *kit,
			 struct task_struct *p, u64 dsq_id, u64 enq_flags,
			 enum origin_route *route, u32 period)
{""")
text = replace_once(text, """					 struct scx_dispatch_q *dst_dsq)
{
	struct rq *src_rq = task_rq(p), *dst_rq;""", """					 struct scx_dispatch_q *dst_dsq,
					 u32 period)
{
	struct rq *src_rq = task_rq(p), *dst_rq;""")
text = replace_once(text, """	in_balance = this_rq->scx.flags & SCX_RQ_IN_BALANCE;

	if (in_balance) {""", """	in_balance = this_rq->scx.flags & SCX_RQ_IN_BALANCE;
	if (route) {
		if (!in_balance)
			*route = MOVE_EXTERNAL_FAIL;
		else
			*route = this_rq == src_rq ? MOVE_LOCAL_FAIL : MOVE_REMOTE_FAIL;
	}

	if (in_balance) {""")
text = replace_once(text, """	locked_rq = move_task_between_dsqs(sch, p, enq_flags, src_dsq, dst_dsq);
	dispatched = true;""", """	locked_rq = move_task_between_dsqs(sch, p, enq_flags, src_dsq, dst_dsq, period);
	if (route) {
		if (!in_balance)
			*route = locked_rq != src_rq ? MOVE_EXTERNAL_TRANSFER : MOVE_EXTERNAL_SAME;
		else if (locked_rq != src_rq)
			*route = MOVE_REMOTE_TRANSFER;
		else
			*route = this_rq == src_rq ? MOVE_LOCAL_DONE : MOVE_REMOTE_SAME;
	}
	dispatched = true;""")
text = replace_once(text, """{
	return scx_dsq_move((struct bpf_iter_scx_dsq_kern *)it__iter,
			    p, dsq_id, enq_flags);
}""", """{
	struct origin_stamp origin = origin_begin(ORIGIN_KFUNC);
	enum origin_route route = MOVE_REJECT_EARLY;
	bool moved;

	moved = scx_dsq_move((struct bpf_iter_scx_dsq_kern *)it__iter,
			     p, dsq_id, enq_flags,
			     origin.emitter >= 0 ? &route : NULL, origin.period);
	if (origin.emitter >= 0)
		origin_finish_move(route, origin);
	return moved;
}""")
text = replace_once(text, """			    p, dsq_id, enq_flags | SCX_ENQ_DSQ_PRIQ);
}""", """			    p, dsq_id, enq_flags | SCX_ENQ_DSQ_PRIQ, NULL, 0);
}""")
path.write_text(text)
path = SCHED / "Makefile"
path.write_text(replace_once(path.read_text(), "obj-y += core.o\n",
                             "obj-y += core.o\nobj-y += schedorigin.o\n"))
for name in ("schedorigin.c", "schedorigin.h"):
    shutil.copyfile(Path("schedorigin") / name, SCHED / name)
