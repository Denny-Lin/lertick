# SPDX-License-Identifier: GPL-2.0-only
"""Validate and report the common scheduler IRQ-off brackets."""
import csv
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "schedorigin"))
from audit import cost_fixture, reduce_path, require, unique, windows

PATHS = (
    "core_schedule", "core_lock", "core_block", "core_pick",
    "core_wake", "core_switch_pre", "core_switch_finish",
)


def snapshot(block, edge):
    prefix = f"ORIGIN {edge} CORE "
    require(unique(block, rf"^ORIGIN {edge} CLOCK (\d+)$") == "1",
            "missing KVM steal clock")
    require(unique(block, rf"^ORIGIN {edge} ESCAPED (\d+)$") == "0",
            "bracket escaped CPU or IRQ context")
    rows = {}
    for line in block.splitlines():
        if not line.startswith(prefix):
            continue
        cpu, path, *values = line[len(prefix):].split()
        require(cpu.isdecimal() and len(values) == 10 and
                all(v.isdecimal() and int(v) < 2**64 for v in values),
                "invalid core observer counters")
        key = int(cpu), path
        require(key not in rows, "duplicate core observer CPU or path")
        rows[key] = [int(v) for v in values]
    require(rows.keys() == {(cpu, path) for cpu in range(8) for path in PATHS},
            "incomplete core observer snapshot")
    return rows


def switch_counts(block):
    counts = {}
    for cpu, count in re.findall(r"^COUNT (\d+) sched_switch (\d+) \d+ \d+$", block, re.M):
        cpu = int(cpu)
        require(cpu not in counts, "duplicate scheduler switch trace count")
        counts[cpu] = int(count)
    require(counts.keys() == set(range(8)), "incomplete scheduler switch trace counts")
    return counts


