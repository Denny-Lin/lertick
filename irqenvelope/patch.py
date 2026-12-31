# SPDX-License-Identifier: GPL-2.0-only
"""Add diagnostic clocks to common v7.0 scheduler paths inside the lab guest."""
import runpy
from pathlib import Path

replace_once = runpy.run_path("schedstage/patch.py")["replace_once"]
source = Path("linux-lab/kernel/sched")
paths = (
    "CORE_SCHEDULE", "CORE_LOCK", "CORE_BLOCK", "CORE_PICK",
    "CORE_WAKE", "CORE_SWITCH_PRE", "CORE_SWITCH_FINISH",
)


def edit_function(text, opening, substitutions):
    if text.count(opening) != 1:
        raise ValueError(f"unrecognized v7.0 function: {opening}")
    start = text.index(opening)
    end = text.index("\n}", start) + 2
    body = text[start:end]
    for old, new in substitutions:
        body = replace_once(body, old, new)
    return text[:start] + body + text[end:]


def measured(path, statement, indent="\t", period=None):
    begin = (f"origin_begin_at(ORIGIN_{path}, {period})" if period
             else f"origin_begin(ORIGIN_{path})")
    return (
        statement,
        indent + "{\n"
        + indent + f"\tstruct origin_stamp stamp = {begin};\n\n"
        + "\n".join("\t" + line for line in statement.splitlines()) + "\n"
        + indent + f"\torigin_end(ORIGIN_{path}, stamp);\n" + indent + "}",
    )


path = source / "core.c"
text = path.read_text()
text = edit_function(text, "static void __sched notrace __schedule(int sched_mode)\n{", (
    ("\tstruct rq_flags rf;\n", "\tstruct rq_flags rf;\n\tstruct origin_stamp core;\n\tu32 core_period;\n"),
    ("\tlocal_irq_disable();", "\tlocal_irq_disable();\n"
                               "\tcore_period = READ_ONCE(schedorigin_period);\n"
                               "\tcore = origin_begin_at(ORIGIN_CORE_SCHEDULE, core_period);"),
    measured("CORE_LOCK", "\trq_lock(rq, &rf);", period="core_period"),
    measured("CORE_BLOCK", "\t\ttry_to_block_task(rq, prev, &prev_state,\n"
                        "\t\t\t\t  !task_is_blocked(prev));", "\t\t", "core_period"),
    measured("CORE_PICK", "\tnext = pick_next_task(rq, rq->donor, &rf);", period="core_period"),
    ("\tis_switch = prev != next;", "\torigin_end(ORIGIN_CORE_SCHEDULE, core);\n\n"
                                    "\tis_switch = prev != next;"),
))
text = edit_function(text, "ttwu_do_activate(struct rq *rq, struct task_struct *p, int wake_flags,", (
    measured("CORE_WAKE", "\tactivate_task(rq, p, en_flags);\n\twakeup_preempt(rq, p, wake_flags);"),
))
text = edit_function(text, "context_switch(struct rq *rq, struct task_struct *prev,", (
    ("\tprepare_task_switch(rq, prev, next);",
     "\tstruct origin_stamp core = origin_begin(ORIGIN_CORE_SWITCH_PRE);\n\n"
     "\tprepare_task_switch(rq, prev, next);"),
    ("\tprepare_lock_switch(rq, next, rf);",
     "\tprepare_lock_switch(rq, next, rf);\n\torigin_end(ORIGIN_CORE_SWITCH_PRE, core);"),
))
text = edit_function(text, "static struct rq *finish_task_switch(struct task_struct *prev)\n", (
    ("\tunsigned int prev_state;",
     "\tunsigned int prev_state;\n"
     "\tstruct origin_stamp core = origin_begin(ORIGIN_CORE_SWITCH_FINISH);"),
    ("\tfinish_lock_switch(rq);",
     "\torigin_end(ORIGIN_CORE_SWITCH_FINISH, core);\n\tfinish_lock_switch(rq);"),
))
path.write_text(text)

path = source / "schedorigin.h"
text = path.read_text()
text = replace_once(text, "\tORIGIN_PATHS,\n",
                    "".join(f"\tORIGIN_{name},\n" for name in paths) + "\tORIGIN_PATHS,\n")
text = replace_once(text, "static inline struct origin_stamp origin_begin(",
                    """static inline struct origin_stamp origin_begin_at(enum origin_path path,
\t\t\t\t\t\t\tu32 period)
{
\tif (!period)
\t\treturn (struct origin_stamp){ .cpu = -1 };
\treturn origin_begin_sample(path, period);
}

static inline struct origin_stamp origin_begin(""")
path.write_text(text)

path = source / "schedorigin.c"
text = path.read_text()
text = replace_once(text, '\t[ORIGIN_KICK_WORK] = "kick_work",\n',
                    '\t[ORIGIN_KICK_WORK] = "kick_work",\n'
                    + "".join(f'\t[ORIGIN_{name}] = "{name.lower()}",\n' for name in paths))
text = replace_once(text, 'path < ORIGIN_ENQUEUE_WAKE ? "CPU" : "OP", cpu, path_names[path],',
                    'path >= ORIGIN_CORE_SCHEDULE ? "CORE" :\n'
                    '\t\t\t\t   path < ORIGIN_ENQUEUE_WAKE ? "CPU" : "OP",\n'
                    '\t\t\t\t   cpu, path_names[path],')
path.write_text(text)
