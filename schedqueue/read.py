# SPDX-License-Identifier: GPL-2.0-only
"""Validate and reduce the DSQ lookup and iterator probes."""
import csv
from pathlib import Path
import re
import runpy
import sys


stage = runpy.run_path(str(Path(__file__).resolve().parents[1] / "schedstage" / "read.py"))
require, unique, windows = (stage[k] for k in ("require", "unique", "windows"))
reduce_path, TIME_FIELDS = (stage[k] for k in ("reduce_path", "TIME_FIELDS"))

PATHS = ("peek_cpu", "peek_preferred", "peek_list", "peek_other",
         "count_cpu", "count_preferred", "count_list", "count_other",
         "iter_open", "iter_next", "iter_close")
COORDS = {(cpu, path) for cpu in range(8) for path in PATHS}


def snapshot(block, edge, kind, ncolumns):
    rows = {}
    prefix = f"ORIGIN {edge} {kind} "
    for line in block.splitlines():
        if not line.startswith(prefix):
            continue
        cpu, path, *values = line[len(prefix):].split()
        require(cpu.isdecimal() and len(values) == ncolumns and
                all(v.isdecimal() and int(v) < 2**64 for v in values), "DSQ observer row")
        key = int(cpu), path
        require(key not in rows, "duplicate DSQ observer cell")
        rows[key] = tuple(map(int, values))
    require(rows.keys() == COORDS, "missing or unexpected DSQ observer cell")
    return rows


def delta(old, new, key):
    return tuple(b - a for a, b in zip(old[key], new[key], strict=True))


def attribute(before, after, results0, results1, arm, period, tx):
    by_path = {}
    for path in PATHS:
        timing = [delta(before, after, (c, path)) for c in range(8)]
        output = [delta(results0, results1, (c, path)) for c in range(8)]
        for r, outcomes in zip(timing, output, strict=True):
            require(r[1] == 0 and min(outcomes) >= 0 and sum(outcomes) == r[0],
                    "DSQ outcomes do not partition call count")
        empty, present, error = map(sum, zip(*output, strict=True))
        require(error == 0, "DSQ helper returned an error")
        if path in ("iter_open", "iter_close"):
            require(empty == 0, "iterator creation or destruction cannot return NULL")
        data = reduce_path(timing, period, tx)
        if data["calls"] and data["samples"] < 30:
            data.update(dict.fromkeys(TIME_FIELDS))
        by_path[path] = dict(path=path, zero_or_null=empty, positive_or_ok=present,
                             errors=error, **data)
    if arm == "E":
        require(not any(p["calls"] for p in by_path.values()), "DSQ helper called on EEVDF")
    else:
        require(all(by_path[k]["calls"] for k in
                    ("peek_cpu", "peek_preferred", "iter_open", "iter_next", "iter_close")),
                "empty F queue observer")
        require(not (by_path["peek_other"]["calls"] or by_path["count_other"]["calls"]),
                "DSQ ID outside F queues")
        for cpu in range(8):
            opened = delta(before, after, (cpu, "iter_open"))[0]
            advanced = delta(before, after, (cpu, "iter_next"))[0]
            closed = delta(before, after, (cpu, "iter_close"))[0]
            require(abs(opened - advanced) <= 2, "unpaired iterator advance")
            require(abs(opened - closed) <= 2, "unpaired iterator close")
    yield from by_path.values()


def measure(serial, replica, digest):
    boot, *blocks = re.split(r"^MEASURE ", serial, flags=re.M)
    period = (127, 131)[replica - 1]
    require(unique(boot, r"^ORIGIN-PERIOD (\d+)$") == str(period), "DSQ observer rate")
    previous = None
    for r, block in zip(windows(serial, replica, digest), blocks, strict=True):
        if r["phase"] == "clean":
            require(not re.search(r"^ORIGIN (BEFORE|AFTER) DSQ(?: |\-RESULT )", block, re.M),
                    "DSQ observer in clean window")
            continue
        for edge in ("BEFORE", "AFTER"):
            require(unique(block, rf"^ORIGIN {edge} CLOCK (\d+)$") == "1" and
                    unique(block, rf"^ORIGIN {edge} ESCAPED (\d+)$") == "0",
                    "invalid DSQ clock or CPU context")
        before, after = [snapshot(block, e, "DSQ", 10) for e in ("BEFORE", "AFTER")]
        results0, results1 = [snapshot(block, e, "DSQ-RESULT", 3) for e in ("BEFORE", "AFTER")]
        require(previous is None or previous == (before, results0), "DSQ counter discontinuity")
        previous = after, results1
        for row in attribute(before, after, results0, results1, r["arm"], period, r["transactions"]):
            yield dict(row=r["row"], arm=r["arm"], transactions=r["transactions"], **row)


