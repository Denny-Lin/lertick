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
    block = (f"{indent}{{\n{indent}\tstruct origin_stamp origin = origin_begin({kind});\n"
             f"\n{indent}\t{call}\n"
             f"{indent}\torigin_end({kind}, origin);\n{indent}}}")
    text = text[:match.start()] + block + text[match.end():]
text = replace_once(text, """{
	return scx_dsq_move((struct bpf_iter_scx_dsq_kern *)it__iter,
			    p, dsq_id, enq_flags);
}""", """{
	struct origin_stamp origin = origin_begin(ORIGIN_KFUNC);
	bool moved;

	moved = scx_dsq_move((struct bpf_iter_scx_dsq_kern *)it__iter,
			     p, dsq_id, enq_flags);
	origin_end(ORIGIN_KFUNC, origin);
	return moved;
}""")
path.write_text(text)
path = SCHED / "Makefile"
path.write_text(replace_once(path.read_text(), "obj-y += core.o\n",
                             "obj-y += core.o\nobj-y += schedorigin.o\n"))
for name in ("schedorigin.c", "schedorigin.h"):
    shutil.copyfile(Path("schedorigin") / name, SCHED / name)
