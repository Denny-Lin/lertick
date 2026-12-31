# SPDX-License-Identifier: GPL-2.0-only
"""Reconcile the guest observer with independently counted CPU changes."""
import csv
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "schedcost"))
from read import fixture as cost_fixture, require, unique, windows


PATHS = ("wake_select", "wake_move", "dsq_kfunc", "remote_dsq", "remote_consume",
         "remote_local")
CHANGES = ("wake_move", "remote_dsq", "remote_consume", "remote_local")


def snapshot(block, edge):
    prefix = f"ORIGIN {edge} "
    require(unique(block, rf"^{prefix}CLOCK (\d+)$") == "1", "no guest steal clock")
    escaped = int(unique(block, rf"^{prefix}ESCAPED (\d+)$"))
    rows = {}
    for line in block.splitlines():
        if not line.startswith(prefix + "CPU "):
            continue
        cpu, path, *fields = line[len(prefix + "CPU "):].split()
        require(cpu.isdecimal() and len(fields) == 10 and
                all(v.isdecimal() and int(v) < 2**64 for v in fields), "observer fields")
        key = int(cpu), path
        require(key not in rows, "duplicate observer row")
        rows[key] = [int(v) for v in fields]
    require(rows.keys() == {(c, path) for c in range(8) for path in PATHS},
            "incomplete observer snapshot")
    return escaped, rows


def changes_from_perf(block):
    rows = {}
    for cpu, count in re.findall(r"^COUNT (\d+) migrate_changed_cpu (\d+) \d+ \d+$", block, re.M):
        key = int(cpu)
        require(key not in rows, "duplicate CPU-change trace counter")
        rows[key] = int(count)
    require(rows.keys() == set(range(8)), "missing CPU-change trace counter")
    return rows


def reduce_path(records, period, tx):
    called = unsafe = samples = rejected = covered = 0
    gross = stolen = active = calibration = 0.0
    for calls, bad_context, picked, ok, bad, wall, steal, net, cal, cal_ns in records:
        require(min(calls, bad_context, picked, ok, bad, wall, steal, net, cal, cal_ns) >= 0,
                "observer counter decreased")
        require(ok + bad == picked and cal <= picked and net + steal == wall,
                "observer sample or clock accounting")
        require((calls > 0 or picked == 0) and abs(picked * period - calls) < period,
                "unexpected observer sample frequency")
        require((ok or wall == 0) and (cal or cal_ns == 0), "unpaired clock sum")
        called += calls + bad_context
        unsafe += bad_context
        samples += ok
        rejected += bad
        if ok and cal:
            covered += calls
            gross += calls * wall / ok
            stolen += calls * steal / ok
            active += calls * net / ok
            calibration += calls * cal_ns / cal

    coverage = covered / called if called else 1.0
    usable = coverage >= .99 and unsafe == 0 and rejected <= (samples + rejected) * .02
    divisor = tx * 1000
    # Keep raw and calibrated estimates separate, and never round negative net to zero.
    return {"calls_tx": called / tx, "calls": called, "unsafe": unsafe, "samples": samples,
            "rejected": rejected, "coverage": coverage,
            "elapsed_us_tx": gross / divisor if usable else None,
            "visible_steal_us_tx": stolen / divisor if usable else None,
            "active_us_tx": active / divisor if usable else None,
            "calibration_us_tx": calibration / divisor if usable else None,
            "adjusted_us_tx": (active - calibration) / divisor if usable else None}


