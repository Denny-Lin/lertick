# SPDX-License-Identifier: GPL-2.0-only
"""Bracket the queue kfuncs without changing their results or signatures."""
from pathlib import Path
import re
import runpy


runpy.run_path("schedstage/patch.py")
ext = Path("linux-lab/kernel/sched/ext.c")
text = ext.read_text()


def wrap(text, name, args, result_type, path, outcome):
    locations = list(re.finditer(rf"^__bpf_kfunc [^\n]*\b{name}\(", text, re.M))
    if len(locations) != 1:
        raise ValueError(f"unexpected v7.0 definition: {name}")
    start = locations[0].start()
    body = text.index("\n{", start)
    end = text.index("\n}", body) + 2
    declaration = text[start:body]
    original = text[start:end].replace(f"{name}(", f"origin_{name}(", 1)
    original = original.replace("__bpf_kfunc ", "static __always_inline ", 1)
    assigns = "" if result_type == "void" else f"\n\t{result_type} result;"
    value = "" if result_type == "void" else "result = "
    returned = "" if result_type == "void" else "\n\treturn result;"
    wrapper = f"""{declaration}
{{
	u32 period = READ_ONCE(schedorigin_period);
	enum origin_path path = ORIGIN_PEEK_CPU;
	struct origin_stamp stamp;{assigns}

	if (period) {{
		path = {path};
		stamp = origin_begin_sample(path, period);
	}}
	{value}origin_{name}({args});
	if (period)
		origin_finish_queue(path, stamp, {outcome});{returned}
}}"""
    return text[:start] + original + "\n\n" + wrapper + text[end:]


pos = text.index("/**\n * scx_bpf_dsq_nr_queued")
text = text[:pos] + """static __always_inline enum origin_path origin_dsq_path(u64 dsq_id,
					     enum origin_path first)
{
	switch (dsq_id >> 32) {
	case 1: return first;
	case 2: return first + 1;
	case 5: return first + 2;
	default: return first + 3;
	}
}

""" + text[pos:]
for args in (
        ("scx_bpf_dsq_peek", "dsq_id", "struct task_struct *",
         "origin_dsq_path(dsq_id, ORIGIN_PEEK_CPU)", "!!result"),
        ("scx_bpf_dsq_nr_queued", "dsq_id", "s32", "origin_dsq_path(dsq_id, ORIGIN_COUNT_CPU)", "result"),
        ("bpf_iter_scx_dsq_new", "it, dsq_id, flags", "int", "ORIGIN_ITER_OPEN", "result ? -1 : 1"),
        ("bpf_iter_scx_dsq_next", "it", "struct task_struct *", "ORIGIN_ITER_NEXT", "!!result"),
        ("bpf_iter_scx_dsq_destroy", "it", "void", "ORIGIN_ITER_CLOSE", "1")):
    text = wrap(text, *args)
ext.write_text(text)
