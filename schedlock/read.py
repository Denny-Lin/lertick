# SPDX-License-Identifier: GPL-2.0-only
"""Check per-outcome lock acquisition data and reduce sampled elapsed time."""
import csv
from pathlib import Path
import re
import runpy
import sys

route = runpy.run_path(str(Path(__file__).resolve().parents[1] / "schedroute" / "read.py"))
ROUTES = route["ROUTES"]
columns, snapshot = route["columns"], route["snapshot"]
require, windows = route["require"], route["windows"]
LOCKS = ("source_rq", "source_dsq", "dest_rq", "dispatch_rq")
EXPECTED = {
    "reject_early": (),
    "local_fail": ("source_dsq",),
    "local_done": ("source_dsq",),
    "remote_fail": ("source_rq", "source_dsq", "dispatch_rq"),
    "remote_transfer": ("source_rq", "source_dsq", "dest_rq"),
    "remote_same": ("source_rq", "source_dsq", "dispatch_rq"),
    "external_fail": ("source_rq", "source_dsq"),
    "external_transfer": ("source_rq", "source_dsq", "dest_rq"),
    "external_same": ("source_rq", "source_dsq"),
}


def lock_rows(block, edge):
    prefix = f"ORIGIN {edge} LOCK "
    rows = {}
    for line in block.splitlines():
        if not line.startswith(prefix):
            continue
        cpu, group, lock, *values = line[len(prefix):].split()
        require(cpu.isdecimal() and len(values) == 7 and all(
            v.isdecimal() and int(v) < 2**64 for v in values), "lock row fields")
        key = int(cpu), group, lock
        require(key not in rows, "duplicate lock row")
        rows[key] = tuple(map(int, values))
    require(rows.keys() == {(cpu, group, lock) for cpu in range(8)
                            for group in ROUTES for lock in LOCKS}, "incomplete lock rows")
    return rows


def delta(old, new, key):
    return tuple(b - a for a, b in zip(old[key], new[key], strict=True))


def summary(block, tx, arm, emitters=range(8)):
    before, after = [lock_rows(block, edge) for edge in ("BEFORE", "AFTER")]
    old, new = [columns(block, edge) for edge in ("BEFORE", "AFTER")]
    (escaped0, o0), (escaped1, o1) = [snapshot(block, edge) for edge in ("BEFORE", "AFTER")]
    require(escaped0 == escaped1 == 0, "lock clock escaped")
    total = sum(delta(old, new, k)[0] for k in old)
    require((arm == "F" and total > 0) or (arm == "E" and total == 0), "lock plan arm count")
    cal = {}
    for cpu in range(8):
        record = delta(o0, o1, (cpu, "dsq_kfunc"))
        require(min(record) >= 0 and record[1] == 0, "unsafe parent bracket")
        n, t = record[8:10]
        cal[cpu] = t / n if n else None
    for group in ROUTES:
        for lock in LOCKS:
            calls = samples = rejected = covered = 0
            times = dict.fromkeys(("elapsed", "steal", "active", "cal"), 0.0)
            for cpu in range(8):
                r = delta(before, after, (cpu, group, lock))
                n, chosen, active_samples, dropped, elapsed, steal, active = r
                expect = delta(old, new, (cpu, group))[:2] if lock in EXPECTED[group] else (0, 0)
                require(r[:2] == expect, f"lock count vs route {group} {lock}")
                require(min(r) >= 0 and chosen <= n and active_samples + dropped == chosen and
                        steal + active == elapsed and (active_samples or not elapsed),
                        "inconsistent lock clocks")
                if cpu not in emitters:
                    continue
                calls += n
                samples += active_samples
                rejected += dropped
                if active_samples and cal[cpu] is not None:
                    covered += n
                    for k, v in (("elapsed", elapsed), ("steal", steal), ("active", active)):
                        times[k] += n * v / active_samples
                    times["cal"] += n * cal[cpu]
            coverage = covered / calls if calls else 1.0
            valid = not calls or (coverage >= .99 and samples >= 30 and
                                  rejected <= (samples + rejected) * .02)
            times["adjusted"] = times["active"] - times["cal"]
            yield dict(outcome=group, lock=lock, calls=calls, calls_tx=calls / tx,
                       samples=samples, rejected=rejected, coverage=coverage,
                       **{k + "_us_tx": v / (1000 * tx) if valid else None for k, v in times.items()})


def read_locks(serial, replica, digest, width=4):
    _, *blocks = re.split(r"^MEASURE ", serial, flags=re.M)
    previous = None
    for row, block in zip(windows(serial, replica, digest, width), blocks, strict=True):
        if row["phase"] == "clean":
            require(not re.search(r"^ORIGIN (BEFORE|AFTER) LOCK ", block, re.M),
                    "lock sample in clean window")
            continue
        if previous is not None:
            require(lock_rows(block, "BEFORE") == previous, "lock changes between counted windows")
        previous = lock_rows(block, "AFTER")
        for cell in summary(block, row["transactions"], row["arm"]):
            yield dict(row=row["row"], arm=row["arm"], transactions=row["transactions"], **cell)