def selftest():
    baseline = {k: (0,) * 10 for k in COORDS}
    results = {k: (0, 0, 0) for k in COORDS}
    paths = ("peek_cpu", "peek_preferred", "iter_open", "iter_next", "iter_close")
    measured = {**baseline,
                **{(2, p): (12700, 0, 100, 100, 0, 110000, 10000, 100000, 100, 10000)
                   for p in paths}}
    classified = {**results, **{(2, p): (0, 12700, 0) for p in paths},
                  (2, "peek_preferred"): (11500, 1200, 0)}
    got = {r["path"]: r for r in attribute(baseline, measured, results, classified, "F", 127, 1000)}
    require(got["peek_preferred"]["zero_or_null"] == 11500 and
            got["peek_preferred"]["adjusted_us_tx"] == 11.43 and
            got["iter_open"]["positive_or_ok"] == 12700, "DSQ estimator fixture")
    shorter = (12573, 0, 99, 99, 0, 108900, 9900, 99000, 99, 9900)
    one = (127, 0, 1, 1, 0, 1100, 100, 1000, 1, 100)
    for records, result, arm, need in (
            (measured, {**classified, (2, "peek_preferred"): (11500, 1199, 0)}, "F", "partition"),
            (measured, {**classified, (2, "iter_open"): (0, 12699, 1)}, "F", "returned an error"),
            (measured, classified, "E", "on EEVDF"),
            ({**measured, (2, "iter_close"): (12600, 0, 100, 100, 0, 110000, 10000, 100000, 100, 10000)},
             {**classified, (2, "iter_close"): (0, 12600, 0)}, "F", "unpaired iterator close"),
            ({**measured, (2, "iter_close"): shorter, (3, "iter_close"): one},
             {**classified, (2, "iter_close"): (0, 12573, 0), (3, "iter_close"): (0, 127, 0)},
             "F", "unpaired iterator close"),
            ({**measured, (2, "iter_next"): shorter},
             {**classified, (2, "iter_next"): (0, 12573, 0)}, "F", "unpaired iterator advance"),
            (measured, {**classified, (2, "iter_open"): (1, 12699, 0)}, "F", "cannot return NULL")):
        try:
            list(attribute(baseline, records, results, result, arm, 127, 1000))
        except ValueError as error:
            require(need in str(error), str(error))
        else:
            raise ValueError(f"missed DSQ control: {need}")
    check_serial(baseline, measured, results, classified)
    print("DSQ observer controls passed")


def check_serial(baseline, measured, results, classified):
    digest = "a" * 64
    cost = runpy.run_path(str(Path(__file__).resolve().parents[1] / "schedcost" / "read.py"))
    boot, *blocks = re.split(r"^MEASURE ", cost["fixture"](1, digest), flags=re.M)
    boot += "ORIGIN-PERIOD 127\n"

    def render(edge, runs):
        rows = [f"ORIGIN {edge} CLOCK 1", f"ORIGIN {edge} ESCAPED 0"]
        for kind, values, deltas in (("DSQ", baseline, measured), ("DSQ-RESULT", results, classified)):
            for cpu in range(8):
                for path in PATHS:
                    key = cpu, path
                    fields = " ".join(str(a + runs * b)
                                      for a, b in zip(values[key], deltas[key], strict=True))
                    rows.append(f"ORIGIN {edge} {kind} {cpu} {path} {fields}")
        return "\n".join(rows) + "\n"

    seen = 0
    for i in range(8, 16):
        heading, body = blocks[i].split("\n", 1)
        before = render("BEFORE", seen)
        seen += heading.endswith(" F")
        counts, done = body.split("\nDONE ", 1)
        blocks[i] = heading + "\n" + before + counts + "\n" + render("AFTER", seen) + "DONE " + done
    serial = "MEASURE ".join((boot, *blocks))
    official = list(measure(serial, 1, digest))
    require(len(official) == 8 * len(PATHS) and
            sum(r["zero_or_null"] for r in official if r["path"] == "peek_preferred") == 46000,
            "DSQ serial positive")
    start = next(line for line in blocks[8].splitlines() if line.startswith("ORIGIN BEFORE DSQ 0 "))
    last = "ORIGIN BEFORE DSQ 2 peek_cpu "
    mismatch = blocks[-1].replace(last + "50800 ", last + "50801 ", 1)
    require(mismatch != blocks[-1], "DSQ fixture window boundary")
    for bad, need in (
            (serial.replace(start, start + "\n" + start, 1), "duplicate DSQ"),
            (serial.replace(start, start.rsplit(" ", 1)[0], 1), "DSQ observer row"),
            (serial.replace("MEASURE 1 clean F\n", "MEASURE 1 clean F\n" + start + "\n", 1),
             "in clean window"),
            (serial.replace("ORIGIN BEFORE ESCAPED 0", "ORIGIN BEFORE ESCAPED 1", 1),
             "clock or CPU context"),
            ("MEASURE ".join((boot, *blocks[:-1], mismatch)), "counter discontinuity")):
        try:
            list(measure(bad, 1, digest))
        except ValueError as error:
            require(need in str(error), str(error))
        else:
            raise ValueError(f"missed serial control: {need}")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    else:
        _, path, replica, digest = sys.argv
        rows = list(measure(Path(path).read_text(), int(replica), digest))
        require(len(rows) == 8 * len(PATHS), "unexpected DSQ observer window count")
        writer = csv.DictWriter(sys.stdout, rows[0].keys(), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
