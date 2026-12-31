# SPDX-License-Identifier: GPL-2.0-only
"""Check fixed-work hackbench windows and reuse the existing raw observers."""
import csv
from pathlib import Path
import re
import runpy
import sys


ROOT = Path(__file__).resolve().parents[1]
cost = runpy.run_path(str(ROOT / "schedcost" / "read.py"))
origin = runpy.run_path(str(ROOT / "schedorigin" / "audit.py"))
move = runpy.run_path(str(ROOT / "schedroute" / "read.py"))
lock = runpy.run_path(str(ROOT / "schedlock" / "read.py"))
miss = runpy.run_path(str(ROOT / "schedmiss" / "read.py"))
require, unique = (cost[name] for name in ("require", "unique"))
HASH = r"[a-f0-9]{64}"
WORK = "Running in process mode with 64 groups using 40 file descriptors each (== 2560 tasks)"
MESSAGES = "Each sender will pass 1000 messages of 100 bytes"
WARM_WORK = "Running in process mode with 8 groups using 40 file descriptors each (== 320 tasks)"
WARM_MESSAGES = "Each sender will pass 160 messages of 100 bytes"
PERF_PREFIXES = ("COUNT ", "COUNT-INNER ", "COUNT-WALL ", "FILTER ")


def windows(serial, replica, digest, hb_digest):
    require(replica in (1, 2) and all(re.fullmatch(HASH, v) for v in (digest, hb_digest)),
            "host provenance")
    boot, *blocks = re.split(r"^MEASURE ", serial, flags=re.M)
    require(len(blocks) == 16, "window count")
    hz = int(unique(boot, rf"^PROFILE {replica} hackbench (\d+)$"))
    require(0 < hz <= 10000, "CPU tick rate")
    unique(boot, r"^(KERNEL 7\.0\.0-schedorigin x86_64)$")
    unique(boot, r"^(CPU-CONTROLLERS none)$")
    unique(serial, r"^(COST-FINISHED\nGUEST-EXIT 0)$")
    require(re.findall(r"^GUEST-EXIT (.+)$", serial, re.M) == ["0"], "guest exit")
    require(unique(boot, rf"^F-BINARY ({HASH})  /arms/base/scx_lertick$") == digest and
            unique(boot, rf"^HB-BINARY ({HASH})  /usr/bin/hackbench$") == hb_digest,
            "packaged binary")
    seq = int(unique(blocks[0], r"^LOAD-SEQ (\d+) \d+$"))
    seen = set()
    phases = ("clean", "counted") if replica == 1 else ("counted", "clean")
    for i, block in enumerate(blocks, 1):
        phase = phases[(i - 1) // 8]
        arm = cost["ORDERS"][(i - 1) // 8].split()[(i - 1) % 8]
        label = f"{i} {phase} {arm}"
        require(block.startswith(label + "\n"), "window order")
        command = f"/bin/sched-count {phase} /tmp/enter-pg /tmp/hb-run -g 64 -l 1000"
        require(unique(block, r"^WORKLOAD (.+)$") == command, "workload argv")
        output = unique(block, r"^HB-OUTPUT-BEGIN\n([\s\S]*?)^HB-OUTPUT-END$")
        counters_in_output = [line for line in output.splitlines() if line.startswith(PERF_PREFIXES)]
        require(counters_in_output == [line for line in block.splitlines()
                                       if line.startswith(PERF_PREFIXES)], "counter output scope")
        lines = [line for line in output.splitlines() if not line.startswith(PERF_PREFIXES)]
        require(len(lines) == 5 and re.fullmatch(r"Cpus_allowed_list:[ \t]+0-3", lines[0]) and
                lines[1] == "HB-CGROUP 0::/pg", "workload affinity or output shape")
        require(lines[2:4] == [WORK, MESSAGES] and unique(block, r"^HB-EXIT (\d+)$") == "0" and
                unique(block, r"^HB-CGROUP-POPULATED (\d+)$") == "0" and
                not re.search(r"^HB-STDERR ", block, re.M), "workload result")
        require(unique(block, r"^HB-WARM (Running in process mode .+)$") == WARM_WORK and
                unique(block, r"^HB-WARM (Each sender will pass .+)$") == WARM_MESSAGES and
                unique(block, r"^HB-WARM Cpus_allowed_list:[ \t]+(\S+)$") == "0-3" and
                unique(block, r"^HB-WARM HB-CGROUP (.+)$") == "0::/pg" and
                unique(block, r"^HB-WARM-CGROUP-POPULATED (\d+)$") == "0" and
                unique(block, r"^HB-WARM-EXIT (\d+)$") == "0", "warm-up result")
        seconds = float(unique(lines[4], r"^Time: (\d+(?:\.\d+)?)$"))
        a, b = map(int, unique(block, r"^WINDOW-WALL (\d+) (\d+)$"))
        require(a > 0 and seconds > 0 and b > a and
                seconds - .025 <= (b - a) / 1e9, "workload timing window")
        seq, stats = cost["scheduler"](block, arm, digest, seq, seen)
        require(unique(block, r"^DONE (.+)$") == f"{label} {seq}", "teardown")
        e = stats.pop("event_deltas", "-")
        require("_BYPASS_" not in e, "sched_ext bypass in measured window")
        cpu, ctxt0, ctxt1 = cost["snapshots"](block, hz, 1)
        counters = cost["trace_counts"](block, phase, 1, ctxt0, ctxt1, seconds, b - a)
        yield dict(row=i, phase=phase, arm=arm, seconds=seconds, outer_seconds=(b - a) / 1e9,
                   events=e, **cpu, **counters, **stats), block


def per_run(row):
    return {k.removesuffix("_tx") + "_run" if k.endswith("_tx") else k: v
            for k, v in row.items() if k != "transactions"}


def reduce(serial, replica, digest, hb_digest):
    boot = serial.split("\nMEASURE ", 1)[0]
    period = (127, 131)[replica - 1]
    require(unique(boot, r"^ORIGIN-PERIOD (\d+)$") == str(period), "observer period")
    tables = {k: [] for k in ("windows", "origin", "routes", "locks", "misses")}
    previous = previous_locks = None
    for row, block in windows(serial, replica, digest, hb_digest):
        tables["windows"].append({
            key.replace("pgmask_", "mask_").replace("pg_cgroup_", "workload_cgroup_"): value
            for key, value in per_run(row).items()})
        if row["phase"] == "clean":
            origin["check_clean"](block)
            continue
        meta = dict(row=row["row"], arm=row["arm"])
        cohort = row["arm"]
        attributed = origin["attribute"](block, dict(row, transactions=1), period)
        for path in origin["PATHS"]:
            if attributed[path + "_calls"] and attributed[path + "_samples"] < 30:
                for name in ("elapsed", "visible_steal", "active", "calibration", "adjusted"):
                    attributed[f"{path}_{name}_us_tx"] = None
        tables["origin"].append(per_run(attributed))
        tables["routes"].extend(per_run(dict(meta, **v)) for v in move["aggregate"](block, 1, cohort))
        tables["locks"].extend(per_run(dict(meta, **v)) for v in lock["summary"](block, 1, cohort))
        before, after = [miss["snapshot"](block, edge) for edge in ("BEFORE", "AFTER")]
        require(previous is None or before == previous, "observer continuity")
        previous = after
        old, new = [lock["lock_rows"](block, edge) for edge in ("BEFORE", "AFTER")]
        require(previous_locks is None or old == previous_locks, "lock continuity")
        previous_locks = new
        rows = miss["split_window"](before, after, old, new)
        require(cohort == "F" or not rows, "EEVDF move observations")
        tables["misses"].extend(dict(meta, **r) for r in rows)
    return tables


def serial_fixture(replica, sched, hb):
    raw = cost["fixture"](replica, sched)
    raw = raw.replace(f"PROFILE {replica} 30", f"PROFILE {replica} hackbench")
    raw = raw.replace("KERNEL 7.0.0-lab x86_64",
                      f"KERNEL 7.0.0-schedorigin x86_64\nHB-BINARY {hb}  /usr/bin/hackbench")
    raw = re.sub(r"^(WORKLOAD /bin/sched-count \w+ /tmp/enter-pg) .+$",
                 r"\1 /tmp/hb-run -g 64 -l 1000", raw, flags=re.M)
    result = "\n".join(["HB-OUTPUT-BEGIN", "Cpus_allowed_list:\t0-3", "HB-CGROUP 0::/pg",
                         WORK, MESSAGES, "Time: 30.000", "HB-OUTPUT-END", "HB-EXIT 0",
                         "HB-CGROUP-POPULATED 0", "HB-WARM Cpus_allowed_list:\t0-3",
                         "HB-WARM HB-CGROUP 0::/pg", f"HB-WARM {WARM_WORK}",
                         f"HB-WARM {WARM_MESSAGES}", "HB-WARM-CGROUP-POPULATED 0",
                         "HB-WARM-EXIT 0"])
    boot, *blocks = re.split(r"^MEASURE ", raw, flags=re.M)
    for i, block in enumerate(blocks):
        perf = [line for line in block.splitlines() if line.startswith(PERF_PREFIXES)]
        rest = "\n".join(line for line in block.split("\n") if not line.startswith(PERF_PREFIXES))
        receipt = result.replace("HB-OUTPUT-END", "\n".join([*perf, "HB-OUTPUT-END"]))
        blocks[i] = rest.replace("duration: 30 s", receipt)
    return "MEASURE ".join([boot, *blocks])


def serialized_observer(serial, replica):
    period = (127, 131)[replica - 1]
    boot, *blocks = re.split(r"^MEASURE ", serial, flags=re.M)
    boot += f"ORIGIN-PERIOD {period}\n"
    n = 32 * period
    f = e = 0
    for i, block in enumerate(blocks):
        label, rest = block.split("\n", 1)
        _, phase, arm = label.split()
        if phase == "clean":
            continue
        wake_period = period if arm == "F" else 1
        records = [f"ORIGIN-WAKE-PERIOD {wake_period}"]
        for edge in ("BEFORE", "AFTER"):
            if edge == "AFTER":
                f += arm == "F"
                e += arm == "E"
            p = f"ORIGIN {edge}"
            records += [f"{p} CLOCK 1", f"{p} ESCAPED 0"]
            for cpu in range(8):
                def emit(group, values):
                    records.append(f"{p} {group} " + " ".join(map(str, values)))

                observed_f = f if cpu == 2 else 0
                observed_e = e if cpu == 2 else 0
                calls_f = (n, 0, 32, 32, 0, 64000, 6400, 57600, 32, 640)
                observations = {
                    "wake_select": [v * (observed_f + observed_e) for v in calls_f],
                    "wake_move": [4 * (period * observed_f + observed_e), 0,
                                  *[v * (observed_f + observed_e)
                                    for v in (4, 4, 0, 2000, 0, 2000, 4, 80)]],
                    "dsq_kfunc": [v * observed_f for v in calls_f],
                }
                for path in origin["PATHS"]:
                    emit(f"CPU {cpu} {path}", observations.get(path, (0,) * 10))
                records.append(f"{p} MISS-CPU {cpu}")
                if observed_f:
                    emit(f"MISS {cpu} 0 1 1", [observed_f * v for v in (32, 32, 32000, 3200)])
                for route, locks in lock["EXPECTED"].items():
                    scale = observed_f if route == "remote_fail" else 0
                    emit(f"MOVE {cpu} {route}", [scale * v for v in
                                                (n, 32, 32, 0, 64000, 6400, 57600)])
                    for site in lock["LOCKS"]:
                        values = ((n, 32, 32, 0, 32000, 3200, 28800)
                                  if site in locks else (0,) * 7)
                        emit(f"LOCK {cpu} {route} {site}", [scale * v for v in values])
        blocks[i] = "\n".join([label, *records, rest])
    return "MEASURE ".join([boot, *blocks])


def selftest():
    sched, hb = "a" * 64, "c" * 64
    raw = serial_fixture(1, sched, hb)
    rows = list(windows(raw, 1, sched, hb))
    require(len(rows) == 16 and rows[0][0]["outer_seconds"] == 30.9 and
            rows[0][0]["system_us_tx"] == 1400000 and rows[0][0]["seconds"] == 30,
            "valid hackbench fixture")
    for old, new, reason in ((WORK, WORK.replace("2560", "2561"), "workload result"),
                             ("Time: 30.000", "Time: 31.000", "workload timing window"),
                             ("HB-CGROUP 0::/pg", "HB-CGROUP 0::/", "workload affinity"),
                             ("-g 64 -l 1000", "-g 63 -l 1000", "workload argv"),
                             (WARM_MESSAGES, WARM_MESSAGES.replace("160", "161"), "warm-up result"),
                             ("HB-WARM-CGROUP-POPULATED 0", "HB-WARM-CGROUP-POPULATED 1",
                              "warm-up result"),
                             ("HB-CGROUP-POPULATED 0", "HB-CGROUP-POPULATED 1", "workload result"),
                             ("Time: 30.000\n", "Unexpected output\nTime: 30.000\n", "output shape"),
                             ("HB-EXIT 0", "HB-EXIT 1", "workload result")):
        sample = raw.replace(old, new, 1)
        require(sample != raw, "unchanged hackbench test")
        try:
            list(windows(sample, 1, sched, hb))
        except ValueError as err:
            require(reason in str(err), str(err))
        else:
            raise ValueError(f"missed hackbench reader control {reason}")
    for replica in (1, 2):
        fixture = serialized_observer(serial_fixture(replica, sched, hb), replica)
        tables = reduce(fixture, replica, sched, hb)
        require([len(tables[k]) for k in ("windows", "origin", "routes", "locks", "misses")] ==
                [16, 8, 72, 288, 4], "complete observer fixture")
        measured = [r for r in tables["origin"] if r["arm"] == "F"]
        n = 32 * (127, 131)[replica - 1]
        require(all(r["dsq_kfunc_calls_run"] == n and r["scx_changes_run"] == 0
                    for r in measured) and sum(r["selected"] for r in tables["misses"]) == 128,
                "observer units and miss cohorts")
    print("hackbench workload reader controls passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    else:
        _, serial, replica, digest, hb_digest, directory = sys.argv
        tables = reduce(Path(serial).read_text(), int(replica), digest, hb_digest)
        for name, rows in tables.items():
            require(rows, f"no results for {name}")
            fields = list(dict.fromkeys(key for row in rows for key in row))
            with (Path(directory) / f"{name}.tsv").open("x") as output:
                writer = csv.DictWriter(output, fields, delimiter="\t", lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
