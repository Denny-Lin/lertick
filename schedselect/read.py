# SPDX-License-Identifier: GPL-2.0-only
"""Check the same-binary full-affinity PostgreSQL placement comparison."""
import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path
import re
import sys


ORDER = (
    "E base base base current current base current base base current "
    "base base current base base current base current current base "
    "base base base current current base base current current base E"
).split()
POLICIES = {"base": "learn", "current": "current", "idle": "idle"}
EVENTS = {"SCX_EV_" + name for name in (
    "SELECT_CPU_FALLBACK", "DISPATCH_LOCAL_DSQ_OFFLINE", "DISPATCH_KEEP_LAST",
    "ENQ_SKIP_EXITING", "ENQ_SKIP_MIGRATION_DISABLED", "REFILL_SLICE_DFL",
    "BYPASS_DURATION", "BYPASS_DISPATCH", "BYPASS_ACTIVATE")}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def native_order(replica):
    require(replica in (1, 2), "native replica")
    pairs = [("E",)]
    for round_no in range(6):
        if round_no % 2 == 0:
            pairs.append(("base", "base"))
        order = (("base", "current"), ("idle", "base"))
        if (round_no + replica) % 2 == 0:
            order = tuple(pair[::-1] for pair in order[::-1])
        pairs.extend(order)
    return [arm for pair in [*pairs, ("E",)] for arm in pair]


def unique(text, pattern):
    matches = re.findall(pattern, text, re.M)
    require(len(matches) == 1, f"expected one {pattern}")
    return matches[0]


def events(block):
    raw = []
    for edge in ("BEFORE", "AFTER"):
        matches = re.findall(rf"^EVENT {edge} (\w+) (\d+)$", block, re.M)
        values = dict(matches)
        require(len(re.findall(rf"^EVENT {edge} ", block, re.M)) == len(matches) ==
                len(EVENTS) and values.keys() == EVENTS, "kernel event counters")
        raw.append(values)
    delta = {k: int(raw[1][k]) - int(raw[0][k]) for k in EVENTS}
    require(min(delta.values()) >= 0, "kernel event decreased")
    require(not any(v for k, v in delta.items() if k.startswith("SCX_EV_BYPASS_")),
            "scheduler bypass in measured window")
    return ",".join(f"{k}={v}" for k, v in sorted(delta.items()) if v) or "-"


