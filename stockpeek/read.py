# SPDX-License-Identifier: GPL-2.0-only
"""Bind measured PostgreSQL windows and service boots to the built arms."""
import csv
from pathlib import Path
import re
import sys


ARMS = ("base", "stockcount")
ORDER = "E F F F B B F B F F B F F B F F B F B B F F F F B B F F B B F E"
ORDER = [dict(E="E", F=ARMS[0], B=ARMS[1])[name] for name in ORDER.split()]
HASH = r"[a-f0-9]{64}"
LINK = r"libbpf: extern \(func ksym\) 'scx_bpf_dsq_peek': resolved to vmlinux \[\d+\]"
EVENTS = {"SCX_EV_" + name for name in (
    "SELECT_CPU_FALLBACK", "DISPATCH_LOCAL_DSQ_OFFLINE", "DISPATCH_KEEP_LAST",
    "ENQ_SKIP_EXITING", "ENQ_SKIP_MIGRATION_DISABLED", "REENQ_IMMED", "REENQ_LOCAL_REPEAT",
    "REFILL_SLICE_DFL", "BYPASS_DURATION", "BYPASS_DISPATCH", "BYPASS_ACTIVATE",
    "INSERT_NOT_OWNED", "SUB_BYPASS_DISPATCH")}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def matches(serial, pattern):
    return re.findall(pattern, serial, re.M)


def unique(serial, pattern):
    values = matches(serial, pattern)
    require(len(values) == 1, f"missing or repeated {pattern}")
    return values[0]


def verify_links(serial, arms):
    tags = matches(serial, rf"^STOCK-KFUNC (\w+) {LINK}$")
    require(tags == arms and len(matches(serial, r"^STOCK-KFUNC ")) == len(arms),
            "stock peek not resolved")


def events(serial):
    edges = []
    for direction in ("BEFORE", "AFTER"):
        values = dict(matches(serial, rf"^EVENT {direction} (SCX_EV_\w+) (\d+)$"))
        require(values.keys() == EVENTS and
                len(matches(serial, rf"^EVENT {direction} ")) == len(EVENTS),
                "invalid events")
        edges.append({key: int(value) for key, value in values.items()})
    start, end = edges
    delta = {k: end[k] - value for k, value in start.items()}
    require(all(d >= 0 for d in delta.values()) and
            not any(d for k, d in delta.items() if "BYPASS" in k), "counter decrease or bypass")
    return ",".join(f"{key}={d}" for key, d in sorted(delta.items()) if d) or "-"


def loaded(block, binary, arm, marker):
    actual = matches(block, rf"^{marker} (.+)$")
    args = matches(block, r"^LIVE-ARG (.+)$")
    if arm == "E":
        require(not actual and not args and not matches(block, r"^EVENT |^EXIT:"),
                "EEVDF used a scheduler")
        verify_links(block, [])
        return "-"
    require(actual == [f"{arm} {binary[arm]}"] and
            args == [f"/arms/{arm}/scx_lertick", "--verbose"], "live scheduler identity")
    unique(block, r"^(EXIT: unregistered from user space.*)$")
    verify_links(block, [arm])
    return events(block)


def pg_rows(serial, binary, seconds):
    boot, *blocks = re.split(r"^MEASURE ", serial, flags=re.M)
    require(unique(boot, r"^PG-SECONDS (\d+)$") == str(seconds) and
            unique(boot, r"^Cpus_allowed_list:[ \t]+(\S+)$") == "0-3", "PG scope")
    require(len(blocks) == len(ORDER), "incomplete windows")
    seq = None
    for i, (arm, block) in enumerate(zip(ORDER, blocks, strict=True), 1):
        require(block.startswith(f"{i} {arm}\n") and unique(block, r"^DONE (.+)$") == arm,
                "window order")
        before, after = map(int, unique(block, r"^LOAD-SEQ (\d+) (\d+)$"))
        require((seq is None or before == seq) and after == before + (arm != "E"),
                "scheduler load sequence")
        seq = after
        kernel_events = loaded(block, binary, arm, "LIVE-BINARY")
        for pattern, expected in (
                (r"^duration: (\d+) s$", str(seconds)),
                (r"^transaction type: (.+)$", "<builtin: select only>"),
                (r"^scaling factor: (\d+)$", "10"),
                (r"^number of clients: (\d+)$", "16"),
                (r"^number of threads: (\d+)$", "4"),
                (r"^number of failed transactions: (\d+) ", "0")):
            require(unique(block, pattern) == expected, f"PG argument {pattern}")
        tx = int(unique(block, r"^number of transactions actually processed: (\d+)$"))
        tps = float(unique(block, r"^tps = (\d+\.\d+) "))
        samples, p99, p999 = map(int, unique(block, r"^LATENCY (\d+) (\d+) (\d+)$"))
        require(tx > 0 and tps > 0 and abs(tx / tps - seconds) < 1 and
                .08 * tx < samples < .12 * tx and 0 < p99 <= p999, "PG counts and latency")
        cpu = [list(map(int, line.split())) for line in matches(block, r"^cpu +([0-9 ]+)$")]
        require(len(cpu) == 2 and all(len(v) == 10 for v in cpu), "CPU fields")
        dt = [b - a for a, b in zip(*cpu, strict=True)]
        require(dt[2] > 0 and all(v >= 0 for j, v in enumerate(dt) if j != 4), "CPU delta")
        factor = 1e6 / (tx * 100)  # x86 Linux USER_HZ
        yield dict(row=i, arm=arm, transactions=tx, tps=tps, p99_us=p99, p999_us=p999,
                   busy_us_tx=sum(dt[n] for n in (0, 1, 2, 5, 6)) * factor,
                   system_us_tx=dt[2] * factor, steal_us_tx=dt[7] * factor,
                   kernel_events=kernel_events)