def attribute(before, after, period, tx, switches):
    delta = {key: [b - a for a, b in zip(before[key], after[key], strict=True)]
             for key in before}
    # Each entry to the measured scheduling region acquires this lock once.
    for cpu in range(8):
        require(delta[cpu, "core_schedule"][:2] == delta[cpu, "core_lock"][:2],
                "lock and enclosing region call counts disagree")
        pre = delta[cpu, "core_switch_pre"][0]
        finish = delta[cpu, "core_switch_finish"][0]
        trace = switches[cpu]
        require(abs(pre - finish) <= 2, f"CPU {cpu}: switch preparation and finish counts disagree")
        require(pre <= trace + 2 and trace - pre <= max(32, trace // 100),
                f"CPU {cpu}: core switches do not match sched_switch coverage")
    result = {}
    for path in PATHS:
        values = reduce_path([delta[cpu, path] for cpu in range(8)], period, tx)
        require(values["calls"] > 0 and values["samples"] >= 30 and
                values["adjusted_us_tx"] is not None, f"{path}: insufficient profile coverage")
        result[path] = values
    yield from (dict(path=path, **row) for path, row in result.items())


def measure(serial, replica, binary_sha):
    boot, *blocks = re.split(r"^MEASURE ", serial, flags=re.M)
    period = (127, 131)[replica - 1]
    require(unique(boot, r"^ORIGIN-PERIOD (\d+)$") == str(period), "observer period")
    previous = None
    for row, block in zip(windows(serial, replica, binary_sha), blocks, strict=True):
        if row["phase"] == "clean":
            require(not re.search(r"^ORIGIN (?:BEFORE|AFTER) CORE ", block, re.M),
                    "core observer ran during clean window")
            continue
        before, after = [snapshot(block, edge) for edge in ("BEFORE", "AFTER")]
        require(previous is None or before == previous, "core observer ran outside its window")
        previous = after
        for path in attribute(before, after, period, row["transactions"], switch_counts(block)):
            yield dict(row=row["row"], arm=row["arm"], transactions=row["transactions"], **path)


def serial_fixture(replica, digest):
    period = (127, 131)[replica - 1]
    totals = {(cpu, path): [0] * 10 for cpu in range(8) for path in PATHS}
    parts = re.split(r"^MEASURE ", cost_fixture(replica, digest), flags=re.M)
    report = [parts[0] + f"ORIGIN-PERIOD {period}\n"]
    for block in parts[1:]:
        report.append("MEASURE " + block)
        if block.splitlines()[0].split()[1] != "counted":
            continue
        switches = switch_counts(block)
        for edge in ("BEFORE", "AFTER"):
            if edge == "AFTER":
                for key, before in totals.items():
                    calls = switches[key[0]]
                    samples = (calls + period - 1) // period
                    after = [calls, 0, samples, samples, 0, samples * 1100,
                             samples * 100, samples * 1000, samples, samples * 100]
                    totals[key] = [a + b for a, b in zip(before, after, strict=True)]
            records = [f"ORIGIN {edge} CLOCK 1", f"ORIGIN {edge} ESCAPED 0"]
            records += [f"ORIGIN {edge} CORE {cpu} {name} " + " ".join(map(str, values))
                        for (cpu, name), values in totals.items()]
            report.append("\n".join(records) + "\n")
    return "".join(report)


def selftest():
    baseline = {(cpu, path): [0] * 10 for cpu in range(8) for path in PATHS}
    measured = {**baseline, **{(2, path): [12700, 0, 100, 100, 0, 110000, 10000,
                                         100000, 100, 10000] for path in PATHS}}
    trace = {cpu: 12702 if cpu == 2 else 0 for cpu in range(8)}
    result = list(attribute(baseline, measured, 127, 1000, trace))
    require(len(result) == len(PATHS) and
            all(abs(row["adjusted_us_tx"] - 11.43) < 1e-8 for row in result),
            "core estimator values")
    negatives = (
        ("core_lock", [0] * 10, "enclosing region"),
        ("core_pick", [12700, 0, 100, 10, 90, 11000, 1000, 10000, 100, 10000],
         "insufficient profile"),
        ("core_switch_finish", [25400, 0, 200, 200, 0, 220000, 20000,
                               200000, 200, 20000], "switch preparation"),
    )
    for path, row, message in negatives:
        try:
            list(attribute(baseline, {**measured, (2, path): row}, 127, 1000, trace))
        except ValueError as error:
            require(message in str(error), str(error))
        else:
            raise ValueError(f"negative control escaped: {path}")
    edge = {**measured, (2, "core_switch_finish"): [12701, *measured[2, "core_switch_finish"][1:]]}
    require(len(list(attribute(baseline, edge, 127, 1000, trace))) == len(PATHS),
            "one switch at the observer boundary must be accepted")
    swapped = {**measured,
               (2, "core_switch_finish"): [12690, *measured[2, "core_switch_finish"][1:]],
               (3, "core_switch_finish"): [10, 0, 0, 0, 0, 0, 0, 0, 0, 0]}
    try:
        list(attribute(baseline, swapped, 127, 1000, trace))
    except ValueError as error:
        require("CPU 2: switch preparation and finish" in str(error), str(error))
    else:
        raise ValueError("compensating switch counts escaped validation")
    for replica, expected in ((1, (9, "E", 16, "E")), (2, (1, "F", 8, "F"))):
        digest = "a" * 64
        output = list(measure(serial_fixture(replica, digest), replica, digest))
        first, last = output[0], output[-1]
        require(len(output) == 56 and
                (first["row"], first["arm"], last["row"], last["arm"]) == expected,
                "paired serial order or coverage")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
        print("common scheduler observer controls passed")
    elif len(sys.argv) == 4:
        serial = Path(sys.argv[1]).read_text()
        data = list(measure(serial, int(sys.argv[2]), sys.argv[3]))
        require(len(data) == 8 * len(PATHS), "unexpected number of counted intervals")
        writer = csv.DictWriter(sys.stdout, data[0].keys(), delimiter="\t")
        writer.writeheader()
        writer.writerows(data)
    else:
        sys.exit("usage: read.py SERIAL_LOG REPLICA F_SHA256 | --selftest")
