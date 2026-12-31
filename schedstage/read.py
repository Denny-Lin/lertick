# SPDX-License-Identifier: GPL-2.0-only
"""Validate the sampled scheduler callback and deferred-work brackets."""
import csv
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "schedorigin"))
from audit import reduce_path, unique, require, windows


PATHS = ("enqueue_wake", "enqueue_other", "dispatch", "running", "stopping", "kick_work")
TIME_FIELDS = ("elapsed_us_tx", "visible_steal_us_tx", "active_us_tx", "calibration_us_tx",
               "adjusted_us_tx")


def snapshot(block, edge):
    require(unique(block, rf"^ORIGIN {edge} CLOCK (\d+)$") == "1" and
            unique(block, rf"^ORIGIN {edge} ESCAPED (\d+)$") == "0",
            "callback clock or IRQ context")
    prefix = f"ORIGIN {edge} OP "
    rows = {}
    for line in block.splitlines():
        if not line.startswith(prefix):
            continue
        cpu, name, *values = line[len(prefix):].split()
        require(cpu.isdecimal() and len(values) == 10 and
                all(v.isdecimal() and int(v) < 2**64 for v in values), "callback fields")
        key = int(cpu), name
        require(key not in rows, "duplicate callback CPU/path")
        rows[key] = [int(v) for v in values]
    require(rows.keys() == {(cpu, k) for cpu in range(8) for k in PATHS},
            "incomplete callback records")
    return rows


def attribute(start, end, period, tx, arm, bpf_queue):
    result = {}
    for path in PATHS:
        deltas = ([b - a for a, b in zip(start[c, path], end[c, path], strict=True)]
                  for c in range(8))
        values = reduce_path(deltas, period, tx)
        if values["calls"] and values["samples"] < 30:
            values.update(dict.fromkeys(TIME_FIELDS))
        result[path] = values
    if arm == "E":
        require(all(x["calls"] == 0 for x in result.values()), "callback or kick activity on EEVDF")
    else:
        require(all(x["calls"] > 0 for x in result.values()), "empty F callback or kick bracket")
        enqueues = sum(result[k]["calls"] for k in ("enqueue_wake", "enqueue_other"))
        require(abs(bpf_queue - enqueues) <= max(128, enqueues * .001),
                "BPF enqueue count does not corroborate callback")
    for path, fields in result.items():
        yield dict(path=path, **fields)


def measure(serial, replica, digest, width=4):
    boot, *blocks = re.split(r"^MEASURE ", serial, flags=re.M)
    period = (127, 131)[replica - 1]
    require(unique(boot, r"^ORIGIN-PERIOD (\d+)$") == str(period), "callback sampling period")
    previous = None
    for r, block in zip(windows(serial, replica, digest, width), blocks, strict=True):
        if r["phase"] == "clean":
            require(not re.search(r"^ORIGIN (BEFORE|AFTER) OP ", block, re.M),
                    "callback probe in clean window")
            continue
        start, end = [snapshot(block, edge) for edge in ("BEFORE", "AFTER")]
        require(previous is None or start == previous, "callback counts changed between windows")
        previous = end
        bpf_queue = round(r.get("queued_tx", 0) * r["transactions"])
        for path in attribute(start, end, period, r["transactions"], r["arm"], bpf_queue):
            yield dict(row=r["row"], arm=r["arm"], transactions=r["transactions"], **path)


def selftest():
    zero = {k: [0] * 10 for k in ((c, p) for c in range(8) for p in PATHS)}
    measured = {**zero, **{(2, p): [12700, 0, 100, 100, 0, 110000, 10000, 100000, 100, 10000]
                          for p in PATHS}}
    rows = list(attribute(zero, measured, 127, 1000, "F", 25400))
    require(len(rows) == 6 and all(r["adjusted_us_tx"] == 11.43 for r in rows), "callback estimator")
    thin = {**measured, (2, "kick_work"): [127, 0, 1, 1, 0, 1100, 100, 1000, 1, 100]}
    kick = next(r for r in attribute(zero, thin, 127, 1000, "F", 25400) if r["path"] == "kick_work")
    require(kick["samples"] == 1 and all(kick[k] is None for k in TIME_FIELDS), "thin callback bracket")
    for clock, escaped in ((0, 0), (1, 1)):
        try:
            snapshot(f"ORIGIN BEFORE CLOCK {clock}\nORIGIN BEFORE ESCAPED {escaped}", "BEFORE")
        except ValueError as error:
            require("callback clock or IRQ context" in str(error), str(error))
        else:
            raise ValueError("missed invalid callback clock context")
    for counts, arm, queued, need in (
            (measured, "F", 25800, "does not corroborate"),
            (measured, "E", 0, "on EEVDF"),
            ({**measured, (2, "running"): [0] * 10}, "F", 25400, "empty F")):
        try:
            list(attribute(zero, counts, 127, 1000, arm, queued))
        except ValueError as error:
            require(need in str(error), str(error))
        else:
            raise ValueError(f"missed callback control: {need}")
    print("callback reader controls passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    else:
        _, path, replica, digest, *extra = sys.argv
        require(len(extra) <= 1, "unexpected arguments")
        width = int(extra[0]) if extra else 4
        data = list(measure(Path(path).read_text(), int(replica), digest, width))
        require(len(data) == 8 * len(PATHS), "incorrect callback row count")
        writer = csv.DictWriter(sys.stdout, list(data[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)
