# SPDX-License-Identifier: GPL-2.0-only
"""Check per-window pressure and report lock acquisition by emitting CPU set."""
import csv
from pathlib import Path
import re
import runpy
import sys

LOCK_READER = runpy.run_path(str(Path(__file__).with_name("read.py")))
require, windows, summary = (LOCK_READER[k] for k in ("require", "windows", "summary"))


def placements(boot, mode):
    require(re.findall(r"^BACKGROUND ([^\n]+)$", boot, re.M) == [mode],
            "background mode")
    rows = re.findall(r"^BURNER (\d+) (\d+)$", boot, re.M)
    require(len(rows) == len(re.findall(r"^BURNER ", boot, re.M)), "malformed burner")
    pids = {int(core): int(pid) for core, pid in rows}
    want = set(range(4, 8)) if mode == "busy" else set()
    require(pids.keys() == want and len(pids) == len(rows) == len(set(pids.values())) and
            all(pid > 1 for pid in pids.values()), "burner placements")
    return pids


def snapshot(block, edge, pids):
    pattern = rf"^BURN {edge} (\d+) (\d+) (\d+) (\d+) (\d+)$"
    seen = {}
    for cpu, pid, start, user, system in re.findall(pattern, block, re.M):
        cpu, pid, start, user, system = map(int, (cpu, pid, start, user, system))
        require(cpu not in seen and pids.get(cpu) == pid and start > 0, "burner identity")
        seen[cpu] = start, user, system
    require(seen.keys() == pids.keys() and
            len(seen) == len(re.findall(rf"^BURN {edge} ", block, re.M)), "burner snapshot")
    return seen


def usage(block, pids, hz, wall_ns, previous):
    before, after = (snapshot(block, edge, pids) for edge in ("BEFORE", "AFTER"))
    result = {}
    for cpu, (start, user, system) in before.items():
        end_start, end_user, end_system = after[cpu]
        require(start == end_start and end_user >= user and end_system >= system,
                "burner restarted or counters decreased")
        if previous:
            last_start, last_user, last_system = previous[cpu]
            require(start == last_start and user >= last_user and system >= last_system,
                    "burner continuity")
        seconds = (end_user - user + end_system - system) / hz
        require(1 <= seconds <= wall_ns / 1e9 + 1, "burner CPU progress")
        result[f"cpu{cpu}_seconds"] = seconds
    return result, after


def write(path, rows):
    with path.open("x") as output:
        writer = csv.DictWriter(output, rows[0].keys(), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def selftest():
    boot = "BACKGROUND busy\n" + "".join(f"BURNER {cpu} {cpu + 10}\n" for cpu in range(4, 8))
    pids = placements(boot, "busy")
    raw = "".join(f"BURN {edge} {cpu} {pid} 99 {ticks} 4\n"
                  for edge, ticks in (("BEFORE", 100), ("AFTER", 1000))
                  for cpu, pid in pids.items())
    found, end = usage(raw, pids, 100, 30_000_000_000, {})
    require(found == {f"cpu{cpu}_seconds": 9 for cpu in range(4, 8)} and
            end[4] == (99, 1000, 4), "burner fixture")
    require(usage("", placements("BACKGROUND idle\n", "idle"), 100, 30_000_000_000, {}) ==
            ({}, {}), "idle fixture")
    for changed, why in (
            (raw.replace("AFTER 4 14 99", "AFTER 4 14 98"), "burner restarted"),
            (raw.replace("AFTER 4 14 99 1000", "AFTER 4 14 99 100"), "burner CPU progress"),
            (raw.replace("AFTER 4 14", "AFTER 4 15"), "burner identity"),
            (re.sub(r"^BURN AFTER 4 .*\n", "", raw, flags=re.M), "burner snapshot")):
        try:
            usage(changed, pids, 100, 30_000_000_000, {})
        except ValueError as error:
            require(why in str(error), str(error))
        else:
            raise ValueError(f"missed burner control: {why}")
    print("pressure reader controls passed")


def collect(serial, replica, digest, mode, directory):
    boot, *blocks = re.split(r"^MEASURE ", serial, flags=re.M)
    pids = placements(boot, mode)
    hz = int(re.search(r"^PROFILE [12] 30 (\d+)$", boot, re.M)[1])
    previous = {}
    activity, locks = [], []
    for row, block in zip(windows(serial, replica, digest, 4), blocks, strict=True):
        progress, previous = usage(block, pids, hz, row["window_ns"], previous)
        label = {k: row[k] for k in ("row", "arm", "transactions")}
        activity.append({**label, **progress})
        if row["phase"] == "counted":
            total = summary(block, row["transactions"], row["arm"])
            pg = summary(block, row["transactions"], row["arm"], range(4))
            other = summary(block, row["transactions"], row["arm"], range(4, 8))
            for all_cpus, a, b in zip(total, pg, other, strict=True):
                for key in ("outcome", "lock"):
                    require(all_cpus[key] == a[key] == b[key], "emitter coordinate")
                for key in ("calls", "samples", "rejected"):
                    require(all_cpus[key] == a[key] + b[key], "emitter count partition")
                locks.extend(({**label, "emitters": "0-3", **a},
                              {**label, "emitters": "4-7", **b}))
    write(directory / "burners.tsv", activity)
    write(directory / "locks-by-emitter.tsv", locks)


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    else:
        _, filename, replica, digest, mode, path = sys.argv
        require(mode in ("idle", "busy"), "background mode")
        collect(Path(filename).read_text(), int(replica), digest, mode, Path(path))
