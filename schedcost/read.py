# SPDX-License-Identifier: GPL-2.0
"""Validate serial windows and reduce raw CPU counters per transaction."""
import csv
import json
from pathlib import Path
import re
import sys


NAMES = ("sched_waking", "sched_wakeup", "sched_wakeup_new", "sched_switch",
         "sched_migrate_task", "migrate_same_cpu", "migrate_changed_cpu")
ORDERS = ("F E E F F E E F", "E F F E E F F E")
CPU_KEYS = {"cpu", "ctxt", *(f"cpu{i}" for i in range(8))}
CGROUP_KEYS = {"usage_usec", "user_usec", "system_usec"}
SCX_EVENTS = {"SCX_EV_" + name for name in (
    "SELECT_CPU_FALLBACK", "DISPATCH_LOCAL_DSQ_OFFLINE", "DISPATCH_KEEP_LAST",
    "ENQ_SKIP_EXITING", "ENQ_SKIP_MIGRATION_DISABLED", "REFILL_SLICE_DFL",
    "BYPASS_DURATION", "BYPASS_DISPATCH", "BYPASS_ACTIVATE")}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(text, pattern):
    matches = re.findall(pattern, text, re.M)
    require(len(matches) == 1, f"expected one {pattern}, got {len(matches)}")
    return matches[0]


def keyed(text, prefix, grab, expected):
    rows = {}
    for line in text.splitlines():
        if line.startswith(prefix):
            key, values = grab(line[len(prefix):].split())
            require(key not in rows, f"duplicate {prefix}{key}")
            rows[key] = values
    require(set(rows) == expected, f"incomplete {prefix}{set(rows)}")
    return rows


def snapshots(text, hz, tx, width=4):
    def stat(fields):
        key, *ticks = fields
        require(len(ticks) == (1 if key == "ctxt" else 10) and
                all(v.isdecimal() for v in ticks), f"invalid {key} fields")
        return key, [int(v) for v in ticks]

    def cgroup(fields):
        require(len(fields) == 2 and fields[1].isdecimal(), "cgroup counter")
        return fields[0], int(fields[1])

    st0, st1 = (keyed(text, f"STAT {edge} ", stat, CPU_KEYS)
                for edge in ("BEFORE", "AFTER"))
    d = {k: [y - x for x, y in zip(st0[k], st1[k], strict=True)] for k in st0}
    require(all(x >= 0 for values in d.values() for i, x in enumerate(values)
                if i != 4), "decreasing proc stat")
    cg0, cg1 = (keyed(text, f"CG {edge} ", cgroup, CGROUP_KEYS)
                for edge in ("BEFORE", "AFTER"))
    c = {k: cg1[k] - cg0[k] for k in cg0}
    require(all(v > 0 for v in c.values()) and
            abs(c["usage_usec"] - c["user_usec"] - c["system_usec"]) <=
            max(1000, c["usage_usec"] * .01), "invalid cgroup accounting")
    microseconds = 1e6 / hz / tx

    def totals(keys):
        return [sum(d[k][i] for k in keys) * microseconds for i in range(10)]

    a, p = totals(("cpu",)), totals(tuple(f"cpu{i}" for i in range(width)))
    out = {
        "busy_us_tx": sum(a[i] for i in (0, 1, 2, 5, 6)),
        "system_us_tx": a[2],
        "pgmask_system_us_tx": p[2],
        "steal_us_tx": a[7],
        "pgmask_steal_us_tx": p[7],
        "pg_cgroup_busy_us_tx": c["usage_usec"] / tx,
        "pg_cgroup_system_us_tx": c["system_usec"] / tx,
        "ctxt_tx": d["ctxt"][0] / tx,
    }
    require(out["system_us_tx"] > 0 and out["ctxt_tx"] > 0, "empty CPU accounting")
    return out, st0["ctxt"][0], st1["ctxt"][0]


