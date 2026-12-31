# SPDX-License-Identifier: GPL-2.0-only
"""Run the offered PostgreSQL comparison directly on a hosted Linux runner."""
import gzip
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time

from read import POLICIES, native_order, offered_rate, unique
from run import check, get, identity, loaded, out, postgres, run, sha, snap


COMMON = ("-n", "-S", "-s", "10", "-c", "16", "-j", "4")
ACCOUNTING = Path("/proc/sys/kernel/bpf_stats_enabled")
SAMPLES = Path("schedselect/rate-samples.awk").resolve()


def runtime_accounting():
    value = ACCOUNTING.read_text().strip()
    check(value == "0", "BPF runtime accounting is enabled")
    print("BPF-STATS", value)


def calibration(bench):
    sequence = int(get("enable_seq"))
    identity(None, sequence, None)
    argv = (*COMMON, "-T", "12", "--exit-on-abort")
    data = bench(*argv)
    identity(None, sequence, None)
    tps = Decimal(unique(data, r"^tps = (\d+\.\d+) "))
    target = int(tps * 35 // 100000) * 1000
    record = "\n".join([
        "PG-VERSION " + bench("--version").strip(),
        f"RATE-CAL-SEQ {sequence} {get('enable_seq')}",
        "RATE-CAL-WORKLOAD " + " ".join(argv),
        *("RATE-CAL " + line for line in data.splitlines()),
        f"PG-OFFERED {target}",
    ])
    check(offered_rate(record) == (target, sequence), "rate calibration")
    print(record)
    return target


def cpu_row():
    line = Path("/proc/stat").read_text().splitlines()[0]
    check(line.startswith("cpu "), "aggregate CPU accounting")
    return line


def samples(root, label):
    parts = sorted(root.glob(label + ".*"))
    check(len(parts) == 4 and all(part.stat().st_size for part in parts),
          "missing or empty pgbench sample file", label)
    stem = parts[0].name
    check(re.fullmatch(rf"{re.escape(label)}\.\d+", stem) and
          [p.name for p in parts] == [stem, *(f"{stem}.{i}" for i in (1, 2, 3))],
          "pgbench sample file identity", label)
    lags = root / (label + "-lags")
    with gzip.open(out / (label + ".samples.gz"), "xb") as archive:
        for part in parts:
            with part.open("rb") as raw:
                shutil.copyfileobj(raw, archive)
    timing = run(["awk", "-v", f"lag_output={lags}", "-f", str(SAMPLES), *parts])
    durations = sorted(map(int, timing.splitlines()))
    delay = sorted(map(int, lags.read_text().splitlines()))
    check(len(durations) == len(delay) and durations, "sample count", label)
    n = len(durations)
    p99, p999 = n - n // 100 - 1, n - n // 1000 - 1
    print("LATENCY", n, durations[p99], durations[p999])
    print("RATE-LAG", n, delay[p99], delay[p999])
    lags.unlink()
    for part in parts:
        part.unlink()


def window(bench, root, index, tag, target, digest):
    print("MEASURE", index, tag)
    seq = int(get("enable_seq"))
    choice = () if tag == "E" else ("--verbose", "--select-cpu", POLICIES[tag])
    loader = "E" if tag == "E" else "base"
    label = f"lat-{index}"
    warmup = (*COMMON, "-T", "2", "-R", str(target), "--exit-on-abort")
    argv = (*COMMON, "-T", "30", "-l", "--sampling-rate=0.10",
            f"--log-prefix={label}", "-R", str(target), "--exit-on-abort")
    with loaded(loader, label, choice) as (verify, info):
        check(info["seq"] == seq + (tag != "E"), "initial loader sequence")
        if tag != "E":
            check(info["sha"] == digest, "loaded F binary differs")
        warm = bench(*warmup)
        check(unique(warm, r"^number of failed transactions: (\d+) ") == "0",
              "failed warmup transactions")
        events_before = verify()
        stats_before = snap(loader)
        before = cpu_row()
        start = time.monotonic_ns()
        data = bench(*argv)
        wall = time.monotonic_ns() - start
        after = cpu_row()
        stats_after = snap(loader)
        events_after = verify()
    print("LOAD-SEQ", seq, get("enable_seq"))
    if tag != "E":
        print("LIVE-SELECT", tag, POLICIES[tag], digest)
        for arg in info["argv"]:
            print("LIVE-ARG", arg)
        for edge, values, stats in (("BEFORE", events_before, stats_before),
                                    ("AFTER", events_after, stats_after)):
            for line in values.splitlines():
                print("EVENT", edge, *line.split())
            print(json.dumps(stats, separators=(",", ":")))
        print(unique((out / (label + ".loader")).read_text(),
                     r"^(EXIT: unregistered from user space.*)$"))
    print(before)
    print(after)
    print("PG-WALL-NS", wall)
    print("PG-WORKLOAD", *argv)
    print(data.rstrip())
    samples(root, label)
    print("DONE", tag)


def main(replica, digest):
    order = native_order(replica)
    exe = Path("bin/base/scx_lertick").resolve()
    check(sha(exe) == digest, "F binary before experiment")
    check(os.sched_getaffinity(0) == set(range(4)), "runner affinity")
    syscpu = Path("/sys/devices/system/cpu")
    for name in ("possible", "online"):
        check((syscpu / name).read_text().strip() == "0-3", name)
    print("HOST-KERNEL", os.uname().release, os.uname().machine)
    print("PG-NATIVE", replica)
    print("PG-NATIVE-EXE", exe)
    print("PG-SECONDS 30\nSELECT-COMPARISON 1\nPOSSIBLE-CPUS 0-3")
    print("Cpus_allowed_list:\t0-3")  # postgres() also verifies the server affinity.
    print("GUEST-HZ", os.sysconf("SC_CLK_TCK"))
    print("OBSERVER-PERIOD 0")
    runtime_accounting()
    with postgres("0-3") as (bench, root, _):
        target = calibration(bench)
        for index, tag in enumerate(order, 1):
            window(bench, root, index, tag, target, digest)
    runtime_accounting()
    check(get("state") == "disabled" and sha(exe) == digest, "final state or F binary")
    print("NATIVE-FINISHED\nNATIVE-EXIT 0")


if __name__ == "__main__":
    check(len(sys.argv) == 3, "expected native replica and SHA-256")
    main(int(sys.argv[1]), sys.argv[2])
