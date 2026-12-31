# SPDX-License-Identifier: GPL-2.0-only
"""Check and reduce the per-activation wakeup observer's raw counts."""
import csv
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "schedorigin"))
from audit import snapshot
from read import fixture, require, unique, windows


FIELDS = ("eligible", "sampled", "sampled_changed", "superseded", "classified_changed",
          "stay", "wake_only", "dispatch_only", "undo", "replace", "multi_dispatch",
          "other", "broken")


def episode_snapshot(block, edge, epoch, cohort):
    label = f"EPISODE {edge}"
    require(unique(block, rf"^{label} IDENT (\d+) (\d+)$") == (str(epoch), str(cohort)),
            "episode window identity")
    rows = {}
    for line in block.splitlines():
        if not line.startswith(label + " CPU "):
            continue
        cpu, *values = line[len(label) + 5:].split()
        require(cpu.isdecimal() and len(values) == len(FIELDS) and
                all(v.isdecimal() and int(v) < 2**64 for v in values), "episode fields")
        key = int(cpu)
        require(key not in rows, "duplicate episode CPU")
        rows[key] = [int(v) for v in values]
    require(rows.keys() == set(range(8)), "missing episode CPU")
    return rows


def reduce_episode(before, after, selector, period, arm):
    totals = dict.fromkeys(FIELDS, 0)
    for cpu in range(8):
        d = [b - a for a, b in zip(before[cpu], after[cpu], strict=True)]
        require(min(d) >= 0, "decreasing episode count")
        calls, sampled = d[:2]
        require(calls <= selector[cpu], "episode count exceeds selector")
        require(sampled == (calls + period - 1) // period, "episode sampling cadence")
        require(d[2] <= sampled, "wake-changing sample count exceeds starts")
        for name, value in zip(FIELDS, d, strict=True):
            totals[name] += value
    closed = sum(totals[name] for name in FIELDS[5:])
    cut = totals["sampled"] - closed - totals["superseded"]
    require(cut >= 0, "too many completed episodes")
    require(totals["broken"] == 0, "episode CPU chain inconsistent")
    if arm == "E":
        require(all(totals[k] == 0 for k in ("dispatch_only", "undo", "replace", "multi_dispatch")),
                "sched_ext transfer in EEVDF")
    classified = closed - totals["other"]
    doubles = totals["undo"] + totals["replace"]
    changed = totals["classified_changed"]
    changed_starts = totals["sampled_changed"]
    certain = totals["wake_only"] + doubles
    require(certain <= changed <= certain + totals["multi_dispatch"] and
            changed <= changed_starts and classified - changed <= totals["sampled"] - changed_starts,
            "classified wake-changing counts disagree")
    covered = classified / totals["sampled"] if totals["sampled"] else 0.0
    changed_covered = changed / changed_starts if changed_starts else None
    # Cut and other cases remain visible even if they suppress rate estimates.
    require(totals["sampled"] >= 1000, "too few PG episodes")
    useful = covered >= 0.99
    return {**totals, "closed": closed, "cut": cut, "classified_fraction": covered,
            "changed_classified_fraction": changed_covered,
            "double_fraction": doubles / classified if useful else None,
            "double_among_changed": doubles / changed
            if changed_starts >= 100 and changed_covered >= .99 else None}


def read_episodes(serial, replica, digest, trial=None):
    boot, *blocks = re.split(r"^MEASURE ", serial, flags=re.M)
    cohort = int(unique(boot, r"^PG-COHORT (\d+)$"))
    require(cohort > 1, "invalid cohort")
    period = (127, 131)[replica - 1]
    require(unique(boot, r"^ORIGIN-PERIOD (\d+)$") == str(period), "episode period")
    previous = None
    for r, block in zip(windows(serial, replica, digest, trial), blocks, strict=True):
        if r["phase"] == "clean":
            require(not re.search(r"^EPISODE ", block, re.M), "episode probe in clean window")
            continue
        seen = [episode_snapshot(block, edge, r["row"], cohort)
                for edge in ("BEFORE", "AFTER")]
        require(previous is None or seen[0] == previous, "episode counts between windows")
        previous = seen[1]
        selectors = [snapshot(block, edge)[1] for edge in ("BEFORE", "AFTER")]
        calls = {cpu: selectors[1][cpu, "wake_select"][0] - selectors[0][cpu, "wake_select"][0]
                 for cpu in range(8)}
        yield dict(row=r["row"], arm=r["arm"], cohort=cohort, period=period,
                   **reduce_episode(*seen, calls, period, r["arm"]))


def selftest():
    zero = {c: [0] * len(FIELDS) for c in range(8)}
    # 1,200 starts on CPU 0, 1,199 switch-ins on CPU 3, one sampled at the cut.
    valid = {**zero, 0: [152400, 1200, 413, 0, 0] + [0] * 8,
             3: [0, 0, 0, 0, 409, 250, 200, 510, 100, 100, 20, 19, 0]}
    calls = dict.fromkeys(range(8), 0)
    calls[0] = 152405
    measured = reduce_episode(zero, valid, calls, 127, "F")
    require(measured["cut"] == 1 and measured["closed"] == 1199 and
            measured["double_fraction"] is None and measured["double_among_changed"] == 200 / 409,
            "coverage gates operate separately")
    changed_cut = {**valid, 0: [152400, 1200, 422, 0, 0] + [0] * 8}
    require(reduce_episode(zero, changed_cut, calls, 127, "F")["double_among_changed"] is None,
            "incomplete changing cohort suppresses rate")
    ranked = {**valid, 3: [0, 0, 0, 0, 412, 269, 200, 510, 100, 100, 20, 0, 0]}
    measured = reduce_episode(zero, ranked, calls, 127, "F")
    require(measured["double_fraction"] == 200 / 1199, "known double fraction")
    require(measured["double_among_changed"] == 200 / 412, "known changed denominator")

    def rejects(f, expected):
        try:
            f()
        except ValueError as error:
            require(expected in str(error), f"unexpected rejection: {error}")
            return
        raise ValueError(f"accepted bad evidence: {expected}")

    def delta(row, index, value, arm="F", selector=calls):
        changed = list(valid[row])
        changed[index] = value
        return lambda: reduce_episode(zero, {**valid, row: changed}, selector, 127, arm)

    rejects(delta(0, 1, 1199), "cadence")
    rejects(delta(3, 12, 1), "chain")
    rejects(delta(3, 5, 252), "too many")
    rejects(delta(0, 3, -1), "decreasing")
    rejects(delta(3, 11, 19, arm="E"), "EEVDF")
    rejects(delta(3, 4, 399), "counts disagree")
    rejects(delta(0, 2, 1201), "exceeds starts")
    rejects(delta(0, 1, 1200, selector=dict.fromkeys(range(8), 0)), "exceeds selector")
    raw = "EPISODE BEFORE IDENT 8 77\n" + "".join(
        f"EPISODE BEFORE CPU {i} " + " ".join(["0"] * len(FIELDS)) + "\n"
        for i in range(8))
    require(episode_snapshot(raw, "BEFORE", 8, 77) == zero, "snapshot fixture")
    rejects(lambda: episode_snapshot(raw, "BEFORE", 7, 77), "identity")
    rejects(lambda: episode_snapshot(raw, "BEFORE", 8, 78), "identity")
    rejects(lambda: episode_snapshot(raw + raw.splitlines()[-1], "BEFORE", 8, 77),
            "duplicate")
    rejects(lambda: episode_snapshot("\n".join(raw.splitlines()[:-1]), "BEFORE", 8, 77),
            "missing")

    digest = "a" * 64
    blocks = re.split(r"^MEASURE ", fixture(1, digest), flags=re.M)
    blocks[0] += "ORIGIN-PERIOD 127\nPG-COHORT 77\n"
    cumulative = zero
    e_delta = {**zero, 0: [152400, 1200, 2, 0, 0] + [0] * 8,
               3: [0, 0, 0, 0, 2, 1198, 2, 0, 0, 0, 0, 0, 0]}
    for row in range(9, 17):
        header, body = blocks[row].split("\n", 1)
        added = ranked if header.endswith(" F") else e_delta
        end = {i: [a + b for a, b in zip(cumulative[i], added[i], strict=True)] for i in range(8)}
        records = []
        for edge, values in (("BEFORE", cumulative), ("AFTER", end)):
            records += [f"EPISODE {edge} IDENT {row} 77",
                        f"ORIGIN {edge} CLOCK 1", f"ORIGIN {edge} ESCAPED 0"]
            for cpu, counts in values.items():
                records.append(f"EPISODE {edge} CPU {cpu} " + " ".join(map(str, counts)))
                for path in ("wake_select", "wake_move", "dsq_kfunc", "remote_dsq",
                             "remote_consume", "remote_local"):
                    n = 152405 if cpu == 0 and path == "wake_select" and edge == "AFTER" else 0
                    records.append(f"ORIGIN {edge} CPU {cpu} {path} {n} 0 0 0 0 0 0 0 0 0")
        blocks[row] = header + "\n" + "\n".join(records) + "\n" + body
        cumulative = end
    serial = "MEASURE ".join(blocks)
    observed = list(read_episodes(serial, 1, digest))
    require(len(observed) == 8 and observed[0]["arm"] == "E" and
            observed[0]["double_among_changed"] is None and
            observed[1]["double_among_changed"] == 200 / 412,
            "complete serial episode fixture")
    rejects(lambda: list(read_episodes(serial.replace("EPISODE BEFORE IDENT 10 77",
                                                      "EPISODE BEFORE IDENT 9 77"), 1, digest)),
            "identity")
    rejects(lambda: list(read_episodes(serial.replace("MEASURE 1 clean F\n",
                                                      "MEASURE 1 clean F\nEPISODE stray\n"),
                                       1, digest)), "probe in clean")
    rejects(lambda: list(read_episodes(serial.replace("EPISODE BEFORE CPU 0 152400",
                                                      "EPISODE BEFORE CPU 0 152401"), 1, digest)),
            "between windows")
    trial = "c" * 64
    paired = re.split(r"^MEASURE ", fixture(1, digest, trial), flags=re.M)
    paired[0] += "ORIGIN-PERIOD 127\nPG-COHORT 77\n"
    for row in range(9, 17):
        header, body = paired[row].split("\n", 1)
        observer = re.findall(r"^(?:ORIGIN|EPISODE) .+$", blocks[row], re.M)
        paired[row] = header + "\n" + "\n".join(observer) + "\n" + body
    paired_serial = "MEASURE ".join(paired)
    observations = list(read_episodes(paired_serial, 1, digest, trial))
    require(len(observations) == 8 and observations[0]["arm"] == "P" and
            observations[1]["arm"] == "F" and observations[1]["double_among_changed"] == 200 / 412,
            "paired serial episode fixture")
    rejects(lambda: list(read_episodes(paired_serial.replace("MEASURE 9 counted P",
                                                             "MEASURE 9 counted F"),
                                        1, digest, trial)), "window order")
    print("activation reader controls passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    else:
        _, path, replica, digest, *trial = sys.argv
        rows = list(read_episodes(Path(path).read_text(), int(replica), digest, *trial))
        writer = csv.DictWriter(sys.stdout, list(rows[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