def offered_rate(boot):
    unique(boot, r"^(PG-VERSION pgbench \(PostgreSQL\) 18\.[^\n]+)$")
    before, after = map(int, unique(boot, r"^RATE-CAL-SEQ (\d+) (\d+)$"))
    require(before == after, "scheduler changed during calibration")
    require(unique(boot, r"^RATE-CAL-WORKLOAD ([^\n]+)$") ==
            "-n -S -s 10 -c 16 -j 4 -T 12 --exit-on-abort", "calibration argv")
    raw = "\n".join(re.findall(r"^RATE-CAL ([^\n]*)$", boot, re.M))
    require(not re.search(r"^(rate limit schedule lag|number of transactions skipped):", raw, re.M),
            "throttled calibration")
    for name, expected in (("duration", "12 s"), ("transaction type", "<builtin: select only>"),
                           ("scaling factor", "10"), ("number of clients", "16"),
                           ("number of threads", "4")):
        require(unique(raw, rf"^{name}: ([^\n]+)$") == expected, f"calibration {name}")
    require(unique(raw, r"^number of failed transactions: (\d+) ") == "0",
            "failed calibration transactions")
    tx = int(unique(raw, r"^number of transactions actually processed: (\d+)$"))
    tps = Decimal(unique(raw, r"^tps = (\d+\.\d+) "))
    require(tx > 0 and tps > 0 and abs(tx / tps - 12) < 1, "calibration TPS")
    target = int(unique(boot, r"^PG-OFFERED (\d+)$"))
    require(target >= 1000 and target == int(tps * 35 // 100000) * 1000, "offered rate")
    return target, after


def rate_values(block, row, target, tps, tx, p99, p999, sample):
    command = (f"-n -S -s 10 -c 16 -j 4 -T 30 -l --sampling-rate=0.10 "
               f"--log-prefix=lat-{row} -R {target} --exit-on-abort")
    require(unique(block, r"^PG-WORKLOAD ([^\n]+)$") == command, "offered argv")
    require(not re.search(r"^number of transactions skipped:", block, re.M),
            "unexpected skipped transaction report")
    require(.98 * target <= tps <= 1.02 * target and
            98 * target * 30 <= 100 * tx <= 102 * target * 30, "offered TPS outside range")
    avg, max_ms = map(float, unique(
        block, r"^rate limit schedule lag: avg ([\d.]+) \(max ([\d.]+)\) ms$"))
    n, lag99, lag999 = map(int, unique(block, r"^RATE-LAG (\d+) (\d+) (\d+)$"))
    require(n == sample and 0 <= lag99 <= min(p99, lag999) and
            lag999 <= p999 and avg <= max_ms and lag999 <= max_ms * 1000 + 1,
            "schedule lag sample")
    return dict(offered_tps=target, lag_p99_us=lag99, lag_p999_us=lag999,
                mean_lag_ms=avg, max_lag_ms=max_ms)


def measurements(text, digest, seconds, offered=False, native=0):
    require(re.fullmatch("[0-9a-f]{64}", digest) and seconds in (6, 30), "build or duration")
    boot, *blocks = re.split(r"^MEASURE ", text, flags=re.M)
    order = native_order(native) if native else ORDER
    cpus = 4 if native else 8
    if native:
        require(offered and unique(boot, r"^PG-NATIVE (\d+)$") == str(native),
                "native replicate protocol")
        exe = unique(boot, r"^PG-NATIVE-EXE (/[^\s]+/bin/base/scx_lertick)$")
        unique(boot, r"^HOST-KERNEL (\S+ (?:x86_64|aarch64))$")
        require(re.findall(r"^BPF-STATS (\d+)$", text, re.M) == ["0", "0"],
                "unexpected BPF runtime accounting")
    else:
        exe = "/arms/base/scx_lertick"
        unique(boot, r"^(7\.0\.0-schedorigin x86_64)$")
        require(not re.search(r"^PG-NATIVE", boot, re.M), "wrong native protocol")
    for marker, expected in (
            ("PG-SECONDS", str(seconds)), ("SELECT-COMPARISON", "1"),
            ("POSSIBLE-CPUS", f"0-{cpus-1}"), ("OBSERVER-PERIOD", "0")):
        require(unique(boot, rf"^{marker} ([^\n]*)$") == expected, marker)
    require(unique(boot, r"^Cpus_allowed_list:[ \t]*([^\n]*)$") == f"0-{cpus-1}",
            "PG affinity")
    hz = int(unique(boot, r"^GUEST-HZ (\d+)$"))
    require(0 < hz <= 10000, "CPU clock tick rate")
    finish, exit_marker = ("NATIVE-FINISHED", "NATIVE-EXIT") if native else (
        "SHARE-FINISHED", "GUEST-EXIT")
    require(len(blocks) == len(order) and
            re.findall(rf"^{exit_marker} (.+)$", text, re.M) == ["0"], "complete run")
    unique(text, rf"^({finish}\n{exit_marker} 0)$")
    maps = set()
    seq = None
    target = None
    if offered:
        require(seconds == 30, "offered duration")
        target, seq = offered_rate(boot)
    else:
        require(not re.search(r"^(PG-OFFERED|PG-WORKLOAD|RATE-LAG) ", text, re.M),
                "unexpected offered data")
    learned_attempts = 0
    for i, (tag, block) in enumerate(zip(order, blocks, strict=True), 1):
        require(block.startswith(f"{i} {tag}\n") and unique(block, r"^DONE (.+)$") == tag,
                "window order or cleanup")
        start, end = map(int, unique(block, r"^LOAD-SEQ (\d+) (\d+)$"))
        require((seq is None or start == seq) and end == start + (tag != "E"), "loader sequence")
        seq = end
        modes = re.findall(r"^LIVE-SELECT (.+)$", block, re.M)
        argv = re.findall(r"^LIVE-ARG (.+)$", block, re.M)
        snapshots = re.findall(r"^(\{[^\n]+\})$", block, re.M)
        attempts = found = None
        changes = "-"
        if tag == "E":
            require(not modes and not argv and not snapshots and
                    not re.search(r"^EVENT |^EXIT:", block, re.M),
                    "unexpected EEVDF loader evidence")
        else:
            require(modes == [f"{tag} {POLICIES[tag]} {digest}"], "live mode or binary")
            require(argv == [exe, "--verbose", "--select-cpu", POLICIES[tag]],
                    "live argv")
            changes = events(block)
            unique(block, r"^(EXIT: unregistered from user space.*)$")
            require(len(snapshots) == 2, "expected two BPF maps")
            before, after = [json.loads(s)["stats"] for s in snapshots]
            ident = before["id"]
            require(type(ident) is int and ident > 0 and after["id"] == ident and ident not in maps,
                    "BPF map identity")
            maps.add(ident)
            a, b = before["data"], after["data"]
            require(len(a) == len(b) == 9 * cpus and all(
                len(r) == 1 and type(r[0]) is int and 0 <= r[0] < 2**64 for r in [*a, *b]),
                "BPF counter shape")
            delta = [v[0] - u[0] for u, v in zip(a, b, strict=True)]
            require(min(delta) >= 0 and sum(delta[cpus:2 * cpus]) > 0, "BPF counter progress")
            attempts, found = sum(delta[7 * cpus:8 * cpus]), sum(delta[8 * cpus:9 * cpus])
            require(found <= attempts and (tag != "current" or attempts == 0) and
                    (tag != "idle" or attempts > 0), "idle action count")
            if tag == "base":
                learned_attempts += attempts

        for pattern, expected in (
                (r"^duration: (\d+) s$", str(seconds)),
                (r"^transaction type: (.+)$", "<builtin: select only>"),
                (r"^scaling factor: (\d+)$", "10"),
                (r"^number of clients: (\d+)$", "16"),
                (r"^number of threads: (\d+)$", "4"),
                (r"^number of failed transactions: (\d+) \(", "0")):
            require(unique(block, pattern) == expected, f"unexpected {pattern}")
        tx = int(unique(block, r"^number of transactions actually processed: (\d+)$"))
        tps = float(unique(block, r"^tps = (\d+\.\d+) "))
        sample, p99, p999 = map(int, unique(block, r"^LATENCY (\d+) (\d+) (\d+)$"))
        require(tx > 0 and tps > 0 and abs(tx / tps - seconds) < 1 and
                .08 * tx < sample < .12 * tx and 0 < p99 <= p999, "PG denominators or latency")
        cpu = [[int(n) for n in row.split()] for row in re.findall(r"^cpu +([0-9 ]+)$", block, re.M)]
        require(len(cpu) == 2 and all(len(r) == 10 for r in cpu), "guest CPU snapshots")
        ticks = [z - a for a, z in zip(*cpu, strict=True)]
        require(all(v >= 0 or i == 4 for i, v in enumerate(ticks)), "guest CPU decrease")
        require(ticks[2] > 0, "empty system CPU accounting")
        factor = 1e6 / (hz * tx)
        result = dict(row=i, arm=tag, transactions=tx, tps=tps, p99_us=p99, p999_us=p999,
                      system_us_tx=ticks[2] * factor, steal_us_tx=ticks[7] * factor,
                      busy_us_tx=sum(ticks[k] for k in (0, 1, 2, 5, 6)) * factor,
                      idle_first=attempts, idle_found=found, kernel_events=changes)
        if target is not None:
            result.update(rate_values(block, i, target, tps, tx, p99, p999, sample))
        if native:
            wall = int(unique(block, r"^PG-WALL-NS (\d+)$")) / 1e9
            require(30 <= wall <= 35 and 0 <= wall - tx / tps <= 5,
                    "native monotonic PG duration")
            result["wall_s"] = wall
        yield result
    require(learned_attempts > 0, "no learned idle attempts")


def fixture(digest, learn_attempt=1, offered=False, native=0):
    seconds, tps = (30, 14000) if offered else (6, 4000)
    tx = seconds * tps
    rows = ["7.0.0-schedorigin x86_64", f"PG-SECONDS {seconds}", "SELECT-COMPARISON 1",
            "POSSIBLE-CPUS 0-7", "Cpus_allowed_list:\t0-7", "GUEST-HZ 100", "OBSERVER-PERIOD 0"]
    if offered:
        rows += ["PG-VERSION pgbench (PostgreSQL) 18.7", "RATE-CAL-SEQ 0 0",
                 "RATE-CAL-WORKLOAD -n -S -s 10 -c 16 -j 4 -T 12 --exit-on-abort",
                 "RATE-CAL duration: 12 s", "RATE-CAL transaction type: <builtin: select only>",
                 "RATE-CAL scaling factor: 10", "RATE-CAL number of clients: 16",
                 "RATE-CAL number of threads: 4",
                 "RATE-CAL number of failed transactions: 0 (0.000%)",
                 "RATE-CAL number of transactions actually processed: 480000",
                 "RATE-CAL tps = 40000.000 (test)", "PG-OFFERED 14000"]
    if native:
        # Keep the fixture order independent of the producer.
        blue = "base base base current idle base base idle current base ".split()
        red = "base base base idle current base base current idle base ".split()
        first = blue if native == 1 else red
        order = ["E", *(first * 3), "E"]
        rows[0] = "HOST-KERNEL 7.0-fixture aarch64"
        rows[3:5] = ["POSSIBLE-CPUS 0-3", "Cpus_allowed_list:\t0-3"]
        rows += [f"PG-NATIVE {native}", "PG-NATIVE-EXE /test/bin/base/scx_lertick", "BPF-STATS 0"]
    else:
        order = ORDER
    seq = 0
    cpus = 4 if native else 8
    for i, tag in enumerate(order, 1):
        rows += [f"MEASURE {i} {tag}", f"LOAD-SEQ {seq} {seq + (tag != 'E')}"]
        if tag != "E":
            seq += 1
            prefix = "/test/bin" if native else "/arms"
            rows += [f"LIVE-SELECT {tag} {POLICIES[tag]} {digest}",
                     f"LIVE-ARG {prefix}/base/scx_lertick", "LIVE-ARG --verbose",
                     "LIVE-ARG --select-cpu", f"LIVE-ARG {POLICIES[tag]}",
                     "EXIT: unregistered from user space"]
            for edge in ("BEFORE", "AFTER"):
                rows += [f"EVENT {edge} {event} 0" for event in sorted(EVENTS)]
            attempts = learn_attempt if tag == "base" else 2 * (tag == "idle")
            got = [value for word in (0, 7, 0, 0, 0, 0, 0, attempts, 0)
                   for value in [[word]] * cpus]
            rows += [json.dumps({"stats": {"id": seq, "data": data}})
                     for data in ([[0]] * (9 * cpus), got)]
        rows += ["cpu  0 0 0 0 0 0 0 0 0 0", "cpu  5 0 2 20 0 0 1 3 0 0",
                 f"duration: {seconds} s", "transaction type: <builtin: select only>",
                 "scaling factor: 10",
                 "number of clients: 16", "number of threads: 4",
                 "number of failed transactions: 0 (0.000%)",
                 f"number of transactions actually processed: {tx}",
                 f"tps = {tps}.000 (test)", f"LATENCY {tx // 10} 20 32"]
        if offered:
            rows += [f"PG-WORKLOAD -n -S -s 10 -c 16 -j 4 -T 30 -l --sampling-rate=0.10 "
                     f"--log-prefix=lat-{i} -R {tps} --exit-on-abort", f"RATE-LAG {tx // 10} 10 15",
                     "rate limit schedule lag: avg 0.004 (max 0.018) ms"]
        if native:
            rows.append("PG-WALL-NS 30100000000")
        rows.append(f"DONE {tag}")
    end = ["BPF-STATS 0", "NATIVE-FINISHED", "NATIVE-EXIT 0"] if native else [
        "SHARE-FINISHED", "GUEST-EXIT 0", "[  300.00] reboot: Power down"]
    return "\n".join(rows + end + [""])


def selftest():
    digest = "a" * 64
    log = fixture(digest)
    rows = list(measurements(log, digest, 6))
    require(len(rows) == 32 and rows[1]["idle_first"] == 8 and rows[4]["idle_first"] == 0 and
            abs(rows[1]["busy_us_tx"] - 80000 / 24000) < 1e-12, "comparison fixture")
    benign = log.replace("EVENT AFTER SCX_EV_SELECT_CPU_FALLBACK 0",
                         "EVENT AFTER SCX_EV_SELECT_CPU_FALLBACK 2", 1)
    require(list(measurements(benign, digest, 6))[1]["kernel_events"] ==
            "SCX_EV_SELECT_CPU_FALLBACK=2", "selector fallback evidence")
    for old, new, reason in (
            ("OBSERVER-PERIOD 0", "OBSERVER-PERIOD 127", "OBSERVER-PERIOD"),
            ("POSSIBLE-CPUS 0-7", "POSSIBLE-CPUS 0-11", "POSSIBLE-CPUS"),
            ("Cpus_allowed_list:\t0-7", "Cpus_allowed_list:\t0-3", "PG affinity"),
            ("LIVE-SELECT current current", "LIVE-SELECT current learn", "live mode"),
            ("LIVE-SELECT base learn " + digest, "LIVE-SELECT base learn " + "b" * 64, "live mode"),
            ("LIVE-ARG --select-cpu", "LIVE-ARG --select", "live argv"),
            ("LOAD-SEQ 0 1", "LOAD-SEQ 0 2", "loader sequence"),
            ("EVENT AFTER SCX_EV_BYPASS_DISPATCH 0", "EVENT AFTER SCX_EV_BYPASS_DISPATCH 1",
             "bypass in measured window"),
            ("scaling factor: 10", "scaling factor: 11", "scaling factor"),
            ("cpu  5 0 2 20 0 0 1 3 0 0", "cpu  5 0 0 20 0 0 1 3 0 0", "empty system")):
        try:
            list(measurements(log.replace(old, new, 1), digest, 6))
        except ValueError as error:
            require(reason in str(error), str(error))
        else:
            raise ValueError(f"missed selection control: {reason}")
    try:
        list(measurements(fixture(digest, learn_attempt=0), digest, 6))
    except ValueError as error:
        require("no learned idle attempts" in str(error), str(error))
    else:
        raise ValueError("missed inactive learner control")
    print("same-binary wake selection reader controls passed")

    log = fixture(digest, offered=True)
    rows = list(measurements(log, digest, 30, True))
    require(len(rows) == 32 and rows[0]["offered_tps"] == 14000 and
            rows[0]["lag_p99_us"] == 10 and rows[0]["lag_p999_us"] == 15,
            "offered comparison fixture")
    zero = log.replace("RATE-LAG 42000 10 15", "RATE-LAG 42000 0 0", 1)
    require(list(measurements(zero, digest, 30, True))[0]["lag_p99_us"] == 0, "zero lag")
    for old, new, reason in (
            ("PG-OFFERED 14000", "PG-OFFERED 13000", "offered rate"),
            ("RATE-CAL-SEQ 0 0", "RATE-CAL-SEQ 0 1", "scheduler changed during calibration"),
            ("-T 12 --exit-on-abort", "-T 12 --exit-on-abort -R 40000", "calibration argv"),
            ("RATE-CAL tps = 40000.000 (test)", "RATE-CAL tps = 40000.000 (test)\n"
             "RATE-CAL rate limit schedule lag: avg 0.000 (max 0.000) ms", "throttled calibration"),
            ("RATE-CAL duration: 12 s", "RATE-CAL duration: 6 s", "calibration duration"),
            ("RATE-CAL tps = 40000.000", "RATE-CAL tps = 15000.000", "calibration TPS"),
            ("-R 14000 --exit-on-abort", "-R 13000 --exit-on-abort", "offered argv"),
            ("-R 14000 --exit-on-abort", "--exit-on-abort", "offered argv"),
            ("tps = 14000.000", "tps = 13700.000", "offered TPS outside range"),
            ("tps = 14000.000", "tps = 14300.000", "offered TPS outside range"),
            ("actually processed: 420000", "actually processed: 430000", "offered TPS outside range"),
            ("number of transactions actually processed: 420000\ntps = 14000.000",
             "number of transactions actually processed: 420000\n"
             "number of transactions skipped: 1 (0.001%)\ntps = 14000.000",
             "unexpected skipped transaction report"),
            ("RATE-LAG 42000 10 15", "RATE-LAG 42000 25 35", "schedule lag sample"),
            ("RATE-LAG 42000 10 15", "RATE-LAG 41999 10 15", "schedule lag sample")):
        require(old in log, f"missing offered mutation anchor {old}")
        try:
            list(measurements(log.replace(old, new, 1), digest, 30, True))
        except ValueError as error:
            require(reason in str(error), str(error))
        else:
            raise ValueError(f"missed offered control: {reason}")
    print("offered wake selection reader controls passed")

    for rep in (1, 2):
        log = fixture(digest, offered=True, native=rep)
        rows = list(measurements(log, digest, 30, True, rep))
        require(len(rows) == 32 and
                sum(r["arm"] == "idle" and r["idle_first"] == 8 for r in rows) == 6 and
                sum(r["arm"] == "current" and r["idle_first"] == 0 for r in rows) == 6,
                "native mode fixture")
        require(rows[3]["arm"] == "base" and rows[4]["arm"] ==
                ("current" if rep == 1 else "idle"), "native reverse order")
    for old, new, reason in (
            ("PG-NATIVE 2", "PG-NATIVE 1", "native replicate protocol"),
            ("POSSIBLE-CPUS 0-3", "POSSIBLE-CPUS 0-7", "POSSIBLE-CPUS"),
            ("BPF-STATS 0", "BPF-STATS 1", "runtime accounting"),
            ("LIVE-ARG /test/bin/base/scx_lertick", "LIVE-ARG /test/other", "live argv"),
            ("LIVE-ARG idle", "LIVE-ARG current", "live argv"),
            ("PG-WALL-NS 30100000000", "PG-WALL-NS 28000000000", "monotonic PG duration"),
            ("NATIVE-EXIT 0", "NATIVE-EXIT 1", "complete run")):
        require(old in log, f"missing native mutation anchor {old}")
        try:
            list(measurements(log.replace(old, new, 1), digest, 30, True, 2))
        except ValueError as error:
            require(reason in str(error), str(error))
        else:
            raise ValueError(f"missed native control: {reason}")
    print("native offered wake selection reader controls passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    else:
        cli = argparse.ArgumentParser()
        cli.add_argument("serial", type=Path)
        cli.add_argument("digest")
        cli.add_argument("seconds", type=int)
        cli.add_argument("--offered", action="store_true")
        cli.add_argument("--native", type=int, choices=(1, 2), default=0)
        args = cli.parse_args()
        rows = list(measurements(args.serial.read_text(), args.digest, args.seconds,
                                 args.offered, args.native))
        writer = csv.DictWriter(sys.stdout, rows[0].keys(), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