def trace_counts(text, phase, tx, outer0, outer1, pg_seconds, window_ns, width=4):
    if phase == "clean":
        require(not re.search(r"^(?:COUNT(?: |-)|FILTER )", text, re.M),
                "count in clean window")
        return {}

    for label, relation in (("migrate_same_cpu", "=="), ("migrate_changed_cpu", "!=")):
        expression = " || ".join(f"(orig_cpu == {cpu} && dest_cpu {relation} {cpu})"
                                  for cpu in range(8))
        require(unique(text, rf"^FILTER {label} (.+)$") == expression, "migration filter")

    def record(fields):
        cpu, name, count, enabled, running = fields
        require(all(v.isdecimal() for v in (cpu, count, enabled, running)),
                "invalid event numbers")
        return (int(cpu), name), tuple(int(v) for v in (count, enabled, running))

    counters = keyed(text, "COUNT ", record,
                     {(cpu, name) for cpu in range(8) for name in NAMES})
    wall = int(unique(text, r"^COUNT-WALL (\d+)$"))
    require((pg_seconds - .025) * 1e9 <= wall <= window_ns, "counted-window duration")
    require(all(wall * .98 <= e <= wall and 0 < r <= e and r >= e * .995
                for _, e, r in counters.values()), "incomplete perf count coverage")
    inner0, inner1 = map(int, unique(text, r"^COUNT-INNER (\d+) (\d+)$"))
    result = {}
    for name in NAMES:
        values = [counters[cpu, name][0] for cpu in range(8)]
        result[name + "_tx"] = sum(values) / tx
        result[name + "_pgmask_tx"] = sum(values[:width]) / tx
    switches = sum(counters[cpu, "sched_switch"][0] for cpu in range(8))
    require(outer0 <= inner0 <= inner1 <= outer1 and
            inner1 - inner0 - 8 <= switches <= outer1 - outer0 + 8 and
            switches > 0, "sched_switch count outside ctxt brackets")
    require(all(result[name + "_tx"] > 0 for name in
                ("sched_waking", "sched_wakeup", "sched_wakeup_new")), "empty wake counts")
    residuals = []
    for cpu in range(8):
        total, same, changed = (counters[cpu, name][0] for name in
                                ("sched_migrate_task", "migrate_same_cpu", "migrate_changed_cpu"))
        residual = total - same - changed
        require(abs(residual) <= 8, f"migration filters do not reconcile on CPU {cpu}")
        residuals.append(residual)
    result["migration_residual_events"] = sum(residuals)
    result["migration_abs_residual_events"] = sum(abs(r) for r in residuals)
    result["migration_max_abs_cpu_residual"] = max(map(abs, residuals))
    result["min_fraction_running"] = min(r / e for _, e, r in counters.values())
    return result


def scheduler(text, tag, digest, seq, seen):
    start, active = map(int, unique(text, r"^LOAD-SEQ (\d+) (\d+)$"))
    require(start == seq and active == start + (tag == "F"), "load sequence")
    if tag == "E":
        require(not re.search(r"^(?:BPF |EVENT |LIVE-BINARY |EXIT:)", text, re.M),
                "BPF or loader record in EEVDF window")
        return active, {}

    require(unique(text, r"^LIVE-BINARY ([a-f0-9]{64})  /proc/\d+/exe$") == digest,
            "loaded binary digest")
    unique(text, r"^(EXIT: unregistered from user space.*)$")
    b, e = (json.loads(unique(text, rf"^BPF {edge} (\{{.*\}})$"))["stats"]
            for edge in ("BEFORE", "AFTER"))
    map_id = b["id"]
    require(type(map_id) is int and map_id > 0 and map_id == e["id"] and map_id not in seen,
            "unexpected stats map ID")
    seen.add(map_id)

    def values(obj):
        data = obj["data"]
        require(len(data) == 72 and all(len(row) == 1 and type(row[0]) is int and
                                        0 <= row[0] < 2**64 for row in data), "stats shape")
        return [row[0] for row in data]

    delta = [y - x for x, y in zip(values(b), values(e), strict=True)]
    require(min(delta) >= 0, "stats decreased")
    a = [sum(delta[i:i + 8]) for i in range(0, len(delta), 8)]
    require(a[1] > 0, "missing enqueues")
    out = dict(zip(("idle_dispatches", "queued", "continuations", "retries",
                   "rescans", "shifts", "progress_reads", "idle_first", "idle_found"),
                   a, strict=True))
    events = []
    for edge in ("BEFORE", "AFTER"):
        block = re.findall(rf"^EVENT {edge} (SCX_EV_\w+)\s+(\d+)$", text, re.M)
        require(len(block) == len(SCX_EVENTS) and set(dict(block)) == SCX_EVENTS,
                "incorrect kernel event names")
        require(len(re.findall(rf"^EVENT {edge} ", text, re.M)) == len(block),
                "malformed kernel event")
        events.append({key: int(value) for key, value in block})
    old, new = events
    require(old.keys() == new.keys() and all(new[k] >= old[k] for k in old),
            "kernel events changed identity or decreased")
    out["event_deltas"] = ",".join(f"{k}={new[k] - old[k]}" for k in sorted(new)
                                  if new[k] != old[k]) or "-"
    return active, out


