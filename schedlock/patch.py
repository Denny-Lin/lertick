# SPDX-License-Identifier: GPL-2.0-only
"""Add lock acquisition brackets without changing the v7.0 lock path."""
import re
import runpy


base = runpy.run_path("schedorigin/patch.py")
path = base["SCHED"] / "ext.c"
replace_once = base["replace_once"]
text = path.read_text()


def update_function(name, update):
    global text
    if text.count(name) != 1:
        raise ValueError(f"function anchor: {name}")
    start = text.index(name)
    end = text.index("\n}", start) + 2
    text = text[:start] + update(text[start:end]) + text[end:]


def wrap_lock(code, operation, slot, required=1):
    def around(match):
        i = match[1]
        return (f"{i}if (locks)\n{i}\torigin_lock_open(locks, {slot});\n"
                f"{i}{operation}\n"
                f"{i}if (locks)\n{i}\torigin_lock_close(locks, {slot});")

    result, found = re.subn(r"^(\t+)" + re.escape(operation) + "$", around, code, flags=re.M)
    if found != required:
        raise ValueError(f"{operation}: {found}")
    return result


def remote_transfer(code):
    code = replace_once(code, "struct rq *src_rq, struct rq *dst_rq)",
                        "struct rq *src_rq, struct rq *dst_rq,\n\t\t\t\t\t  "
                        "struct origin_lock_trace *locks)")
    return wrap_lock(code, "raw_spin_rq_lock(dst_rq);", "WAIT_DEST_RQ")


def move_between(code):
    code = replace_once(code, "u32 period)",
                        "u32 period, struct origin_lock_trace *locks)")
    return replace_once(code, "src_rq, dst_rq);", "src_rq, dst_rq, locks);")


def dsq_move(code):
    code = replace_once(code, "enum origin_route *route, u32 period)",
                        "enum origin_route *route, u32 period,\n"
                        "\t\t\t struct origin_lock_trace *locks)")
    code = replace_once(code, "src_dsq, dst_dsq, period);",
                        "src_dsq, dst_dsq,\n\t\t\t\t\t   period, locks);")
    code = wrap_lock(code, "raw_spin_rq_lock(src_rq);", "WAIT_SOURCE_RQ", required=2)
    code = wrap_lock(code, "raw_spin_lock(&src_dsq->lock);", "WAIT_SOURCE_DSQ")
    return wrap_lock(code, "raw_spin_rq_lock(this_rq);", "WAIT_DISPATCH_RQ")


update_function("static void move_remote_task_to_local_dsq(", remote_transfer)
update_function("static bool consume_remote_task(", lambda code: replace_once(
    code, "move_remote_task_to_local_dsq(p, 0, src_rq, this_rq);",
    "move_remote_task_to_local_dsq(p, 0, src_rq, this_rq, NULL);"))
update_function("static struct rq *move_task_between_dsqs(", move_between)
update_function("static void dispatch_to_local_dsq(", lambda code: replace_once(
    code, "src_rq, dst_rq);", "src_rq, dst_rq, NULL);"))
update_function("static bool scx_dsq_move(", dsq_move)
update_function("__bpf_kfunc bool scx_bpf_dsq_move_vtime(", lambda code: replace_once(
    code, "SCX_ENQ_DSQ_PRIQ, NULL, 0);", "SCX_ENQ_DSQ_PRIQ, NULL, 0, NULL);"))
text = replace_once(text, """	enum origin_route route = MOVE_REJECT_EARLY;
	bool moved;

	moved = scx_dsq_move((struct bpf_iter_scx_dsq_kern *)it__iter,
			     p, dsq_id, enq_flags,
			     origin.emitter >= 0 ? &route : NULL, origin.period);
	if (origin.emitter >= 0)
		origin_finish_move(route, origin);
	return moved;
}""", """	enum origin_route route = MOVE_REJECT_EARLY;

	if (origin.emitter >= 0) {
		struct origin_lock_trace locks = {
			.sample = origin.cpu >= 0,
			.emitter = origin.emitter,
		};
		bool moved;

		moved = scx_dsq_move((struct bpf_iter_scx_dsq_kern *)it__iter,
				     p, dsq_id, enq_flags, &route, origin.period, &locks);
		origin_finish_move(route, origin);
		origin_finish_locks(route, origin, &locks);
		return moved;
	}
	return scx_dsq_move((struct bpf_iter_scx_dsq_kern *)it__iter,
			    p, dsq_id, enq_flags, NULL, 0, NULL);
}""")
path.write_text(text)
