# SPDX-License-Identifier: GPL-2.0-only
"""Partition the inclusive DSQ move bracket by lock path and outcome."""
import csv
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "schedorigin"))
from audit import snapshot
from read import require, windows


ROUTES = ("reject_early", "local_fail", "remote_fail", "external_fail",
          "local_done", "remote_transfer", "remote_same", "external_transfer", "external_same")


def columns(block, edge):
    prefix = f"ORIGIN {edge} MOVE "
    rows = {}
    for line in block.splitlines():
        if not line.startswith(prefix):
            continue
        cpu, group, *values = line[len(prefix):].split()
        require(cpu.isdecimal() and len(values) == 7 and
                all(v.isdecimal() and int(v) < 2**64 for v in values), "move row fields")
        key = int(cpu), group
        require(key not in rows, "duplicate move row")
        rows[key] = tuple(map(int, values))
    require(rows.keys() == {(cpu, group) for cpu in range(8) for group in ROUTES},
            "incomplete move rows")
    return rows


def aggregate(block, tx, arm):
    before, after = [columns(block, edge) for edge in ("BEFORE", "AFTER")]
    (escaped0, old), (escaped1, new) = [snapshot(block, edge) for edge in ("BEFORE", "AFTER")]
    require(escaped0 == escaped1 == 0, "move clock escaped")
    ranges = {key: tuple(b - a for a, b in zip(before[key], after[key], strict=True))
              for key in before}
    cals = {}
    for c in range(8):
        kfunc = [b - a for a, b in zip(old[c, "dsq_kfunc"], new[c, "dsq_kfunc"], strict=True)]
        calls, unsafe, selected, valid, bad, wall, steal, net, count, nanos = kfunc
        require(min(kfunc) >= 0 and unsafe == 0, "unsafe inclusive kfunc")
        require(tuple(sum(ranges[c, group][i] for group in ROUTES) for i in range(7)) ==
                (calls, selected, valid, bad, wall, steal, net), "move kfunc partition")
        remote_calls = new[c, "remote_dsq"][0] - old[c, "remote_dsq"][0]
        require(sum(ranges[c, k][0] for k in ("remote_transfer", "external_transfer")) ==
                remote_calls, "successful remote transfer partition")
        cals[c] = nanos / count if count else None
    total = sum(v[0] for v in ranges.values())
    require((arm == "E" and total == 0) or (arm == "F" and total > 0), "unexpected kfunc count")
    for k in ROUTES:
        calls = samples = rejected = covered = 0
        sums = dict.fromkeys(("wall", "steal", "active", "cal"), 0.0)
        for c in range(8):
            n, chosen, good, dropped, raw, skipped, active = ranges[c, k]
            require(min(ranges[c, k]) >= 0 and chosen <= n and good + dropped == chosen and
                    skipped + active == raw and (good or raw == 0), "invalid move clocks")
            calls += n
            samples += good
            rejected += dropped
            if good and cals[c] is not None:
                covered += n
                for name, value in (("wall", raw), ("steal", skipped), ("active", active)):
                    sums[name] += n * value / good
                sums["cal"] += n * cals[c]
        coverage = covered / calls if calls else 1.0
        usable = not calls or (coverage >= .99 and samples >= 30 and
                               rejected <= (samples + rejected) * .02)
        yield dict(route=k, calls=calls, calls_tx=calls / tx, samples=samples, rejected=rejected,
                   coverage=coverage, **{key + "_us_tx": value / (tx * 1000) if usable else None
                                        for key, value in sums.items()},
                   adjusted_us_tx=(sums["active"] - sums["cal"]) / (tx * 1000) if usable else None)


def read_routes(text, replica, digest, width=4):
    _, *blocks = re.split(r"^MEASURE ", text, flags=re.M)
    for row, block in zip(windows(text, replica, digest, width), blocks, strict=True):
        if row["phase"] == "clean":
            require(not re.search(r"^ORIGIN (BEFORE|AFTER) MOVE ", block, re.M),
                    "move observations in clean window")
            continue
        for route in aggregate(block, row["transactions"], row["arm"]):
            yield dict(row=row["row"], arm=row["arm"], transactions=row["transactions"], **route)