def workload(phase, row):
    return (f"/bin/sched-count {phase} /tmp/enter-pg pgbench -h /tmp/pg "
            "-n -S -s 10 -c 16 -j 4 -T 30 -l --sampling-rate=0.10 "
            f"--log-prefix=lat-{row} postgres")


def windows(serial, replica, digest, width=4):
    require(replica in (1, 2) and re.fullmatch(r"[a-f0-9]{64}", digest), "host provenance")
    require(width in (4, 8), "unexpected workload affinity width")
    boot, *blocks = re.split(r"^MEASURE ", serial, flags=re.M)
    require(len(blocks) == 16, "expected 16 windows")
    hz = int(unique(boot, rf"^PROFILE {replica} 30 (\d+)$"))
    require(0 < hz <= 10000, "kernel clock tick rate")
    unique(boot, r"^(KERNEL 7\.0\.[^ ]+ x86_64)$")
    require(unique(boot, r"^F-BINARY ([a-f0-9]{64})  /arms/base/scx_lertick$") == digest,
            "packaged binary")
    unique(boot, r"^(COUNTER-BINARY [a-f0-9]{64}  /bin/sched-count)$")
    unique(boot, r"^(CPU-CONTROLLERS none)$")
    if width == 8 or re.search(r"^POSSIBLE-CPUS\b", boot, re.M):
        require(unique(boot, r"^POSSIBLE-CPUS\b([^\n]*)$") == " 0-7",
                "unexpected POSSIBLE-CPUS value")
    mask = unique(boot, r"^Cpus_allowed_list:[ \t]*([^\n]*)$")
    require(mask == f"0-{width - 1}", "unexpected Cpus_allowed_list")
    unique(boot, r"^(PG-CGROUP 0::/pg)$")
    unique(serial, r"^(COST-FINISHED\nGUEST-EXIT 0)$")
    require(re.findall(r"^GUEST-EXIT (\d+)$", serial, re.M) == ["0"], "guest exit")
    seen = set()
    seq = int(unique(blocks[0], r"^LOAD-SEQ (\d+) \d+$"))
    for i, text in enumerate(blocks, 1):
        phases = ("clean", "counted") if replica == 1 else ("counted", "clean")
        phase = phases[(i - 1) // 8]
        tag = ORDERS[(i - 1) // 8].split()[(i - 1) % 8]
        label = f"{i} {phase} {tag}"
        require(text.startswith(label + "\n"), "window order " + label)
        try:
            require(unique(text, r"^WORKLOAD (.+)$") == workload(phase, i), "workload argv")
            for pattern, expected in (
                    (r"^duration: (\d+) s$", "30"),
                    (r"^transaction type: (.+)$", "<builtin: select only>"),
                    (r"^scaling factor: (\d+)$", "10"),
                    (r"^number of clients: (\d+)$", "16"),
                    (r"^number of threads: (\d+)$", "4"),
                    (r"^number of failed transactions: (\d+) \(", "0")):
                require(unique(text, pattern) == expected, f"unexpected {pattern}")
            tx = int(unique(text, r"^number of transactions actually processed: (\d+)$"))
            tps = float(unique(text, r"^tps = (\d+\.\d+) "))
            require(tx > 0 and tps > 0 and abs(tx / tps - 30) < 1.5, "transaction denominator")
            pg_seconds = tx / tps
            wall0, wall1 = map(int, unique(text, r"^WINDOW-WALL (\d+) (\d+)$"))
            window_ns = wall1 - wall0
            require(wall0 > 0 and pg_seconds - .025 <= window_ns / 1e9 <= pg_seconds + 1.5,
                    "CPU window duration versus pgbench")
            n, p99, p999 = map(int, unique(text, r"^LATENCY (\d+) (\d+) (\d+)$"))
            require(.08 * tx < n < .12 * tx and 0 < p99 <= p999, "latency sample")
            seq, raw = scheduler(text, tag, digest, seq, seen)
            require(unique(text, r"^DONE(?: (.*))?$") == f"{label} {seq}", "window teardown")
            cpu, outer0, outer1 = snapshots(text, hz, tx, width)
            events = trace_counts(text, phase, tx, outer0, outer1, pg_seconds, window_ns, width)
        except ValueError as error:
            raise ValueError(f"{label}: {error}") from error
        yield dict(replica=replica, row=i, phase=phase, arm=tag, transactions=tx,
                   tps=tps, p99_us=p99, p999_us=p999, window_ns=window_ns, **cpu, **events,
                   **{k + "_tx": v / tx for k, v in raw.items() if k != "event_deltas"},
                   scx_event_deltas=raw.get("event_deltas", "-"))


def fixture(replica, digest):
    rows = [f"PROFILE {replica} 30 100", "KERNEL 7.0.0-lab x86_64",
            "F-BINARY " + digest + "  /arms/base/scx_lertick",
            "COUNTER-BINARY " + "b" * 64 + "  /bin/sched-count",
            "CPU-CONTROLLERS none", "POSSIBLE-CPUS 0-7",
            "Cpus_allowed_list:\t0-3", "PG-CGROUP 0::/pg"]
    order = ["clean F", "clean E", "clean E", "clean F", "clean F", "clean E",
             "clean E", "clean F", "counted E", "counted F", "counted F", "counted E",
             "counted E", "counted F", "counted F", "counted E"]
    if replica == 2:
        order = ["counted F", "counted E", "counted E", "counted F", "counted F",
                 "counted E", "counted E", "counted F", "clean E", "clean F",
                 "clean F", "clean E", "clean E", "clean F", "clean F", "clean E"]
    cpu_ticks = (
        ("cpu", "452 14 140 1889 27 10 12 38 5 1"),
        ("cpu0", "100 10 30 200 7 2 3 5 4 1"),
        ("cpu1", "120 0 40 170 3 1 2 0 1 0"),
        ("cpu2", "90 1 35 190 8 4 5 2 0 0"),
        ("cpu3", "130 3 25 195 0 2 1 1 0 0"),
        ("cpu4", "5 0 3 280 1 0 1 6 0 0"),
        ("cpu5", "4 0 2 279 2 1 0 7 0 0"),
        ("cpu6", "2 0 1 290 0 0 0 8 0 0"),
        ("cpu7", "1 0 4 285 6 0 0 9 0 0"))
    event_names = (
        "SELECT_CPU_FALLBACK", "DISPATCH_LOCAL_DSQ_OFFLINE", "DISPATCH_KEEP_LAST",
        "ENQ_SKIP_EXITING", "ENQ_SKIP_MIGRATION_DISABLED", "REFILL_SLICE_DFL",
        "BYPASS_DURATION", "BYPASS_DISPATCH", "BYPASS_ACTIVATE")
    perf_events = ("sched_waking", "sched_wakeup", "sched_wakeup_new", "sched_switch",
                   "sched_migrate_task", "migrate_same_cpu", "migrate_changed_cpu")
    seq = 40
    for i, item in enumerate(order, 1):
        phase, arm = item.split()
        label = f"{i} {item}"
        rows += [f"MEASURE {label}", f"LOAD-SEQ {seq} {seq + (arm == 'F')}",
                 f"WORKLOAD /bin/sched-count {phase} /tmp/enter-pg pgbench -h /tmp/pg "
                 f"-n -S -s 10 -c 16 -j 4 -T 30 -l --sampling-rate=0.10 "
                 f"--log-prefix=lat-{i} postgres",
                 "WINDOW-WALL 1000000000 31900000000"]
        seq += arm == "F"
        for edge, ctxt, use, user, system in (("BEFORE", 1000, 0, 0, 0),
                                               ("AFTER", 13000, 86400, 64000, 22400)):
            rows += [f"STAT {edge} {k} {v if edge == 'AFTER' else '0 0 0 0 0 0 0 0 0 0'}"
                     for k, v in cpu_ticks]
            rows += [f"STAT {edge} ctxt {ctxt}", f"CG {edge} usage_usec {use}",
                     f"CG {edge} user_usec {user}", f"CG {edge} system_usec {system}"]
            if arm == "F":
                stats = {"stats": {"id": seq, "data": [[int(edge == "AFTER")]] * 72}}
                rows += [f"BPF {edge} {json.dumps(stats)}"]
                rows += [f"EVENT {edge} SCX_EV_{name} 0" for name in event_names]
        if arm == "F":
            rows += ["LIVE-BINARY " + digest + "  /proc/21/exe",
                     "EXIT: unregistered from user space"]
        if phase == "counted":
            rows += ["COUNT-WALL 30800000000", "COUNT-INNER 1100 12900"]
            rows += [f"FILTER migrate_{name}_cpu " + " || ".join(
                f"(orig_cpu == {cpu} && dest_cpu {op} {cpu})" for cpu in range(8))
                for name, op in (("same", "=="), ("changed", "!="))]
            rates = {"sched_migrate_task": 1000, "migrate_same_cpu": 150,
                     "migrate_changed_cpu": 850}
            for c in range(8):
                rates["sched_switch"] = 1200 if c < 4 else 1800
                for event in perf_events:
                    rows.append(f"COUNT {c} {event} {rates.get(event, 900)} "
                                "30798000000 30798000000")
        rows += ["duration: 30 s", "transaction type: <builtin: select only>",
                 "scaling factor: 10", "number of clients: 16", "number of threads: 4",
                 "number of transactions actually processed: 12000",
                 "number of failed transactions: 0 (0.000%)", "tps = 400.000 (test)",
                 "LATENCY 1200 500 1200", f"DONE {label} {seq}"]
    return "\n".join(rows + ["COST-FINISHED", "GUEST-EXIT 0", ""])


def selftest():
    digest = "a" * 64
    for replica in (1, 2):
        rows = list(windows(fixture(replica, digest), replica, digest))
        require(len(rows) == 16 and sum(row["phase"] == "counted" for row in rows) == 8,
                "valid plans")
        t = rows[0]
        factor = 1e6 / (100 * 12000)
        expected = {"system_us_tx": 140 * factor, "busy_us_tx": 628 * factor,
                    "pgmask_system_us_tx": 130 * factor, "steal_us_tx": 38 * factor,
                    "pgmask_steal_us_tx": 8 * factor, "pg_cgroup_system_us_tx": 22400 / 12000,
                    "pg_cgroup_busy_us_tx": 86400 / 12000, "queued_tx": 8 / 12000}
        require(all(abs(t[k] - v) < 1e-9 for k, v in expected.items()),
                "expected per-transaction CPU values")
        counted = rows[8 if replica == 1 else 0]
        require(counted["sched_switch_tx"] == 1 and counted["sched_switch_pgmask_tx"] == .4,
                "guest and PG-mask switch counts")
        require(counted["migrate_changed_cpu_tx"] == 6800 / 12000 and
                counted["migrate_same_cpu_tx"] == 1200 / 12000 and
                counted["migrate_changed_cpu_pgmask_tx"] == 3400 / 12000 and
                counted["migrate_same_cpu_pgmask_tx"] == 600 / 12000 and
                counted["sched_migrate_task_pgmask_tx"] == 4000 / 12000 and
                counted["migration_abs_residual_events"] == 0,
                "migration partition rates")
    serial = fixture(1, digest)
    full = serial.replace("Cpus_allowed_list:\t0-3", "Cpus_allowed_list:\t0-7")
    old_half = serial.replace("POSSIBLE-CPUS 0-7\n", "")
    require(list(windows(old_half, 1, digest)) == list(windows(serial, 1, digest)),
            "legacy half affinity archive")
    all_rows = list(windows(full, 1, digest, 8))
    require(len(all_rows) == 16 and
            all_rows[0]["pgmask_system_us_tx"] == all_rows[0]["system_us_tx"] and
            all_rows[0]["pgmask_steal_us_tx"] == all_rows[0]["steal_us_tx"] and
            all_rows[8]["sched_switch_pgmask_tx"] == 1 and
            all_rows[8]["migrate_changed_cpu_pgmask_tx"] == 6800 / 12000,
            "full affinity CPU and event denominators")
    try:
        list(windows(full.replace("POSSIBLE-CPUS 0-7\n", ""), 1, digest, 8))
    except ValueError as caught:
        require("POSSIBLE-CPUS" in str(caught), str(caught))
    else:
        raise ValueError("missing possible CPU record")
    for log, width in ((full, 4), (serial, 8)):
        try:
            list(windows(log, 1, digest, width))
        except ValueError as caught:
            require("Cpus_allowed_list" in str(caught), str(caught))
        else:
            raise ValueError("matched a different CPU mask")
    for n, want in ((142, 8), (158, -8)):
        edge = serial.replace("COUNT 0 migrate_same_cpu 150", f"COUNT 0 migrate_same_cpu {n}", 1)
        row = list(windows(edge, 1, digest))[8]
        require(row["migration_residual_events"] == want and
                row["migration_abs_residual_events"] == abs(want) and
                row["migration_max_abs_cpu_residual"] == abs(want), "migration residual boundary")
    edits = (
            ("POSSIBLE-CPUS 0-7", "POSSIBLE-CPUS 0-15", "POSSIBLE-CPUS"),
            ("POSSIBLE-CPUS 0-7", "POSSIBLE-CPUS 0-7\nPOSSIBLE-CPUS 0-15", "POSSIBLE-CPUS"),
            ("Cpus_allowed_list:\t0-3", "Cpus_allowed_list:\t0-3\nCpus_allowed_list:\t0-7",
             "Cpus_allowed_list"),
            ("LOAD-SEQ 40 41", "LOAD-SEQ 40 40", "load sequence"),
            ("LIVE-BINARY a", "LIVE-BINARY b", "loaded binary digest"),
            ("--log-prefix=lat-1 postgres", "--log-prefix=lat-2 postgres", "workload argv"),
            ("number of failed transactions: 0", "number of failed transactions: 1", "failed"),
            ("STAT AFTER ctxt 13000", "STAT AFTER ctxt 900", "decreasing proc stat"),
            ("COUNT 0 sched_switch", "COUNT 1 sched_switch", "duplicate COUNT"),
            ("30798000000 30798000000", "30798000000 29998000000", "coverage"),
            ("COUNT 0 sched_switch 1200", "COUNT 0 sched_switch 149", "ctxt brackets"),
            ("COUNT 0 migrate_same_cpu 150", "COUNT 0 migrate_same_cpu 141",
             "migration filters do not reconcile"),
            ("COUNT 0 migrate_same_cpu 150", "COUNT 0 migrate_same_cpu 159",
             "migration filters do not reconcile"),
            ("FILTER migrate_same_cpu (orig_cpu == 0 && dest_cpu == 0)",
             "FILTER migrate_same_cpu (orig_cpu == 0 && dest_cpu != 0)", "migration filter"),
            ("WINDOW-WALL 1000000000 31900000000", "WINDOW-WALL 1000000000 61000000000",
             "CPU window duration"),
            ("EVENT BEFORE SCX_EV_SELECT_CPU_FALLBACK", "EVENT BEFORE SCX_EV_UNKNOWN",
             "kernel event names"),
            ("DONE 1 clean F 41", "DONE 1 clean F 40", "teardown"),
            ("DONE 1 clean F 41", "DONE 1 clean F 40\nDONE 1 clean F 41", "expected one"),
            ("COST-FINISHED\nGUEST-EXIT 0", "COST-FINISHED\nGUEST-EXIT 3", "COST-FINISHED"))
    invalid = [(serial.replace(source, changed, 1), error) for source, changed, error in edits]
    oversized = serial.replace("COUNT-WALL 30800000000", "COUNT-WALL 60000000000")
    oversized = oversized.replace("30798000000 30798000000", "59998000000 59998000000")
    invalid.append((oversized, "counted-window duration"))
    for log, error in invalid:
        try:
            list(windows(log, 1, digest))
        except ValueError as caught:
            require(error in str(caught), f"wrong negative-control failure: {caught}")
        else:
            raise ValueError(f"missed negative control: {error}")
    print(f"schedcost reader selftest passed (64 valid windows, {len(invalid) + 3} invalid logs)")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    elif len(sys.argv) in (4, 5):
        width = int(sys.argv[4]) if len(sys.argv) == 5 else 4
        table = list(windows(Path(sys.argv[1]).read_text(), int(sys.argv[2]), sys.argv[3], width))
        columns = dict.fromkeys(key for row in table for key in row)
        writer = csv.DictWriter(sys.stdout, columns, delimiter="\t", lineterminator="\n",
                                restval="-")
        writer.writeheader()
        writer.writerows(table)
    else:
        sys.exit("usage: read.py SERIAL_LOG REPLICA F_SHA256 [WIDTH] | --selftest")
