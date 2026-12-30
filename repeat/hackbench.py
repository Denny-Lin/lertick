# SPDX-License-Identifier: GPL-2.0
"""Compare fixed message-passing work on independent native runners."""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from run import check, clocked, delta, get, loaded, out, save, sha, snap


def invoke(label, command, groups, loops, measured=False):
    argv = command + ["-g", str(groups), "-l", str(loops)]
    save(label + "-argv", {"argv": argv})
    path = out / (label + ".log")
    with path.open("xb") as output:
        def execute():
            # GNU timeout owns the process group and kills it after its grace period.
            return subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=output,
                                  stderr=subprocess.STDOUT,
                                  env=dict(os.environ, LC_ALL="C"))

        if measured:
            completed, clocks = clocked(execute)
        else:
            completed = execute()
            clocks = {}
    save(label + "-exit", {"returncode": completed.returncode})
    report = path.read_text()
    check(completed.returncode == 0, label, completed.returncode, report)
    lines = [line for line in report.splitlines() if line.strip()]
    check(len(lines) == 3 and lines[0] == (
        f"Running in process mode with {groups} groups using "
        f"40 file descriptors each (== {groups * 40} tasks)"
    ) and lines[1] == f"Each sender will pass {loops} messages of 100 bytes",
          label, "wrong hackbench workload or unexpected diagnostics", report)
    match = re.fullmatch(r"Time: ([0-9]+(?:\.[0-9]+)?)", lines[2])
    check(match is not None and float(match[1]) > 0, label, "timer", report)
    return float(match[1]), report, clocks


check(len(sys.argv) == 3, "expected trial and replica")
trial, repetition = sys.argv[1:]
check(trial == "mapreuse" and repetition in ("1", "2"), "unexpected experiment")
affinity = sorted(os.sched_getaffinity(0))
check(affinity == list(range(4)), "4 vCPU required")
executable = shutil.which("hackbench")
check(executable is not None, "hackbench executable")
executable = str(Path(executable).resolve(strict=True))
save("hackbench", {"path": executable, "sha256": sha(executable), "cpus": affinity})
print("RUNNER-HB", trial, repetition, os.uname().machine, os.uname().release)
orders = ("E A A A B B A B A A B E", "E A A B A A B A B B A E")
for width in (2, 4):
    order = orders[(int(repetition) - 1 + (width == 4)) % len(orders)].split()
    cores = f"0-{width - 1}"
    command = ["timeout", "--kill-after=8s", "110s", "taskset", "-c", cores,
               executable]
    for i, arm in enumerate(order):
        tag = {"E": "E", "A": "base", "B": trial}[arm]
        label = f"hb{width - 1}-{i:02d}-{tag}"
        with loaded(tag, label) as (verify, info):
            invoke(label + "-warm", command, 8, 160)
            info["start"] = verify()
            begin = snap(tag)
            seconds, report, clocks = invoke(label + "-measure", command, 64,
                                              1000, measured=True)
            end = snap(tag)
            info["after"] = verify()
        row = dict(tag=tag, label=label, seconds=seconds, allowed=cores,
                   **clocks, **delta(begin, end))
        save(label, dict(row=row, hackbench=report, begin=begin, end=end, loader=info))
        print("HB-ROW", json.dumps(row, separators=(",", ":")))
check(get("state") == "disabled", "cleanup")
print("HB-FINISHED disabled")
