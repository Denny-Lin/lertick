# SPDX-License-Identifier: GPL-2.0-only
"""Require all PMU capability records before interpreting support."""
from pathlib import Path
import re
import sys

EVENTS = ("cycles", "instructions", "cache-references", "cache-misses")
KEYS = {(cpu, mode, event) for cpu in range(4) for mode in ("user", "kernel") for event in EVENTS}


def read(path, guest, digest):
    lines = path.read_text().splitlines()
    if lines.count("PMU-PROBE-DONE") != 1:
        raise ValueError(f"{path}: incomplete probe")
    done = lines.index("PMU-PROBE-DONE")
    if any(line.startswith("EVENT ") for line in lines[done + 1:]):
        raise ValueError(f"{path}: event after the completion marker")
    for tag, expected in (("PROBE-BINARY ", digest), ("PMU-CPUS ", "0-7" if guest else "0-3")):
        if [line for line in lines if line.startswith(tag)] != [tag + expected]:
            raise ValueError(f"{path}: incorrect {tag.strip()} receipt")
    models = [line.removeprefix("CPU-MODEL ").strip() for line in lines if line.startswith("CPU-MODEL ")]
    if len(models) != 1 or not models[0]:
        raise ValueError(f"{path}: missing CPU model")
    if guest:
        exits = [line for line in lines if line.startswith("PMU-GUEST-EXIT ")]
        if (exits != ["PMU-GUEST-EXIT 0"] or
                lines.index(exits[0]) <= done or lines.count("KERNEL 7.0.0-schedorigin x86_64") != 1):
            raise ValueError(f"{path}: wrong guest kernel or unsuccessful exit")
    seen = {}
    for line in lines:
        if not line.startswith("EVENT "):
            continue
        cpu, mode, event, status, *raw = line.split()[1:]
        if not all(field.isdecimal() and int(field) < 2**64 for field in (cpu, *raw)):
            raise ValueError(f"{path}: malformed receipt: {line}")
        key = int(cpu), mode, event
        if key not in KEYS or key in seen:
            raise ValueError(f"{path}: invalid or repeated CPU, mode, event: {key}")
        values = list(map(int, raw))
        if status == "open-error" and len(values) == 1 and values[0] > 0:
            seen[key] = status
            continue
        if status not in ("ok", "unusable") or len(values) != 4:
            raise ValueError(f"{path}: invalid counter record: {line}")
        value, enabled, running, elapsed = values
        if not 0 < elapsed <= 120_000_000_000:
            raise ValueError(f"{path}: invalid event clock: {line}")
        usable = (value > 0 and 0 < running <= enabled and enabled - running <= enabled // 200
                  and elapsed >= 1_000_000 and elapsed - elapsed // 4 <= enabled <= elapsed + elapsed // 4)
        if usable != (status == "ok"):
            raise ValueError(f"{path}: inconsistent event verdict: {line}")
        seen[key] = status
    if seen.keys() != KEYS:
        raise ValueError(f"{path}: missing counters: {sorted(KEYS - seen.keys())}")
    return seen


if __name__ == "__main__":
    host, guest, digest_path = sys.argv[1:]
    digest = Path(digest_path).read_text().split()[0]
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("invalid probe digest")
    for environment, path in (("host", host), ("guest", guest)):
        table = read(Path(path), environment == "guest", digest)
        for mode in ("user", "kernel"):
            for event in EVENTS:
                values = [table[cpu, mode, event] for cpu in range(4)]
                counts = [values.count(state) for state in ("ok", "unusable", "open-error")]
                print(environment, mode, event, "ok/unusable/open-error", *counts)
