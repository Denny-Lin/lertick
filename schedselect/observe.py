# SPDX-License-Identifier: GPL-2.0-only
"""Reconcile the observer and independent migration counts for the two policies."""
import csv
from pathlib import Path
import re
import runpy
import sys


ROOT = Path(__file__).resolve().parents[1]
PG = runpy.run_path(str(ROOT / "schedselect/read.py"))
COST = runpy.run_path(str(ROOT / "schedcost/read.py"))
ORIGIN = runpy.run_path(str(ROOT / "schedorigin/audit.py"))
ROUTE = runpy.run_path(str(ROOT / "schedroute/read.py"))
LOCK = runpy.run_path(str(ROOT / "schedlock/read.py"))
require, unique = PG["require"], PG["unique"]


def observe(serial, digest, period):
    pg = list(PG["measurements"](serial, digest, 30, True, period))
    boot, *blocks = re.split(r"^MEASURE ", serial, flags=re.M)
    unique(boot, r"^ORIGIN-COUNTER ([a-f0-9]{64})  /bin/sched-count$")
    origin, routes, locks = [], [], []
    previous = None
    for row, block in zip(pg, blocks, strict=True):
        tp = row["tps"]
        tx = row["transactions"]
        ctxt0, ctxt1, start, end = map(int, unique(
            block, r"^ORIGIN-BOUNDS (\d+) (\d+) (\d+) (\d+)$"))
        wall = end - start
        seconds = tx / tp
        require(start > 0 and seconds - .025 <= wall / 1e9 <= seconds + 1.5,
                "observed window duration")
        perf = COST["trace_counts"](block, "counted", tx, ctxt0, ctxt1, seconds, wall, 8)
        captures = [
            (ORIGIN["snapshot"](block, edge),
             ROUTE["columns"](block, edge),
             LOCK["lock_rows"](block, edge))
            for edge in ("BEFORE", "AFTER")
        ]
        if previous is not None:
            require(captures[0] == previous, "observer changed between measured windows")
        previous = captures[1]
        fields = dict(row=row["row"], arm=row["arm"], transactions=tx)
        counter_arm = "E" if row["arm"] == "E" else "F"
        out = ORIGIN["attribute"](block, {**fields, "arm": counter_arm, "phase": "counted"}, period)
        origin.append({**out, "arm": row["arm"], **perf})
        routes.extend({**fields, **r} for r in ROUTE["aggregate"](block, tx, counter_arm))
        locks.extend({**fields, **r} for r in LOCK["summary"](block, tx, counter_arm))
    require(len(origin) == 32 and len(routes) == 32 * 9 and len(locks) == 32 * 9 * 4,
            "observer result size")
    return {"windows": pg, "origin": origin, "routes": routes, "locks": locks}


def observer_fixture(digest):
    counted = re.split(r"^MEASURE ", COST["fixture"](1, digest), flags=re.M)[9]
    perf = [line for line in counted.splitlines() if line.startswith(("COUNT", "FILTER "))]
    boot, *blocks = re.split(r"^MEASURE ", PG["fixture"](digest, offered=True), flags=re.M)
    boot += "ORIGIN-COUNTER " + "c" * 64 + "  /bin/sched-count\nSELECT-ORIGIN-PERIOD 127\n"
    moves = wakes = 0
    wrapped = [boot]
    for block in blocks:
        label, body = block.split("\n", 1)
        _, arm = label.split()
        records = [f"ORIGIN-WAKE-PERIOD {1 if arm == 'E' else 127}",
                   "ORIGIN-BOUNDS 1000 13000 1000000000 31900000000", *perf]
        for edge in ("BEFORE", "AFTER"):
            if edge == "AFTER":
                wakes += 1
                moves += arm != "E"
            records += [f"ORIGIN {edge} CLOCK 1", f"ORIGIN {edge} ESCAPED 0"]
            for cpu in range(8):
                for route in ORIGIN["PATHS"]:
                    n = wakes if route == "wake_select" else moves if route == "dsq_kfunc" else 0
                    n = n if cpu == 0 else 0
                    values = (3810*n, 0, 30*n, 30*n, 0, 3000*n, 0, 3000*n, 30*n, 300*n)
                    records.append(f"ORIGIN {edge} CPU {cpu} {route} " + " ".join(map(str, values)))
                for route in ROUTE["ROUTES"]:
                    n = moves if cpu == 0 and route == "local_done" else 0
                    values = (3810*n, 30*n, 30*n, 0, 3000*n, 0, 3000*n)
                    records.append(f"ORIGIN {edge} MOVE {cpu} {route} " + " ".join(map(str, values)))
                    for site in LOCK["LOCKS"]:
                        v = values if site == "source_dsq" else (0,) * 7
                        records.append(f"ORIGIN {edge} LOCK {cpu} {route} {site} "
                                       + " ".join(map(str, v)))
        wrapped.append(label + "\n" + "\n".join(records) + "\n" + body)
    return wrapped


def selftest():
    digest = "a" * 64
    wrapped = observer_fixture(digest)
    serial = "MEASURE ".join(wrapped)
    got = observe(serial, digest, 127)
    local = ROUTE["ROUTES"].index("local_done")
    require(got["origin"][0]["arm"] == "E" and got["origin"][0]["dsq_kfunc_calls"] == 0 and
            got["origin"][4]["arm"] == "current" and
            got["origin"][4]["dsq_kfunc_calls"] == got["routes"][4 * 9 + local]["calls"] == 3810,
            "offered origin adapter controls")
    broken_link = wrapped.copy()
    anchor = "ORIGIN BEFORE CPU 1 wake_select 0 0 0 0 0 0 0 0 0 0"
    require(anchor in broken_link[2], "missing continuity fixture anchor")
    broken_link[2] = broken_link[2].replace(anchor, anchor[:-1] + "1", 1)
    for text, why in (
            (serial.replace("ORIGIN-COUNTER ", "OTHER-COUNTER ", 1), "ORIGIN-COUNTER"),
            (serial.replace("1000000000 31900000000", "1000000000 1000000001", 1),
             "observed window duration"),
            ("MEASURE ".join(broken_link), "observer changed between measured windows")):
        try:
            observe(text, digest, 127)
        except ValueError as error:
            require(why in str(error), str(error))
        else:
            raise ValueError(f"missed observed window control: {why}")
    print("offered origin integration controls passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    else:
        _, raw, digest, period, dest = sys.argv
        for name, rows in observe(Path(raw).read_text(), digest, int(period)).items():
            with (Path(dest) / (name + ".tsv")).open("x") as output:
                writer = csv.DictWriter(output, list(rows[0]), delimiter="\t", lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
