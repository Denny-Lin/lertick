# SPDX-License-Identifier: GPL-2.0-only
"""Reconcile sampled move observations against the source runqueue clock."""
import csv
from pathlib import Path
import re
import runpy
import sys


base = runpy.run_path(str(Path(__file__).resolve().parents[1] / "schedlock" / "read.py"))
lock_rows, windows, require = (base[name] for name in ("lock_rows", "windows", "require"))
fixture = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                             "schedcost" / "read.py"))["fixture"]
REASONS = ("compatible", "membership", "sequence", "holding", "task_rq")
ROUTES = (("remote_transfer", "remote_same"), ("remote_fail",))


def natural(word):
    require(word.isascii() and word.isdecimal() and int(word) < 2**64,
            "move observation number")
    return int(word)


def snapshot(block, edge):
    prefix = f"ORIGIN {edge} "
    cpus = set()
    rows = {}
    for line in block.splitlines():
        if line.startswith(prefix + "MISS-CPU "):
            cpu = natural(line.removeprefix(prefix + "MISS-CPU "))
            require(cpu not in cpus and cpu < 8, "duplicate or unexpected move CPU")
            cpus.add(cpu)
        elif line.startswith(prefix + "MISS "):
            fields = line.removeprefix(prefix + "MISS ").split()
            require(len(fields) == 8, "move observation shape")
            cpu, before, after, final, selected, accepted, wall, steal = map(natural, fields)
            key = cpu, before, after, final
            require(cpu in cpus and all(v < len(REASONS) for v in key[1:]) and key not in rows,
                    "duplicate or unexpected move observation")
            require(selected > 0 and selected >= accepted and wall >= steal and
                    (accepted > 0 or wall == 0), "move observation clock")
            rows[key] = selected, accepted, wall, steal
    require(cpus == set(range(8)), "incomplete move CPU set")
    return rows


def split_window(before, after, old_lock, new_lock):
    require(before.keys() <= after.keys(), "move observation cell removed")
    totals = {(cpu, bad): [0, 0, 0, 0] for cpu in range(8) for bad in (False, True)}
    rows = []
    for key, end in sorted(after.items()):
        start = before.get(key, (0, 0, 0, 0))
        d = tuple(b - a for a, b in zip(start, end, strict=True))
        selected, accepted, wall, steal = d
        require(min(d) >= 0 and selected >= accepted and wall >= steal and
                (accepted > 0 or wall == 0), "move observation delta")
        if not selected:
            continue
        cpu, first, second, final = key
        total = totals[cpu, final != 0]
        for i, value in enumerate(d):
            total[i] += value
        rows.append(dict(cpu=cpu, before_rq=REASONS[first], after_rq=REASONS[second],
                         locked=REASONS[final], selected=selected, accepted=accepted,
                         wall_ns=wall, steal_ns=steal))
    for (cpu, bad), observed in totals.items():
        for pos, idx in enumerate((1, 2, 4, 5)):
            expected = sum(new_lock[cpu, name, "source_rq"][idx] -
                           old_lock[cpu, name, "source_rq"][idx] for name in ROUTES[bad])
            require(observed[pos] == expected, f"move partition cpu={cpu} rejected={bad}")
    return rows


def read_misses(serial, replica, digest):
    _, *blocks = re.split(r"^MEASURE ", serial, flags=re.M)
    previous = None
    for row, block in zip(windows(serial, replica, digest), blocks, strict=True):
        if row["phase"] == "clean":
            require(not re.search(r"^ORIGIN (BEFORE|AFTER) MISS[ -]", block, re.M),
                    "move sample in clean window")
            continue
        before, after = [snapshot(block, edge) for edge in ("BEFORE", "AFTER")]
        require(previous is None or previous == before, "move observations between windows")
        previous = after
        old, new = [lock_rows(block, edge) for edge in ("BEFORE", "AFTER")]
        rows = split_window(before, after, old, new)
        require(row["arm"] == "F" or not rows, "unexpected EEVDF move observations")
        for entry in rows:
            yield dict(row=row["row"], arm=row["arm"], transactions=row["transactions"], **entry)


def rejected(check, reason):
    try:
        check()
    except ValueError as error:
        require(reason in str(error), str(error))
    else:
        raise ValueError(f"missed control: {reason}")


