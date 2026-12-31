"""Verify complete paired windows and extract checksummed, symbolized perf data."""
import argparse
import base64
import gzip
import hashlib
import re
from collections import defaultdict
from pathlib import Path

from schedule import rows

MEASURE = re.compile(r"^MEASURE (\d+) (base|E)$", re.M)
SAMPLE = re.compile(
    r"^.*?\[[ \t]*(\d+)\][ \t]+(?:([A-Za-z?]+)[ \t]+)?"
    r"(\d+)\.(\d{9}):[ \t]+(\d+)[ \t]+cpu-clock(?::I)?:[ \t]*.*$", re.M
)
LOSS = re.compile(r"PERF_RECORD_LOST|lost\s+\d+\s+(?:sample|event)|LOST [^\n]*(?:sample|event)", re.I)
KERNEL_FRAME = re.compile(
    r"^[ \t]*([a-f0-9]+)[ \t]+([A-Za-z_]\S*)[ \t]+\(\[kernel\.kallsyms\]\)", re.M
)
SECOND = 1_000_000_000
PERIOD = 20_000_000
BUSY = (0, 1, 2, 5, 6)


def exactly(pattern, lines, description):
    found = re.findall(pattern, lines, flags=re.M)
    if len(found) != 1:
        raise ValueError(f"{description}: expected one record, found {len(found)}")
    return found[0]


def accounting(lines, boundary, row_id):
    entries = re.findall(rf"^PROFILE-CPU-{boundary} {row_id} cpu(\d+) (.+)$", lines, re.M)
    if [int(cpu) for cpu, _ in entries] != list(range(8)):
        raise ValueError(f"{row_id}: {boundary} CPU accounting order or coverage")
    counters = [list(map(int, counters.split())) for _, counters in entries]
    if any(len(row) != 10 or min(row) < 0 for row in counters):
        raise ValueError(f"{row_id}: {boundary} CPU accounting format")
    return counters


def profile_clocks(lines, row_id, phase):
    start, hz = map(int, exactly(
        rf"^PROFILE-CLOCK {row_id} START (\d+) (\d+)$", lines, f"{row_id} start clock"
    ))
    end, end_hz = map(int, exactly(
        rf"^PROFILE-CLOCK {row_id} END (\d+) (\d+)$", lines, f"{row_id} end clock"
    ))
    upper = 50 if phase == "profile" else 34
    if hz <= 0 or hz != end_hz or not 29 * SECOND <= end - start <= upper * SECOND:
        raise ValueError(f"{row_id}: invalid elapsed measurement clock")
    return start, end, hz