def service_rows(serial, binary):
    _, *blocks = re.split(r"^SERVICE-ARM ", serial, flags=re.M)
    require(len(blocks) == 3, "service arm count")
    seq = None
    for arm, block in zip((*ARMS, "E"), blocks, strict=True):
        require(block.startswith(arm + "\n") and unique(block, r"^DONE (.+)$") == arm,
                "service order")
        before, after = map(int, unique(block, r"^SERVICE-SEQ (\d+) (\d+)$"))
        require((seq is None or before == seq) and after == before + (arm != "E"),
                "service load sequence")
        seq = after
        yield dict(arm=arm, kernel_events=loaded(block, binary, arm, "SERVICE-BINARY"))


def verify(serial, hashes, mode):
    require(unique(serial, r"^(7\.1\.0-stockpeek x86_64)$") and
            matches(serial, r"^GUEST-EXIT (.+)$") == ["0"] and
            serial.count("SHARE-FINISHED\nGUEST-EXIT 0\n") == 1, "guest identity")
    binary = {arm: unique(hashes, rf"^({HASH})  bin/{arm}/scx_lertick$") for arm in ARMS}
    require(len(set(binary.values())) == 2, "identical builds")
    if mode == "service":
        return list(service_rows(serial, binary))
    else:
        seconds = int(mode)
        require(seconds in (6, 30), "unsupported duration")
        return list(pg_rows(serial, binary, seconds))


def fixture(service):
    binary = dict(zip(ARMS, ("a" * 64, "b" * 64), strict=True))
    hashes = "\n".join(f"{sha}  bin/{arm}/scx_lertick" for arm, sha in binary.items())
    head, marker, actions = (("SERVICE-ARM", "SERVICE-BINARY", (*ARMS, "E")) if service
                             else ("MEASURE", "LIVE-BINARY", ORDER))
    serial = ["7.1.0-stockpeek x86_64", "PG-SECONDS 6", "Cpus_allowed_list: 0-3"]
    seq = 40
    for i, arm in enumerate(actions, 1):
        label = arm if service else f"{i} {arm}"
        end = seq + (arm != "E")
        serial += [f"{head} {label}", f"{'SERVICE' if service else 'LOAD'}-SEQ {seq} {end}"]
        seq = end
        if arm != "E":
            serial += [f"{marker} {arm} {binary[arm]}", f"LIVE-ARG /arms/{arm}/scx_lertick",
                       "LIVE-ARG --verbose",
                       f"STOCK-KFUNC {arm} libbpf: extern (func ksym) 'scx_bpf_dsq_peek': "
                       "resolved to vmlinux [42]", "EXIT: unregistered from user space"]
            serial += [f"EVENT {edge} {key} 0" for edge in ("BEFORE", "AFTER")
                       for key in sorted(EVENTS)]
        if not service:
            serial += ["duration: 6 s", "transaction type: <builtin: select only>",
                       "scaling factor: 10", "number of clients: 16", "number of threads: 4",
                       "number of transactions actually processed: 6000",
                       "number of failed transactions: 0 (0.000%)", "tps = 1000.000 (test)",
                       "LATENCY 600 200 350", "cpu  10 0 20 30 40 50 60 70 80 90",
                       "cpu  20 0 50 60 35 75 80 80 80 90"]
        serial += [f"DONE {arm}"]
    return "\n".join([*serial, "SHARE-FINISHED", "GUEST-EXIT 0", ""]), hashes


def selftest():
    for service in (False, True):
        mode = "service" if service else "6"
        serial, hashes = fixture(service)
        rows = verify(serial, hashes, mode)
        require([r["arm"] for r in rows] == (list((*ARMS, "E")) if service else ORDER),
                "valid fixture order")
        if not service:
            require(abs(rows[0]["busy_us_tx"] - 85 * 1e6 / 600000) < 1e-9 and
                    abs(rows[0]["system_us_tx"] - 50) < 1e-9 and
                    abs(rows[0]["steal_us_tx"] - 1e6 / 60000) < 1e-9, "CPU fixture")
        marker = "SERVICE-BINARY" if service else "LIVE-BINARY"
        tests = [
            (f"{marker} base " + "a" * 64, f"{marker} base " + "b" * 64, "live scheduler"),
            ("LIVE-ARG --verbose", "LIVE-ARG --select-cpu=idle", "live scheduler"),
            ("EVENT AFTER SCX_EV_BYPASS_DISPATCH 0\n", "", "invalid events"),
            ("EVENT AFTER SCX_EV_SUB_BYPASS_DISPATCH 0",
             "EVENT AFTER SCX_EV_SUB_BYPASS_DISPATCH 1", "decrease or bypass"),
            ("resolved to vmlinux [42]", "not found", "stock peek not resolved"),
        ]
        if not service:
            tests += [("MEASURE 4 base", "MEASURE 4 stockcount", "window order"),
                      ("duration: 6 s", "duration: 5 s", "PG argument"),
                      ("cpu  20 0 50", "cpu  9 0 50", "CPU delta")]
        for old, new, reason in tests:
            case = serial.replace(old, new, 1)
            require(case != serial, "unchanged reader control")
            try:
                verify(case, hashes, mode)
            except ValueError as error:
                require(reason in str(error), str(error))
            else:
                raise ValueError(f"missed reader control: {reason}")
    print("stock peek reader controls passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    else:
        _, serial, hashes, mode = sys.argv
        rows = verify(Path(serial).read_text(), Path(hashes).read_text(), mode)
        writer = csv.DictWriter(sys.stdout, list(rows[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
