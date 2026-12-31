# SPDX-License-Identifier: GPL-2.0-only
"""Check the same-binary full-affinity PostgreSQL placement comparison."""
import csv
import json
from pathlib import Path
import re
import sys


ORDER = (
    "E base base base current current base current base base current "
    "base base current base base current base current current base "
    "base base base current current base base current current base E"
).split()
POLICIES = {"base": "learn", "current": "current"}
EVENTS = {"SCX_EV_" + name for name in (
    "SELECT_CPU_FALLBACK", "DISPATCH_LOCAL_DSQ_OFFLINE", "DISPATCH_KEEP_LAST",
    "ENQ_SKIP_EXITING", "ENQ_SKIP_MIGRATION_DISABLED", "REFILL_SLICE_DFL",
    "BYPASS_DURATION", "BYPASS_DISPATCH", "BYPASS_ACTIVATE")}


def require(ok, why):
    if not ok:
        raise ValueError(why)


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


def measurements(text, digest, seconds):
    require(re.fullmatch("[0-9a-f]{64}", digest) and seconds in (6, 30), "build or duration")
    boot, *blocks = re.split(r"^MEASURE ", text, flags=re.M)
    for marker, expected in (
            ("PG-SECONDS", str(seconds)), ("SELECT-COMPARISON", "1"),
            ("POSSIBLE-CPUS", "0-7"), ("OBSERVER-PERIOD", "0")):
        require(unique(boot, rf"^{marker} ([^\n]*)$") == expected, marker)
    require(unique(boot, r"^Cpus_allowed_list:[ \t]*([^\n]*)$") == "0-7", "PG affinity")
    unique(boot, r"^(7\.0\.0-schedorigin x86_64)$")
    hz = int(unique(boot, r"^GUEST-HZ (\d+)$"))
    require(0 < hz <= 10000, "CPU clock tick rate")
    require(len(blocks) == len(ORDER) and
            re.findall(r"^GUEST-EXIT (.+)$", text, re.M) == ["0"], "complete run")
    unique(text, r"^(SHARE-FINISHED\nGUEST-EXIT 0)$")
    maps = set()
    seq = None
    learned_attempts = 0
    for i, (tag, block) in enumerate(zip(ORDER, blocks, strict=True), 1):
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
            require(argv == ["/arms/base/scx_lertick", "--verbose", "--select-cpu", POLICIES[tag]],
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
            require(len(a) == len(b) == 72 and all(
                len(r) == 1 and type(r[0]) is int and 0 <= r[0] < 2**64 for r in [*a, *b]),
                "BPF counter shape")
            delta = [v[0] - u[0] for u, v in zip(a, b, strict=True)]
            require(min(delta) >= 0 and sum(delta[8:16]) > 0, "BPF counter progress")
            attempts, found = sum(delta[56:64]), sum(delta[64:72])
            require(found <= attempts and (tag == "base" or attempts == 0), "idle action count")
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
        yield dict(row=i, arm=tag, transactions=tx, tps=tps, p99_us=p99, p999_us=p999,
                   system_us_tx=ticks[2] * factor, steal_us_tx=ticks[7] * factor,
                   busy_us_tx=sum(ticks[k] for k in (0, 1, 2, 5, 6)) * factor,
                   idle_first=attempts, idle_found=found, kernel_events=changes)
    require(learned_attempts > 0, "no learned idle attempts")


def fixture(digest, learn_attempt=1):
    rows = ["7.0.0-schedorigin x86_64", "PG-SECONDS 6", "SELECT-COMPARISON 1",
            "POSSIBLE-CPUS 0-7", "Cpus_allowed_list:\t0-7", "GUEST-HZ 100", "OBSERVER-PERIOD 0"]
    seq = 0
    for i, tag in enumerate(ORDER, 1):
        rows += [f"MEASURE {i} {tag}", f"LOAD-SEQ {seq} {seq + (tag != 'E')}"]
        if tag != "E":
            seq += 1
            rows += [f"LIVE-SELECT {tag} {POLICIES[tag]} {digest}",
                     "LIVE-ARG /arms/base/scx_lertick", "LIVE-ARG --verbose",
                     "LIVE-ARG --select-cpu", f"LIVE-ARG {POLICIES[tag]}",
                     "EXIT: unregistered from user space"]
            for edge in ("BEFORE", "AFTER"):
                rows += [f"EVENT {edge} {event} 0" for event in sorted(EVENTS)]
            got = [[0]] * 8 + [[7]] * 8 + [[0]] * 40 + [[learn_attempt * (tag == "base")]] * 8 + [[0]] * 8
            rows += [json.dumps({"stats": {"id": seq, "data": data}}) for data in ([[0]] * 72, got)]
        rows += ["cpu  0 0 0 0 0 0 0 0 0 0", "cpu  5 0 2 20 0 0 1 3 0 0",
                 "duration: 6 s", "transaction type: <builtin: select only>",
                 "scaling factor: 10",
                 "number of clients: 16", "number of threads: 4",
                 "number of failed transactions: 0 (0.000%)",
                 "number of transactions actually processed: 24000",
                 "tps = 4000.000 (test)", "LATENCY 2400 20 32", f"DONE {tag}"]
    return "\n".join(rows + ["SHARE-FINISHED", "GUEST-EXIT 0", "[  300.00] reboot: Power down", ""])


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


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    else:
        _, serial, digest, seconds = sys.argv
        rows = list(measurements(Path(serial).read_text(), digest, int(seconds)))
        writer = csv.DictWriter(sys.stdout, rows[0].keys(), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