def serial_fixture(replica, digest, count_eevdf=False):
    boot, *blocks = re.split(r"^MEASURE ", fixture(replica, digest), flags=re.M)
    seen = 0
    for i, block in enumerate(blocks):
        _, phase, arm = block.split("\n", 1)[0].split()
        if phase == "clean":
            continue
        records = []
        for edge in ("BEFORE", "AFTER"):
            if edge == "AFTER" and (arm == "F" or count_eevdf):
                seen += 1
            for cpu in range(8):
                p = f"ORIGIN {edge}"
                records.append(f"{p} MISS-CPU {cpu}")
                if cpu == 0 and seen:
                    records.append(f"{p} MISS 0 0 1 1 {2 * seen} {seen} {30 * seen} {10 * seen}")
                    records.append(f"{p} MISS 0 2 0 0 {seen} {seen} {20 * seen} {3 * seen}")
                for route, locks in base["EXPECTED"].items():
                    for lock in base["LOCKS"]:
                        vals = (0,) * 7
                        if cpu == 0 and lock == "source_rq" and lock in locks:
                            if route == "remote_fail":
                                vals = tuple(v * seen for v in (200, 2, 1, 1, 30, 10, 20))
                            if route == "remote_transfer":
                                vals = tuple(v * seen for v in (100, 1, 1, 0, 20, 3, 17))
                        payload = " ".join(map(str, vals))
                        records.append(f"{p} LOCK {cpu} {route} {lock} {payload}")
        label, rest = block.split("\n", 1)
        blocks[i] = "\n".join([label, *records, rest])
    return "MEASURE ".join([boot, *blocks])


def selftest():
    prefix = "ORIGIN AFTER "
    text = "\n".join(prefix + f"MISS-CPU {cpu}" for cpu in range(8))
    text += "\n" + prefix + "MISS 0 0 1 1 2 1 30 10"
    text += "\n" + prefix + "MISS 0 2 0 0 1 1 20 3"
    data = snapshot(text, "AFTER")
    old = {(cpu, route, "source_rq"): (0,) * 7
           for cpu in range(8) for group in ROUTES for route in group}
    new = dict(old)
    new[0, "remote_fail", "source_rq"] = (200, 2, 1, 1, 30, 10, 20)
    new[0, "remote_transfer", "source_rq"] = (100, 1, 1, 0, 20, 3, 17)
    rows = split_window({}, data, old, new)
    require(len(rows) == 2 and rows[0]["before_rq"] == "compatible" and
            rows[0]["after_rq"] == rows[0]["locked"] == "membership" and
            rows[0]["wall_ns"] == 30 and rows[1]["before_rq"] == "sequence" and
            rows[1]["locked"] == "compatible", "move fixture")
    for changed, reason in (
            (text.replace("MISS-CPU 7", "MISS-CPU 6"), "unexpected move CPU"),
            (text.replace("MISS-CPU 7", "MISSING 7"), "incomplete move CPU"),
            (text + "\n" + prefix + "MISS 0 0 1 1 2 1 30 10", "unexpected move observation"),
            (text.replace("0 0 1 1 2 1", "0 0 1 5 2 1"), "unexpected move observation"),
            (text.replace("2 1 30 10", "2 1 30 31"), "move observation clock")):
        rejected(lambda: snapshot(changed, "AFTER"), reason)
    for changed in (
            text.replace("MISS 0 0 1 1 2 1 30 10", "MISS 0 0 1 0 2 1 30 10", 1),
            text.replace("MISS 0 0 1 1 2 1 30 10", "MISS 0 0 1 1 2 1 31 10", 1),
            text.replace("MISS 0 0 1 1 2 1 30 10", "MISS 0 0 1 1 2 2 30 10", 1),
            text.replace("MISS 0 0 1 1 2 1 30 10", "MISS 0 0 1 1 3 1 30 10", 1)):
        rejected(lambda: split_window({}, snapshot(changed, "AFTER"), old, new),
                 "move partition cpu=0")
    rejected(lambda: split_window(data, {}, old, new), "cell removed")
    digest = "a" * 64
    for replica, expected in ((1, [10, 11, 14, 15]), (2, [1, 4, 5, 8])):
        serial = serial_fixture(replica, digest)
        rows = list(read_misses(serial, replica, digest))
        require(len(rows) == 8 and [r["row"] for r in rows[::2]] == expected and
                all(r["arm"] == "F" and r["selected"] == 2 and r["accepted"] == 1
                    for r in rows[::2]), "full serialized move fixture")
    serial = serial_fixture(1, digest)
    clean_contamination = serial.replace("\nMEASURE 1 clean F\n",
                                         "\nMEASURE 1 clean F\nORIGIN BEFORE MISS-CPU 0\n", 1)
    discontinuous = serial.replace("ORIGIN BEFORE MISS 0 0 1 1 2 1 30 10",
                                   "ORIGIN BEFORE MISS 0 0 1 1 3 1 30 10", 1)
    for changed, reason in ((clean_contamination, "sample in clean window"),
                            (discontinuous, "observations between windows"),
                            (serial_fixture(1, digest, count_eevdf=True), "EEVDF move observations")):
        require(changed != serial, "unchanged full serial control")
        rejected(lambda: list(read_misses(changed, 1, digest)), reason)
    print("move observation reader controls passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    else:
        _, path, replica, digest = sys.argv
        rows = list(read_misses(Path(path).read_text(), int(replica), digest))
        require(rows, "no sampled remote moves")
        writer = csv.DictWriter(sys.stdout, list(rows[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