def selftest():
    cohorts = {
        2: ("remote_fail", {"source_rq": 6000, "source_dsq": 1200, "dispatch_rq": 3000}),
        3: ("remote_transfer", {"source_rq": 6000, "source_dsq": 1500, "dest_rq": 7200}),
        4: ("local_done", {"source_dsq": 1500}),
    }
    records = []
    for edge in ("BEFORE", "AFTER"):
        records += [f"ORIGIN {edge} CLOCK 1", f"ORIGIN {edge} ESCAPED 0"]
        for cpu in range(8):
            cohort, locks = cohorts.get(cpu, ("", {})) if edge == "AFTER" else ("", {})
            for path in ("wake_select", "wake_move", "dsq_kfunc", "remote_dsq",
                         "remote_consume", "remote_local"):
                vals = ("4000 0 30 30 0 18000 0 18000 30 600" if cohort and path == "dsq_kfunc"
                        else "0 0 0 0 0 0 0 0 0 0")
                records.append(f"ORIGIN {edge} CPU {cpu} {path} {vals}")
            for group in ROUTES:
                active = group == cohort
                vals = "4000 30 30 0 18000 0 18000" if active else "0 0 0 0 0 0 0"
                records.append(f"ORIGIN {edge} MOVE {cpu} {group} {vals}")
                for lock in LOCKS:
                    ns = locks.get(lock)
                    vals = f"4000 30 30 0 {ns} 0 {ns}" if active and ns else "0 0 0 0 0 0 0"
                    records.append(f"ORIGIN {edge} LOCK {cpu} {group} {lock} {vals}")
    serial = "\n".join(records)
    rows = {(r["outcome"], r["lock"]): r for r in summary(serial, 1000, "F")}
    expect = {"source_rq": .72, "source_dsq": .08, "dispatch_rq": .32, "dest_rq": 0}
    require(all(rows["remote_fail", k]["adjusted_us_tx"] == v for k, v in expect.items()),
            "fixture timing")
    require(rows["remote_transfer", "dest_rq"]["adjusted_us_tx"] == .88 and
            rows["remote_transfer", "dispatch_rq"]["calls"] == 0 and
            rows["local_done", "source_rq"]["calls"] == 0 and
            rows["local_done", "source_dsq"]["adjusted_us_tx"] == .12, "lock path fixture")
    lower = {(r["outcome"], r["lock"]): r for r in summary(serial, 1000, "F", range(4))}
    upper = {(r["outcome"], r["lock"]): r for r in summary(serial, 1000, "F", range(4, 8))}
    require(lower["remote_fail", "source_rq"]["adjusted_us_tx"] == .72 and
            upper["remote_fail", "source_rq"]["calls"] == 0 and
            lower["local_done", "source_dsq"]["calls"] == 0 and
            upper["local_done", "source_dsq"]["adjusted_us_tx"] == .12,
            "emitter group fixture")
    exchanged = serial.replace("AFTER LOCK 2 remote_fail dispatch_rq 4000",
                               "AFTER LOCK 2 remote_fail dest_rq 4000").replace(
        "AFTER LOCK 2 remote_fail dest_rq 0", "AFTER LOCK 2 remote_fail dispatch_rq 0")
    for changed, reason in (
            (serial.replace("AFTER LOCK 2 remote_fail source_rq 4000",
                            "AFTER LOCK 2 remote_fail source_rq 3999"), "count vs route"),
            (serial.replace("AFTER LOCK 2 remote_fail source_dsq 4000 30 30 0 1200 0 1200",
                            "AFTER LOCK 2 remote_fail source_dsq 4000 30 29 1 1200 0 1000"),
             "inconsistent lock clocks"),
            (exchanged, "count vs route remote_fail dest_rq"),
            (serial.replace("AFTER LOCK 2 remote_fail dispatch_rq",
                            "AFTER LOCK 2 remote_fail dest_rq"), "duplicate")):
        try:
            list(summary(changed, 1000, "F"))
        except ValueError as error:
            require(reason in str(error), str(error))
        else:
            raise ValueError(f"missed lock control: {reason}")
    print("lock acquisition reader controls passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    else:
        _, path, replica, digest, *args = sys.argv
        width = int(args[0]) if args else 4
        rows = list(read_locks(Path(path).read_text(), int(replica), digest, width))
        require(len(rows) == 8 * len(ROUTES) * len(LOCKS), "wrong lock window count")
        writer = csv.DictWriter(sys.stdout, list(rows[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
