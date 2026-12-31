# SPDX-License-Identifier: GPL-2.0-only
"""Extend the pinned lab kernel with a task-lifetime wakeup observer."""
from pathlib import Path
import runpy
import shutil


base = runpy.run_path("schedorigin/patch.py")
root = base["SCHED"]
replace_once = base["replace_once"]


def edit(path, changes):
    text = path.read_text()
    for before, after in changes:
        text = replace_once(text, before, after)
    path.write_text(text)


include = ('#include "schedorigin.h"\n',
           '#include "schedorigin.h"\n#include "schedpath.h"\n')
edit(Path("linux-lab/include/linux/sched.h"), [
    ("\t/* CPU-specific state of this task: */", """	/* Temporary wake-path measurement, initialized by __sched_fork(). */
	u32 schedpath_epoch, schedpath_moves, schedpath_remote;
	int schedpath_old_cpu, schedpath_wake_cpu, schedpath_last_cpu;
	bool schedpath_broken;

	/* CPU-specific state of this task: */"""),
])
edit(root / "core.c", [
    include,
    ("\tint cpu, success = 0;\n\n\twake_flags |= WF_TTWU;",
     "\tint cpu, success = 0, original = -1;\n\n\twake_flags |= WF_TTWU;"),
    ("\t\t{\n\t\t\tstruct origin_stamp origin = origin_begin(ORIGIN_SELECT);",
     "\t\t{\n\t\t\tstruct origin_stamp origin;"
     "\n\n\t\t\tif (READ_ONCE(schedorigin_period))"
     "\n\t\t\t\toriginal = task_cpu(p);"
     "\n\t\t\torigin = origin_begin(ORIGIN_SELECT);"),
    ("\ttrace_sched_migrate_task(p, new_cpu);\n\n\tif (task_cpu(p) != new_cpu) {",
     "\ttrace_sched_migrate_task(p, new_cpu);\n\n\tif (task_cpu(p) != new_cpu) {"
     "\n\t\tif (READ_ONCE(schedorigin_period) && p->schedpath_epoch)"
     "\n\t\t\tschedpath_assign(p, task_cpu(p), new_cpu);"),
    ("\t\t\tset_task_cpu(p, cpu);\n\t\t\torigin_end(ORIGIN_WAKE_MOVE, origin);\n\t\t}\n\n"
     "\t\tttwu_queue(p, cpu, wake_flags);",
     "\t\t\tset_task_cpu(p, cpu);\n\t\t\torigin_end(ORIGIN_WAKE_MOVE, origin);\n\t\t}\n\n"
     "\t\tif (original >= 0)\n\t\t\tschedpath_wake(p, original, cpu);\n"
     "\t\tttwu_queue(p, cpu, wake_flags);"),
    ("\t\ttrace_sched_switch(preempt, prev, next, prev_state);",
     "\t\tif (READ_ONCE(schedorigin_period) && next->schedpath_epoch)"
     "\n\t\t\tschedpath_switch(next, cpu_of(rq));"
     "\n\t\ttrace_sched_switch(preempt, prev, next, prev_state);"),
    ("\tp->on_rq\t\t\t= 0;\n\n\tp->se.on_rq",
     "\tp->on_rq\t\t\t= 0;\n\tp->schedpath_epoch\t\t= 0;\n\n\tp->se.on_rq"),
])
edit(root / "ext.c", [
    include,
    ("\tset_task_cpu(p, cpu_of(dst_rq));\n\tp->scx.sticky_cpu = cpu_of(dst_rq);",
     "\tset_task_cpu(p, cpu_of(dst_rq));"
     "\n\tif (READ_ONCE(schedorigin_period) && p->schedpath_epoch)"
     "\n\t\tschedpath_remote(p);\n\tp->scx.sticky_cpu = cpu_of(dst_rq);"),
])
edit(root / "schedorigin.c", [
    include,
    ('\tdebugfs_create_file("stats", 0400, dir, NULL, &origin_fops);',
     '\tdebugfs_create_file("stats", 0400, dir, NULL, &origin_fops);\n\tschedpath_init(dir);'),
])
edit(root / "Makefile", [("obj-y += schedorigin.o\n", "obj-y += schedorigin.o episode.o\n")])
shutil.copyfile("schedpath/episode.c", root / "episode.c")
shutil.copyfile("schedpath/episode.h", root / "schedpath.h")
