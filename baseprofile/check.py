"""Contract fixtures for the guest log reader, independent of Linux perf."""
import base64
import gzip
import hashlib
import unittest
from functools import cache

from read import measure
from schedule import rows

SHA = "b" * 64
PLANNED = {
    1: """BC BC BP EP EC BC BP BP BC EC EP BP
          BC BC BP EP EC BC BP BP EP BP BC EC""",
    2: """EC BC BP EP BP BP BC EC EP BP BC BC
          BP EP EC BC BP BP BC EC EP BP BC BC""",
}


def expected_rows(replica):
    return [("base" if key[0] == "B" else "E",
             "clean" if key[1] == "C" else "profile")
            for key in PLANNED[replica].split()]


@cache
def stack_records(row, cpus=8, period=20_000_000, extra="", stale_cpu=-1,
                  short_cpu=-1, symbol="load"):
    sample = "".join(
        f"postgres 54/54 [{cpu:03d}] K "
        f"{100 + row * 40 + (0 if cpu == stale_cpu else i // 40)}.{(i % 40) * 25_000_000:09d}: "
        f"{period} cpu-clock:I: ffffffff {symbol} ([kernel.kallsyms])\n"
        f"\tffffffff {symbol} ([kernel.kallsyms])\n\n"
        for cpu in range(cpus)
        for i in range(1100 if cpu != short_cpu else 120)
    )
    payload = gzip.compress((sample + extra).encode())
    return (f"PROFILE-START {row} {hashlib.sha256(payload).hexdigest()}\n"
            + base64.b64encode(payload).decode() + f"\nPROFILE-END {row}")


def recording(replica=1, overrides=None):
    data = ["PROFILE-RATE-CEILING 100000", "PROFILE-EXCLUDE-IDLE 1",
            "PROFILE-PREFLIGHT 450 lines"]
    for index, (arm, phase) in enumerate(expected_rows(replica), 1):
        data.extend((f"MEASURE {index} {arm}", f"PROFILE-PHASE {index} {phase}"))
        if arm == "base":
            data.append(f"PROFILE-LOADER {index} {SHA}")
            data.append(f"PROFILE-JIT-SYMBOLS {index} 14")
        start = (100 + index * 40) * 1_000_000_000
        data.extend((f"PROFILE-CLOCK {index} START {start} 100",
                     f"PROFILE-CLOCK {index} END {start + 30_000_000_000} 100"))
        before = 100
        for kind, first, idle in (("BEFORE", before, 900), ("AFTER", before + 1900, 2000)):
            data.extend(f"PROFILE-CPU-{kind} {index} cpu{cpu} {first} 0 40 {idle} 0 0 0 0 0 0"
                        for cpu in range(8))
        if phase == "profile":
            data.append(f"PROFILE-LOSS-CHECK {index} 0")
            if overrides and index in overrides:
                data.append(overrides[index])
            else:
                data.append(stack_records(index))
        data.extend(("duration: 30 s", "number of transactions actually processed: 300000",
                     "number of failed transactions: 0 (0.000%)",
                     "tps = 10000.000 (without initial connection time)",
                     "LATENCY 30000 560 900", f"DONE {arm}"))
    data.extend(("SHARE-FINISHED", "GUEST-EXIT 0"))
    return "\n".join(data) + "\n"


class ReaderTests(unittest.TestCase):
    def reject(self, data, pattern):
        with self.assertRaisesRegex(ValueError, pattern):
            list(measure(data, SHA, 1))

    def test_both_orders(self):
        for replica in (1, 2):
            self.assertEqual(rows(replica), expected_rows(replica))
            parsed = list(measure(recording(replica), SHA, replica))
            self.assertEqual(len(parsed), 24)
            self.assertEqual(sum(profile is not None for _, profile in parsed), 12)
            self.assertEqual([row[1:3] for row, _ in parsed], expected_rows(replica))
            self.assertEqual(len([row for row, _ in parsed if row[1:3] == ("E", "clean")]), 4)

    def test_wrong_mode(self):
        self.reject(recording().replace("PROFILE-PHASE 1 clean", "PROFILE-PHASE 1 profile", 1),
                    "wrong measurement phase")

    def test_wrong_order(self):
        self.reject(recording().replace("MEASURE 4 E", "MEASURE 4 base", 1),
                    "unexpected window number or arm")

    def test_wrong_loader(self):
        self.reject(recording().replace(f"PROFILE-LOADER 1 {SHA}", "PROFILE-LOADER 1 " + "c" * 64, 1),
                    "wrong loader identity")

    def test_clean_contains_profile(self):
        self.reject(recording().replace("DONE base", stack_records(1) + "\nDONE base", 1),
                    "sampler in clean window")

    def test_incomplete_guest(self):
        self.reject(recording().replace("GUEST-EXIT 0", "GUEST-EXIT 3", 1),
                    "Guest did not finish")

    def test_missing_emitter(self):
        self.reject(recording(overrides={3: stack_records(3, cpus=3)}),
                    "insufficient sample coverage")

    def test_short_emitter(self):
        self.reject(recording(overrides={3: stack_records(3, short_cpu=1)}),
                    "insufficient sample coverage on CPU 1")

    def test_stale_timestamps(self):
        self.reject(recording(overrides={3: stack_records(3, stale_cpu=1)}),
                    "insufficient sample coverage on CPU 1")

    def test_short_cpu_counters(self):
        self.reject(recording().replace("AFTER 1 cpu0 2000 0 40 2000",
                                        "AFTER 1 cpu0 200 0 40 1000", 1),
                    "invalid CPU counter deltas")

    def test_inconsistent_sample_period(self):
        self.reject(recording(overrides={3: stack_records(3, period=10)}),
                    "unexpected CPU-clock sample period")

    def test_lost_sample(self):
        self.reject(recording(overrides={3: stack_records(3, extra="PERF_RECORD_LOST\n")}),
                    "perf reported lost records")

    def test_missing_loss_check(self):
        self.reject(recording().replace("PROFILE-LOSS-CHECK 3 0\n", "", 1),
                    "raw perf loss check")

    def test_missing_idle_task_setting(self):
        self.reject(recording().replace("PROFILE-EXCLUDE-IDLE 1\n", "", 1),
                    "idle task sample mask")

    def test_reported_bad_profile_retains_clean_windows(self):
        data = recording().replace("PROFILE-LOSS-CHECK 3 0", "PROFILE-LOSS-CHECK 3 1", 1)
        observed = list(measure(data, SHA, 1))
        self.assertEqual(observed[2][1][2], 0)
        self.assertEqual(observed[2][1][-1], "invalid-loss-check")
        self.assertEqual(sum(profile is None for _, profile in observed), 12)

    def test_unknown_symbols(self):
        for symbol in ("[unknown]", "ffffffff", "0xffffffff"):
            self.reject(recording(overrides={3: stack_records(3, symbol=symbol)}),
                        "no symbolized kernel frames")

    def test_failed_transaction(self):
        self.reject(recording().replace("failed transactions: 0", "failed transactions: 9", 1),
                    "incomplete or invalid transaction accounting")

    def test_wrong_stack_hash(self):
        payload = stack_records(3)
        original = payload.splitlines()[0].split()[-1]
        self.reject(recording(overrides={3: payload.replace(original, "0" * 64, 1)}),
                    "profile checksum mismatch")


if __name__ == "__main__":
    unittest.main()