def attribute(block, row, period):
    require(unique(block, r"^ORIGIN-WAKE-PERIOD (\d+)$") ==
            str(1 if row["arm"] == "E" else period), "unexpected wake period")
    escaped0, before = snapshot(block, "BEFORE")
    escaped1, after = snapshot(block, "AFTER")
    require(escaped1 == escaped0 == 0, "observer changed CPU or IRQ context")
    records = {key: [after_value - before_value for after_value, before_value in
                     zip(after[key], before[key], strict=True)] for key in before}
    prof = {}
    for path in PATHS:
        path_period = 1 if path == "wake_move" and row["arm"] == "E" else period
        prof[path] = reduce_path([records[c, path] for c in range(8)], path_period,
                                 row["transactions"])
    wake_calls = prof["wake_move"]["calls"]
    remote_calls = sum(prof[k]["calls"] for k in CHANGES[1:])
    require(prof["wake_select"]["calls"] > 0, "observer saw no wake selection")
    if row["arm"] != "E":
        require(prof["dsq_kfunc"]["calls"] > 0, "observer saw no loaded scheduler moves")
    require(wake_calls <= prof["wake_select"]["calls"], "wake-change count exceeds selection")
    if row["arm"] == "E":
        require(remote_calls == prof["dsq_kfunc"]["calls"] == 0, "sched_ext moves in EEVDF")
    perf = changes_from_perf(block)
    rem = {c: perf[c] - sum(sum(records[c, k][:2]) for k in CHANGES) for c in range(8)}
    require(min(rem.values()) >= -8, "more observed changes than independent trace counts")
    tx = row["transactions"]
    return dict(row=row["row"], phase=row["phase"], arm=row["arm"], transactions=tx,
                trace_changes=sum(perf.values()), wake_changes=wake_calls, scx_changes=remote_calls,
                unattributed=sum(rem.values()), max_boundary_deficit=max(0, -min(rem.values())),
                trace_changes_tx=sum(perf.values()) / tx, wake_changes_tx=wake_calls / tx,
                scx_changes_tx=remote_calls / tx, unattributed_tx=sum(rem.values()) / tx,
                **{f"{name}_{metric}": value for name, m in prof.items()
                   for metric, value in m.items()})


def check_clean(block):
    require(not re.search(r"^ORIGIN(?: |-)", block, re.M), "observer during clean run")


def check_trial_residual(row):
    require(abs(row["unattributed"]) <= max(64, row["trace_changes"] * .001),
            "migration residual too large for attribution")


def read_origin(serial, replica, digest, trial=None):
    period = (127, 131)[replica - 1]
    boot, *blocks = re.split(r"^MEASURE ", serial, flags=re.M)
    require(unique(boot, r"^ORIGIN-PERIOD (\d+)$") == str(period), "observer configuration")
    for row, block in zip(windows(serial, replica, digest, trial), blocks, strict=True):
        if row["phase"] == "counted":
            result = attribute(block, row, period)
            if trial is not None:
                check_trial_residual(result)
            yield result
        else:
            check_clean(block)