def extract_stacks(lines, row_id, start, end, hz, delta):
    loss = exactly(rf"^PROFILE-LOSS-CHECK {row_id} ([01])$", lines, f"{row_id} raw perf loss check")
    checksum, encoded = exactly(
        rf"^PROFILE-START {row_id} ([a-f0-9]{{64}})\n([A-Za-z0-9+/=\n]+)^PROFILE-END {row_id}$",
        lines,
        f"{row_id} profile",
    )
    payload = base64.b64decode(encoded.replace("\n", ""), validate=True)
    if hashlib.sha256(payload).hexdigest() != checksum:
        raise ValueError(f"{row_id}: profile checksum mismatch")
    stacks = gzip.decompress(payload).decode("utf-8", errors="strict")
    if loss == "1":
        return checksum, payload, 0, 0, "-", "-", "invalid-loss-check"
    if LOSS.search(stacks):
        raise ValueError(f"{row_id}: perf reported lost records")
    times = defaultdict(list)
    modes = defaultdict(int)
    for cpu, mode, sec, subsec, period in SAMPLE.findall(stacks):
        cpu, moment = int(cpu), int(sec) * SECOND + int(subsec)
        if int(period) != PERIOD:
            raise ValueError(f"{row_id}: unexpected CPU-clock sample period")
        if cpu >= 8 or not start <= moment <= end:
            raise ValueError(f"{row_id}: sample outside the CPU or clock bracket")
        times[cpu].append(moment)
        modes[mode[:1] or "?"] += 1
    if len(re.findall(r"\bcpu-clock(?::I)?:", stacks)) != sum(map(len, times.values())):
        raise ValueError(f"{row_id}: unparsed sample headers")
    coverage = []
    for cpu, counters in enumerate(delta):
        moments = times[cpu]
        duration = max(moments) - min(moments) if moments else 0
        busy_ns = sum(counters[k] for k in BUSY) * SECOND // hz
        weight = len(moments) * PERIOD
        if cpu < 4 and (duration < 24 * SECOND or weight < busy_ns // 4):
            raise ValueError(f"{row_id}: insufficient sample coverage on CPU {cpu}")
        if (cpu >= 4 and busy_ns >= 2 * SECOND and weight < busy_ns // 4
                or weight > end - start + SECOND):
            raise ValueError(f"{row_id}: inconsistent sample coverage on CPU {cpu}")
        coverage.append(f"{cpu}:{len(moments)}:{duration}")
    if not any(int(ip, 16) and not re.fullmatch(r"(?:0x)?[a-fA-F0-9]+", symbol)
               for ip, symbol in KERNEL_FRAME.findall(stacks)):
        raise ValueError(f"{row_id}: no symbolized kernel frames")
    count = sum(map(len, times.values()))
    permissions = ",".join(f"{mode}:{n}" for mode, n in sorted(modes.items()))
    return checksum, payload, count, count * PERIOD, ",".join(coverage), permissions, "usable"


def measure(text, binary_sha, replica):
    expected = rows(replica)
    found = list(MEASURE.finditer(text))
    if len(found) != len(expected):
        raise ValueError(f"Expected {len(expected)} windows, found {len(found)}")
    if ("SHARE-FINISHED" not in text.splitlines()
            or text.splitlines().count("GUEST-EXIT 0") != 1):
        raise ValueError("Guest did not finish cleanly")
    exactly(r"^PROFILE-PREFLIGHT ([1-9]\d*) lines$", text, "perf preflight")
    exactly(r"^PROFILE-RATE-CEILING ([1-9]\d*)$", text, "guest perf sample-rate ceiling")
    exactly(r"^PROFILE-EXCLUDE-IDLE (1)$", text, "idle task sample mask")

    previous_end = 0
    for index, ((arm, phase), record) in enumerate(zip(expected, found), 1):
        end = found[index].start() if index < len(found) else len(text)
        lines = text[record.end():end]
        if record.groups() != (str(index), arm):
            raise ValueError(f"{index}: unexpected window number or arm")
        phase_seen = exactly(rf"^PROFILE-PHASE {index} (\w+)$", lines, f"{index} phase")
        if phase_seen != phase:
            raise ValueError(f"{index}: wrong measurement phase")
        exactly(rf"^DONE ({arm})$", lines, f"{index} completion")
        loaders = re.findall(rf"^PROFILE-LOADER {index} ([a-f0-9]{{64}})$", lines, re.M)
        if loaders != ([binary_sha] if arm == "base" else []):
            raise ValueError(f"{index}: wrong loader identity")
        jit = re.findall(rf"^PROFILE-JIT-SYMBOLS {index} (\d+)$", lines, re.M)
        if len(jit) != (1 if arm == "base" else 0):
            raise ValueError(f"{index}: missing or unexpected JIT symbol receipt")
        jit_symbols = int(jit[0]) if jit else 0
        duration = exactly(r"^duration:\s+(\d+) s$", lines, f"{index} duration")
        if duration != "30":
            raise ValueError(f"{index}: unexpected duration")
        count = int(exactly(
            r"^number of transactions actually processed:\s+(\d+)$",
            lines,
            f"{index} transactions",
        ))
        failed = int(exactly(
            r"^number of failed transactions:\s+(\d+) \(.*\)$",
            lines,
            f"{index} failed transactions",
        ))
        tps = float(exactly(r"^tps = (\d+(?:\.\d+)?) \(.*\)$", lines, f"{index} TPS"))
        if failed or not count or not tps or abs(count / tps - 30) > 1.5:
            raise ValueError(f"{index}: incomplete or invalid transaction accounting")
        samples_latency, p99, p999 = map(int, exactly(
            r"^LATENCY (\d+) (\d+) (\d+)$", lines, f"{index} latency",
        ))
        if not 1000 <= samples_latency <= count or not 0 < p99 <= p999:
            raise ValueError(f"{index}: invalid latency sample accounting")

        start, stop, hz = profile_clocks(lines, index, phase)
        if start <= previous_end:
            raise ValueError(f"{index}: measurement clocks overlap or go backwards")
        previous_end = stop
        before = accounting(lines, "BEFORE", index)
        after = accounting(lines, "AFTER", index)
        delta = [[stop - start for start, stop in zip(b, a)]
                 for b, a in zip(before, after)]
        wall_ticks = (stop - start) * hz / SECOND
        if any(min(cpu) < 0 or not 0.75 * wall_ticks <= sum(cpu[:8]) <= 1.20 * wall_ticks
               for cpu in delta):
            raise ValueError(f"{index}: invalid CPU counter deltas")
        busy = sum(sum(cpu[k] for k in BUSY) for cpu in delta)
        system = sum(sum(cpu[k] for k in (2, 5, 6)) for cpu in delta)
        steal = sum(cpu[7] for cpu in delta)
        profile = None
        if phase == "profile":
            profile = extract_stacks(lines, index, start, stop, hz, delta)
        elif re.search(r"^PROFILE-(?:START|END) ", lines, re.M):
            raise ValueError(f"{index}: sampler in clean window")
        yield (index, arm, phase, count, tps, p99, p999, busy, system, steal, hz, start, stop,
               jit_symbols), profile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("binary_hash", type=Path)
    parser.add_argument("replica", type=int)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    binary_sha = args.binary_hash.read_text().split()[0]
    if not re.fullmatch(r"[a-f0-9]{64}", binary_sha):
        parser.error("malformed loader hash")
    measured = list(measure(args.log.read_text(), binary_sha, args.replica))
    invalid = []
    with (args.output / "windows.tsv").open("w") as windows:
        print("window\tarm\tphase\ttx\ttps\tp99_us\tp999_us\tbusy_ticks\t"
              "system_ticks\tsteal_ticks\tticks_per_second\tstart_ns\tend_ns\tjit_symbols\t"
              "samples\tsample_weight_ns\tcpu:count:span_ns\tmisc:count\tstacks_sha256\tprofile_status",
              file=windows)
        for row, profile in measured:
            if profile:
                checksum, payload, samples, weight, coverage, modes, status = profile
                (args.output / f"stacks-{row[0]}.txt.gz").write_bytes(payload)
                if status != "usable":
                    invalid.append(row[0])
            else:
                checksum, samples, weight, coverage, modes, status = "-", 0, 0, "-", "-", "clean"
            print(*row, samples, weight, coverage, modes, checksum, status, sep="\t", file=windows)
    if invalid:
        raise SystemExit(f"Rejected the sampled stacks in windows {invalid}; raw logs retained")


if __name__ == "__main__":
    main()