def selftest():
    paths = ("wake_select", "wake_move", "dsq_kfunc", "remote_dsq",
             "remote_consume", "remote_local")
    # 70 sampled attempts on CPU 2, preserving exact inclusive raw totals.
    types = {"remote_fail": "3810 30 30 0 33000 3000 30000",
             "remote_transfer": "3810 30 30 0 66000 6000 60000",
             "local_done": "1270 10 10 0 6000 0 6000"}

    def make(arm):
        lines = []
        for edge in ("BEFORE", "AFTER"):
            lines += [f"ORIGIN {edge} CLOCK 1", f"ORIGIN {edge} ESCAPED 0"]
            for cpu in range(8):
                live = cpu == 2 and edge == "AFTER" and arm == "F"
                for path in paths:
                    row = {"dsq_kfunc": "8890 0 70 70 0 105000 9000 96000 70 7000",
                           "remote_dsq": "3810 0 30 30 0 66000 6000 60000 30 3000"}
                    fields = row.get(path, "0 0 0 0 0 0 0 0 0 0") if live else "0 0 0 0 0 0 0 0 0 0"
                    lines.append(f"ORIGIN {edge} CPU {cpu} {path} {fields}")
                for k in ROUTES:
                    fields = types.get(k, "0 0 0 0 0 0 0") if live else "0 0 0 0 0 0 0"
                    lines.append(f"ORIGIN {edge} MOVE {cpu} {k} {fields}")
        return "\n".join(lines)

    specimen = make("F")
    result = {m["route"]: m for m in aggregate(specimen, 1000, "F")}
    require(result["remote_fail"]["adjusted_us_tx"] == 3.429 and
            result["remote_transfer"]["adjusted_us_tx"] == 7.239 and
            result["local_done"]["calls"] == 1270 and
            result["local_done"]["adjusted_us_tx"] is None and
            result["reject_early"]["adjusted_us_tx"] == 0, "stratified clock reduction")
    require(all(m["calls"] == 0 for m in aggregate(make("E"), 1000, "E")), "no moves in E")
    cross_cpu = specimen.replace("MOVE 2 remote_fail 3810", "MOVE 2 remote_fail 3809")
    cross_cpu = cross_cpu.replace("AFTER MOVE 3 remote_fail 0", "AFTER MOVE 3 remote_fail 1")
    for damaged, arm, wanted in (
            (specimen.replace("remote_fail 3810", "remote_fail 3811"), "F", "kfunc partition"),
            (cross_cpu, "F", "kfunc partition"),
            (specimen.replace("remote_dsq 3810", "remote_dsq 3809"), "F", "transfer partition"),
            (specimen.replace("remote_dsq 3810", "remote_dsq 3811"), "F", "transfer partition"),
            (specimen.replace("MOVE 2 local_done 1270", "MOVE 2 local_fake 1270"), "F", "move rows"),
            (specimen.replace("ORIGIN BEFORE ESCAPED 0", "ORIGIN BEFORE ESCAPED 1"), "F", "escaped"),
            (make("E"), "F", "unexpected kfunc"),
            (specimen, "E", "unexpected kfunc"),
            (specimen.replace(types["remote_fail"], "3810 30 30 0 33000 3001 29999")
             .replace(types["remote_transfer"], "3810 30 30 0 66000 5999 60001"),
             "F", None)):
        if wanted is None:
            require(sum(m["calls"] for m in aggregate(damaged, 1000, "F")) == 8890,
                    "redistributed clocks still reconcile")
            continue
        try:
            list(aggregate(damaged, 1000, arm))
        except ValueError as error:
            require(wanted in str(error), f"wrong move rejection: {error}")
        else:
            raise ValueError(f"accepted invalid move evidence: {wanted}")
    print("move outcome reader controls passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    elif len(sys.argv) in (4, 5):
        _, path, replica, digest, *args = sys.argv
        width = int(args[0]) if args else 4
        rows = list(read_routes(Path(path).read_text(), int(replica), digest, width))
        require(len(rows) == 8 * len(ROUTES), "wrong move observation count")
        writer = csv.DictWriter(sys.stdout, list(rows[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    else:
        sys.exit("usage: read.py SERIAL_LOG REPLICA F_SHA256 [WIDTH] | --selftest")