def selftest():
    # Two emitters with equal sampling coverage and unequal opportunity counts.
    a = (30, 0, 3, 3, 0, 1800, 300, 1500, 3, 300)
    b = (50, 0, 5, 5, 0, 4000, 1000, 3000, 5, 500)
    total = reduce_path((a, b), 10, 10)
    require(total["calls"] == 80 and total["samples"] == 8, "calls and accepted")
    require(total["elapsed_us_tx"] == 5.8 and total["visible_steal_us_tx"] == 1.3 and
            total["active_us_tx"] == 4.5 and total["calibration_us_tx"] == .8 and
            total["adjusted_us_tx"] == 3.7, "opportunity weights and calibration")
    unseen = reduce_path((a, (1, 0, 0, 0, 0, 0, 0, 0, 0, 0)), 10, 10)
    require(unseen["coverage"] == 30 / 31 and unseen["active_us_tx"] is None,
            "unsampled work is not free")
    require(reduce_path((), 10, 10)["adjusted_us_tx"] == 0, "zero calls")

    def specimen(rate, populated=True, arm="F"):
        rows = ["ORIGIN-WAKE-PERIOD " + ("1" if arm == "E" else "127")]
        for edge in ("BEFORE", "AFTER"):
            rows += [f"ORIGIN {edge} CLOCK 1", f"ORIGIN {edge} ESCAPED 0"]
            for c in range(8):
                for path in ("wake_select", "wake_move", "dsq_kfunc", "remote_dsq",
                             "remote_consume", "remote_local"):
                    vals = "0 0 0 0 0 0 0 0 0 0"
                    if populated and edge == "AFTER" and c == 2:
                        vals = {"wake_select": "381 0 3 3 0 2100 900 1200 3 300",
                                "wake_move": "254 0 2 2 0 1200 400 800 2 200",
                                "dsq_kfunc": "381 0 3 3 0 2700 600 2100 3 300",
                                "remote_dsq": "127 0 1 1 0 600 0 600 1 100"}.get(path, vals)
                        if arm == "E":
                            vals = {"wake_select": "381 0 3 3 0 2100 900 1200 3 300",
                                    "wake_move": "4 0 4 4 0 640 0 640 4 100"}.get(
                                        path, "0 0 0 0 0 0 0 0 0 0")
                    rows.append(f"ORIGIN {edge} CPU {c} {path} {vals}")
        rows += [f"COUNT {c} migrate_changed_cpu {rate if c == 2 else 0} 2 2"
                 for c in range(8)]
        return "\n".join(rows)

    pg = dict(row=1, phase="counted", arm="F", transactions=100)
    x = attribute(specimen(383), pg, 127)
    require(x["wake_changes"] == 254 and x["scx_changes"] == 127 and
            x["unattributed"] == 2 and x["wake_changes_tx"] == 2.54 and
            x["scx_changes_tx"] == 1.27, "independent migration partition")
    trial = attribute(specimen(383, arm="P"), {**pg, "arm": "P"}, 127)
    require(trial["scx_changes"] == 127 and trial["wake_changes"] == 254, "trial sampled as loaded")
    check_trial_residual(trial)
    mixed = attribute(specimen(500, arm="P"), {**pg, "arm": "P"}, 127)
    try:
        check_trial_residual(mixed)
    except ValueError as caught:
        require("residual too large" in str(caught), str(caught))
    else:
        raise ValueError("undetected large positive trial residual")
    rare_e = specimen(6, arm="E")
    e = attribute(rare_e, {**pg, "arm": "E"}, 127)
    require(e["wake_changes"] == e["wake_move_samples"] == 4 and
            e["scx_changes"] == 0 and e["unattributed"] == 2, "rare E branch")
    for arm, log, error in (
            ("F", specimen(383, populated=False), "no wake selection"),
            ("F", specimen(383).replace("AFTER CPU 2 dsq_kfunc 381 0 3 3 0 2700 600 2100 3 300",
                                        "AFTER CPU 2 dsq_kfunc 0 0 0 0 0 0 0 0 0 0"),
             "no loaded scheduler moves"),
            ("F", specimen(372), "more observed changes"),
            ("F", specimen(383).replace("ORIGIN BEFORE CLOCK 1", "ORIGIN BEFORE CLOCK 0"),
             "no guest steal clock"),
            ("F", specimen(383).replace("381 0 3 3 0 2100 900 1200", "381 0 3 3 0 2100 900 1201"),
             "sample or clock accounting"),
            ("E", rare_e.replace("4 0 4 4 0 640 0 640 4 100", "4 0 3 3 0 480 0 480 3 75"),
             "sample frequency"),
            ("E", rare_e.replace("AFTER CPU 2 dsq_kfunc 0 0 0 0 0 0 0 0 0 0",
                                 "AFTER CPU 2 dsq_kfunc 127 0 1 1 0 600 0 600 1 100"),
             "sched_ext moves in EEVDF")):
        try:
            attribute(log, {**pg, "arm": arm}, 127)
        except ValueError as caught:
            require(error in str(caught), str(caught))
        else:
            raise ValueError(f"missed negative control for {error}")
    check_clean("STAT BEFORE ctxt 112")
    try:
        check_clean("ORIGIN-WAKE-PERIOD 127")
    except ValueError as caught:
        require("observer during clean run" in str(caught), str(caught))
    else:
        raise ValueError("undetected observer in a clean window")

    digest = "a" * 64
    blocks = re.split(r"^MEASURE ", cost_fixture(1, digest), flags=re.M)
    blocks[0] += "ORIGIN-PERIOD 127\n"
    for i in range(9, 17):
        header, body = blocks[i].split("\n", 1)
        fields = specimen(383, arm=header.split()[2]).splitlines()
        observer = "\n".join(s for s in fields if s.startswith("ORIGIN"))
        blocks[i] = header + "\n" + observer + "\n" + body
    observed = list(read_origin("MEASURE ".join(blocks), 1, digest))
    require(len(observed) == 8 and observed[0]["arm"] == "E" and
            observed[0]["wake_changes"] == 4 and observed[1]["scx_changes"] == 127,
            "observer serial integration")
    print("scheduler origin reader selftest passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    elif len(sys.argv) in (4, 5):
        rows = list(read_origin(Path(sys.argv[1]).read_text(), int(sys.argv[2]), *sys.argv[3:]))
        require(len(rows) == 8, "expected eight observed windows")
        writer = csv.DictWriter(sys.stdout, rows[0].keys(), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    else:
        sys.exit("usage: audit.py SERIAL_LOG REPLICA F_SHA256 [P_SHA256] | --selftest")
