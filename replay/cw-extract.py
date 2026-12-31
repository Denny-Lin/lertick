#!/usr/bin/env python3
"""Extract the actual submission for a host-side replay, including its selector."""

import re
import sys
from argparse import ArgumentParser
from pathlib import Path


def span(src, first, last, include_last=False):
    """(start, stop): from FIRST, found once, to the first LAST after it."""
    if src.count(first) != 1:
        sys.exit(f"marker {first!r}: {src.count(first)} times, not once")
    start = src.index(first)
    stop = src.index(last, start)
    if include_last:
        stop += len(last)
    return start, stop


def definition(src, start):
    return span(src, start, "\n}", include_last=True)


def pieces(src):
    types = [
        span(src, "#define CPU_DSQ(", "struct task_ctx {"),
        span(src, "struct task_ctx {", "\n};", include_last=True),
        span(src, "enum {\n\tTASK_NEW,", "\n};", include_last=True),
        span(src, "struct found_key {", "\n};", include_last=True),
        span(src, "#define VTIME_UNSURE ", "\n"),
    ]
    logic = [
        span(src, "/*\n * CPU lists.", "s32 BPF_STRUCT_OPS(lertick_select_cpu"),
        definition(src, "s32 BPF_STRUCT_OPS(lertick_select_cpu,"),
        definition(src, "void BPF_STRUCT_OPS(lertick_enqueue,"),
        span(src, "struct scan {", "\n/*\n * Move @dsq's head"),
        definition(src, "__noinline bool move_found("),
        definition(src, "static __always_inline void charge("),
        definition(src, "static __always_inline void end_pause("),
        definition(src, "static __always_inline u32 weight_of("),
        definition(src, "void BPF_STRUCT_OPS(lertick_dispatch,"),
        definition(src, "void BPF_STRUCT_OPS(lertick_running,"),
        definition(src, "void BPF_STRUCT_OPS(lertick_stopping,"),
        definition(src, "void BPF_STRUCT_OPS(lertick_set_weight,"),
        definition(src, "void BPF_STRUCT_OPS(lertick_enable,"),
        definition(src, "void BPF_STRUCT_OPS(lertick_disable,"),
    ]
    return types, logic


def outside_check(src, spans):
    """No sel_ or SEL_ outside the pieces: they hold all of C."""
    pos = 0
    for n, line in enumerate(src.splitlines(keepends=True), 1):
        inside = any(a <= pos and pos + len(line) <= b + 1 for a, b in spans)
        if not inside and re.search(r"\bsel_|\bSEL_", line):
            sys.exit(f"line {n} names sel_/SEL_ outside the pieces: {line!r}")
        pos += len(line)


def order_check(logic):
    """As shareF's: in list_find(), a slot seen live, then read_barrier(),
    then slot_holds(), which reads the slot's mask; no mask read before."""
    a, b = span(logic, "__noinline u32 list_find(", "\n}", include_last=True)
    f = logic[a:b]
    probe = "static __always_inline int probe_list_slot("
    if probe in logic:
        if (f.count("probe_list_slot(") != 2
                or "probe_list_slot(p, want, start, claim)" not in f
                or "probe_list_slot(p, want, id, claim)" not in f
                or "s->mask" in f or "slot_holds(" in f):
            sys.exit("list_find(): expected both ordered slot probes")
        a, b = definition(logic, probe)
        f = logic[a:b]
    try:
        i = f.index("if (st != SLOT_LIVE)")
        j = f.index("read_barrier();", i)
        f.index("slot_holds(s, want)", j)
    except ValueError:
        sys.exit("list_find(): live test, barrier and compare not in order")
    if "slot_holds(" in f[:j] or "s->mask" in f:
        sys.exit("list_find(): the mask read before the barrier")


# planted faults, each meant to be caught by one check of cw-check.c
MUTANTS = {
    # sel_predict(): the group shifted before the observation is scored,
    # so it is scored in the new group (layer 1: CK_PREDICT)
    "shift-first": (
        "\tif (sl->valid) {\n"
        "\t\ts8 v = sl->votes[g];\n"
        "\n"
        "\t\tif (again && v < 4)\n"
        "\t\t\tsl->votes[g]++;\n"
        "\t\telse if (!again && v > -4)\n"
        "\t\t\tsl->votes[g]--;\n"
        "\t\tsl->known |= 1U << g;\n"
        "\t}\n"
        "\tif (sl->seen)\n"
        "\t\tg = ((g << 1) | again) & SEL_MASK;\n",
        "\tif (sl->seen)\n"
        "\t\tg = ((g << 1) | again) & SEL_MASK;\n"
        "\tif (sl->valid) {\n"
        "\t\ts8 v = sl->votes[g];\n"
        "\n"
        "\t\tif (again && v < 4)\n"
        "\t\t\tsl->votes[g]++;\n"
        "\t\telse if (!again && v > -4)\n"
        "\t\t\tsl->votes[g]--;\n"
        "\t\tsl->known |= 1U << g;\n"
        "\t}\n"),
    # weigh_all(): the other CPUs' preferred DSQs never read, so a task
    # waiting in a busy CPU's preferred DSQ is not seen from another CPU
    # (layer 2: CK_REMOTE)
    "skip-remote-pref": (
        "if (i != (u32)cpu &&\n",
        "if (false && i != (u32)cpu &&\n"),
}


def main():
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("outdir", type=Path)
    ap.add_argument("--mutate", choices=sorted(MUTANTS))
    a = ap.parse_args()
    src = a.source.read_text()
    t, l = pieces(src)
    outside_check(src, t + l)
    types = "\n".join(src[s:e].rstrip() + "\n" for s, e in t)
    logic = "\n".join(src[s:e].rstrip() + "\n" for s, e in l)
    if "static __always_inline bool cacheable_list_masks(" in logic:
        types = "#define REPLAY_AFFCACHE 1\n" + types
    order_check(logic)
    if logic.count("static __always_inline u32 shift_index(u32 id)") != 1:
        sys.exit("shift_index() not extracted once")
    if a.mutate:
        old, new = MUTANTS[a.mutate]
        if a.mutate == "skip-remote-pref" and not logic.count(old):
            # The bounded walk visits exactly the same remote queues.
            old = "\t\tif (fold_head(PREFERRED_DSQ(i), cpu"
            new = "\t\tif (false && fold_head(PREFERRED_DSQ(i), cpu"
        if a.mutate == "skip-remote-pref" and not logic.count(old):
            old = "\treturn fold_head(PREFERRED_DSQ(i), walk->cpu"
            new = "\treturn false && fold_head(PREFERRED_DSQ(i), walk->cpu"
        if logic.count(old) != 1:
            sys.exit(f"mutant {a.mutate}: its text {logic.count(old)} times")
        logic = logic.replace(old, new)
    for name, body in (("cw-types.h", types), ("cw-logic.h", logic)):
        with open(a.outdir / name, "x") as f:
            f.write(body)


if __name__ == "__main__":
    main()
