# SPDX-License-Identifier: GPL-2.0-only
"""Give both QEMU boots the same paused setup before choosing host affinity."""
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time


def require(ok, message):
    if not ok:
        raise ValueError(message)


def threads(records):
    out = {}
    for row in records:
        cpu, tid = (row[k] for k in ("cpu-index", "thread-id"))
        require(type(cpu) is int and cpu in range(8) and cpu not in out,
                "unexpected vCPU index")
        require(type(tid) is int and tid > 1 and tid not in out.values(),
                "unexpected vCPU thread id")
        out[cpu] = tid
    require(out.keys() == set(range(8)), "incomplete vCPU inventory")
    return out


def target_masks(mode, allowed):
    require(mode in ("free", "pinned") and len(allowed) == 4, "host topology")
    sequence = sorted(allowed)
    return {i: {sequence[i % 4]} if mode == "pinned" else set(allowed) for i in range(8)}


def request(pipe, command):
    pipe.write((json.dumps({"execute": command, "id": command}) + "\n").encode())
    pipe.flush()
    for line in pipe:
        message = json.loads(line)
        if "event" in message:
            continue
        require(message.get("id") == command and "return" in message, f"QMP rejected {command}")
        return message["return"]
    raise ValueError(f"QMP closed during {command}")


def continue_vm(proc, qmp, mode, report):
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(10)
        expires = time.monotonic() + 20
        while True:
            try:
                conn.connect(qmp)
                break
            except (FileNotFoundError, ConnectionRefusedError):
                require(proc.poll() is None and time.monotonic() < expires, "QMP did not start")
                time.sleep(.1)
        with conn.makefile("rwb") as pipe:
            require("QMP" in json.loads(pipe.readline()), "invalid QMP greeting")
            request(pipe, "qmp_capabilities")
            require(not request(pipe, "query-status")["running"], "guest not paused")
            allowed = os.sched_getaffinity(0)
            masks = target_masks(mode, allowed)
            tids = threads(request(pipe, "query-cpus-fast"))
            records = []
            for cpu, tid in sorted(tids.items()):
                status = Path(f"/proc/{proc.pid}/task/{tid}/status").read_text().splitlines()
                owner = [line.split()[-1] for line in status if line.startswith("Tgid:")]
                require(owner == [str(proc.pid)], "unexpected QEMU vCPU thread owner")
                before = os.sched_getaffinity(tid)
                require(before == allowed, "unexpected vCPU initial affinity")
                if mode == "pinned":
                    os.sched_setaffinity(tid, masks[cpu])
                actual = os.sched_getaffinity(tid)
                require(actual == masks[cpu], "could not verify vCPU host affinity")
                records.append({"vcpu": cpu, "tid": tid, "before": sorted(before),
                                "effective": sorted(actual)})
            Path(report).write_text(json.dumps({"mode": mode, "qemu_pid": proc.pid,
                                               "host": sorted(allowed), "vcpus": records},
                                              indent=2) + "\n")
            request(pipe, "cont")
            require(request(pipe, "query-status")["running"], "guest did not resume")


def boot(mode, report, command):
    require(mode in ("free", "pinned"), "unknown host affinity mode")
    with tempfile.TemporaryDirectory(prefix="lertick-qmp-") as d:
        qmp = d + "/control"
        with subprocess.Popen([*command, "-S", "-qmp", f"unix:{qmp},server=on,wait=off"]) as proc:
            try:
                continue_vm(proc, qmp, mode, report)
                status = proc.wait()
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
    return status if status >= 0 else 128 - status


def terminate(signum, frame):
    signal.signal(signum, signal.SIG_IGN)
    raise SystemExit(128 + signum)


def check_pair(free_path, pinned_path):
    free, pinned = (json.loads(Path(p).read_text()) for p in (free_path, pinned_path))
    require(free["host"] == pinned["host"], "available host CPUs changed between boots")
    for mode, record in (("free", free), ("pinned", pinned)):
        want = target_masks(mode, set(record["host"]))
        require(record["mode"] == mode and len(record["vcpus"]) == 8 and
                len({row["tid"] for row in record["vcpus"]}) == 8, "wrong affinity receipt")
        require([row["vcpu"] for row in record["vcpus"]] == list(range(8)) and
                all(row["before"] == record["host"] and
                    row["effective"] == sorted(want[row["vcpu"]]) for row in record["vcpus"]),
                "unexpected affinity receipt mask")


def selftest():
    raw = [{"cpu-index": i, "thread-id": 200 + i} for i in range(8)]
    require(threads(raw) == dict(enumerate(range(200, 208))), "QMP vCPU fixture")
    mask = {2, 4, 6, 8}
    require(target_masks("free", mask)[7] == mask and
            target_masks("pinned", mask) ==
            {0: {2}, 1: {4}, 2: {6}, 3: {8}, 4: {2}, 5: {4}, 6: {6}, 7: {8}},
            "noncontiguous host mask")
    for wrong, reason in ((raw[:-1], "incomplete"), (raw + raw[:1], "vCPU index"),
                          (raw[:7] + [{"cpu-index": 7, "thread-id": 200}], "thread id")):
        try:
            threads(wrong)
        except ValueError as error:
            require(reason in str(error), str(error))
        else:
            raise ValueError(f"missed QMP control: {reason}")

    class Pipe:
        def __init__(self, *responses):
            self.responses = responses
            self.sent = None

        def __iter__(self):
            return iter(json.dumps(x) for x in self.responses)

        def write(self, data):
            self.sent = json.loads(data)

        def flush(self):
            pass

    pipe = Pipe({"event": "STOP"}, {"id": "query-status", "return": {"running": False}})
    require(request(pipe, "query-status") == {"running": False} and
            pipe.sent == {"execute": "query-status", "id": "query-status"}, "QMP request identity")
    for specimen, reason in ((Pipe({"id": "cont", "return": {}}), "rejected"),
                             (Pipe({"id": "query-status", "error": {}}), "rejected"),
                             (Pipe(), "closed")):
        try:
            request(specimen, "query-status")
        except ValueError as error:
            require(reason in str(error), str(error))
        else:
            raise ValueError(f"missed QMP response control: {reason}")
    print("host affinity selector controls passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    elif len(sys.argv) == 4 and sys.argv[1] == "--check-pair":
        check_pair(*sys.argv[2:])
    else:
        mode, report, *command = sys.argv[1:]
        require(command[:1] == ["qemu-system-x86_64"], "unexpected guest executable")
        signal.signal(signal.SIGTERM, terminate)
        sys.exit(boot(mode, report, command))
