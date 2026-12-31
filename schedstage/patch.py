# SPDX-License-Identifier: GPL-2.0-only
"""Bracket actual sched_ext callbacks and the deferred kick handler."""
import runpy


base = runpy.run_path("schedorigin/patch.py")
replace_once = base["replace_once"]
path = base["SCHED"] / "ext.c"
text = path.read_text()
text = replace_once(text, '#include "schedorigin.h"\n', """#include "schedorigin.h"

#define SCX_ORIGIN_CALL(path, ...)			\\
	do {						\\
		struct origin_stamp s = origin_begin(path); \\
							\\
		__VA_ARGS__;				\\
		origin_end(path, s);			\\
	} while (0)
""")
text = replace_once(text,
                    "SCX_CALL_OP_TASK(sch, SCX_KF_ENQUEUE, enqueue, rq, p, enq_flags);",
                    """{
		enum origin_path path = (enq_flags & SCX_ENQ_WAKEUP) ?
			ORIGIN_ENQUEUE_WAKE : ORIGIN_ENQUEUE_OTHER;

		SCX_ORIGIN_CALL(path, SCX_CALL_OP_TASK(sch, SCX_KF_ENQUEUE,
						      enqueue, rq, p, enq_flags));
	}""")
for old, new in (
        ("SCX_CALL_OP_TASK(sch, SCX_KF_REST, stopping, rq, p, false);",
         "SCX_ORIGIN_CALL(ORIGIN_STOPPING,\n"
         "\t\t\t\tSCX_CALL_OP_TASK(sch, SCX_KF_REST, stopping, rq, p, false));"),
        ("SCX_CALL_OP_TASK(sch, SCX_KF_REST, stopping, rq, p, true);",
         "SCX_ORIGIN_CALL(ORIGIN_STOPPING,\n"
         "\t\t\t\tSCX_CALL_OP_TASK(sch, SCX_KF_REST, stopping, rq, p, true));"),
        ("SCX_CALL_OP_TASK(sch, SCX_KF_REST, running, rq, p);",
         "SCX_ORIGIN_CALL(ORIGIN_RUNNING,\n"
         "\t\t\t\tSCX_CALL_OP_TASK(sch, SCX_KF_REST, running, rq, p));"),
        ("SCX_CALL_OP(sch, SCX_KF_DISPATCH, dispatch, rq,\n"
         "\t\t\t    cpu_of(rq), prev_on_scx ? prev : NULL);",
         "SCX_ORIGIN_CALL(ORIGIN_DISPATCH,\n"
         "\t\t\t\tSCX_CALL_OP(sch, SCX_KF_DISPATCH, dispatch, rq,\n"
         "\t\t\t\t\t    cpu_of(rq), prev_on_scx ? prev : NULL));")):
    text = replace_once(text, old, new)

start = text.index("static void kick_cpus_irq_workfn(struct irq_work *irq_work)")
stop = text.index("\n}", start) + 2
kick = text[start:stop]
kick = replace_once(kick, "\ts32 cpu;", "\ts32 cpu;\n\tstruct origin_stamp origin;")
kick = replace_once(kick, "\tksyncs = rcu_dereference_bh(ksyncs_pcpu)->syncs;",
                    "\torigin = origin_begin(ORIGIN_KICK_WORK);\n"
                    "\tksyncs = rcu_dereference_bh(ksyncs_pcpu)->syncs;")
kick = replace_once(kick, "\n}", "\n\torigin_end(ORIGIN_KICK_WORK, origin);\n}")
path.write_text(text[:start] + kick + text[stop:])
