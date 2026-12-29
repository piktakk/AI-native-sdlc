import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().with_name("metrics.py")
DIMENSIONS = ("kind", "risk", "environment", "workflow", "mode", "preset")


def sample(task, **properties):
    return {
        "task": task,
        "slice": "-",
        "kind": "功能",
        "risk": "低",
        "environment": "本地",
        "workflow": "单聊天",
        "mode": "快速",
        "preset": "平衡",
        **properties,
    }


class Metrics(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "任务度量.jsonl"

    def call(self, rows, *, returncode=0, bom=False):
        data = b"\xef\xbb\xbf" if bom else b""
        for row in rows:
            data += row if isinstance(row, bytes) else json.dumps(row, ensure_ascii=False).encode("utf-8")
            data += b"\r\n"
        self.path.write_bytes(data)
        child = subprocess.run([sys.executable, "-B", str(SCRIPT), "--input", str(self.path)],
                               capture_output=True, text=True, encoding="utf-8", timeout=10,
                               env={**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252:strict"})
        self.assertEqual(child.returncode, returncode, child.stdout + child.stderr)
        self.assertEqual(child.stderr if returncode == 0 else child.stdout, "")
        self.assertEqual(self.path.read_bytes(), data)
        return child

    def test_groups_distinguish_all_dimensions(self):
        base = sample("基准", waiting_s=2)
        rows = [base]
        for key in DIMENSIONS:
            rows.append(sample(key, **{key: "变体", "waiting_s": 100}))
        output = json.loads(self.call(rows, bom=True).stdout)
        self.assertEqual(output["samples"], 7)
        self.assertEqual(len(output["groups"]), 7)
        self.assertEqual(
            {tuple(group[name] for name in DIMENSIONS) for group in output["groups"]},
            {tuple(row[name] for name in DIMENSIONS) for row in rows},
        )
        group = next(group for group in output["groups"] if all(group[key] == base[key] for key in DIMENSIONS))
        self.assertEqual(group["samples"], 1)
        self.assertEqual(group["metrics"]["waiting_s"], {"known": 1, "missing": 0, "median": 2})

    def test_unknown_zero_review_distribution_and_units(self):
        rows = [
            sample("a", first_usable_s=0, elapsed_s=0, reworks=0, first_review="pass",
                   usage={"value": 0, "unit": "tokens"}, cost={"value": 0, "unit": "CNY"}),
            sample("b", first_usable_s=None, elapsed_s=10, reworks=None, first_review="changes",
                   usage={"value": 14, "unit": "tokens"}, cost={"value": 2, "unit": "USD"}),
            sample("b", slice="片段", elapsed_s=2, first_review="blocked",
                   usage={"value": 20, "unit": "次"}, cost=None),
            sample("d", first_review=None),
        ]
        group, = json.loads(self.call(rows).stdout)["groups"]
        self.assertEqual(group["samples"], 4)
        metrics = group["metrics"]
        self.assertEqual(metrics["first_usable_s"], {"known": 1, "missing": 3, "median": 0})
        self.assertEqual(metrics["elapsed_s"], {"known": 3, "missing": 1, "median": 2})
        self.assertEqual(metrics["reworks"], {"known": 1, "missing": 3, "median": 0})
        self.assertEqual(metrics["missed_issues"], {"known": 0, "missing": 4, "median": None})
        for field in ("recovery_s", "environment_reruns", "driver_fixes", "recoveries"):
            self.assertEqual(metrics[field], {"known": 0, "missing": 4, "median": None})
        self.assertEqual(metrics["first_review"], {
            "known": 3, "missing": 1, "counts": {"pass": 1, "changes": 1, "blocked": 1},
        })
        self.assertEqual(metrics["usage"], {
            "known": 3, "missing": 1,
            "units": {"tokens": {"known": 2, "median": 7}, "次": {"known": 1, "median": 20}},
        })
        self.assertEqual(metrics["cost"], {
            "known": 2, "missing": 2,
            "units": {"CNY": {"known": 1, "median": 0}, "USD": {"known": 1, "median": 2}},
        })

    def test_clock_derives_times_before_interval_checks(self):
        clock = {"start": "2026-12-31T23:59:00.1Z", "end": "2027-01-01T08:01:00.10+08:00",
                 "first_usable": "2027-01-01T00:00:00.100000Z"}
        row = sample("T", clock=clock, intervals={"waiting_s": [[10, 30], [20, 45]]})
        metrics = json.loads(self.call([row]).stdout)["groups"][0]["metrics"]
        for field, expected in (("elapsed_s", 120), ("first_usable_s", 60), ("waiting_s", 35)):
            self.assertEqual(metrics[field]["median"], expected)
        self.call([dict(row, intervals={"waiting_s": [[0, 121]]})], returncode=2)
        self.call([dict(row, elapsed_s=120)], returncode=2)
        self.call([dict(row, first_usable_s=60)], returncode=2)
        del clock["first_usable"]
        self.assertEqual(json.loads(self.call([row]).stdout)["groups"][0]["metrics"]
                         ["first_usable_s"]["missing"], 1)

    def test_bad_clock_never_infers_the_local_zone_or_reorders_events(self):
        valid = {"start": "2026-01-01T08:00:00Z", "end": "2026-01-01T08:02:00Z"}
        for bad in (None, {}, [], {"start": valid["start"]}, dict(valid, unexpected=False),
                    dict(valid, start="2026-01-01T08:00:00"),
                    dict(valid, start="2026-01-01T08:00:00+00:60"),
                    dict(valid, start="2026-02-30T08:00:00Z"),
                    dict(valid, end="2026-01-01T07:59:59Z"),
                    dict(valid, first_usable="2026-01-01T08:02:01Z")):
            with self.subTest(clock=bad):
                child = self.call([sample("T", clock=bad)], returncode=2)
                self.assertIn("line 1", child.stderr)
                self.assertEqual(child.stdout, "")

    def test_empty_sample_set_has_no_groups(self):
        self.assertEqual(json.loads(self.call([]).stdout), {"samples": 0, "groups": []})

    def test_duplicate_task_slice_across_groups(self):
        child = self.call([sample("重复"), sample("重复", mode="标准")], returncode=2)
        self.assertIn("line 2: duplicate task/slice", child.stderr)
        self.assertIn("重复", child.stderr)
        self.assertIn("first seen on line 1", child.stderr)

    def test_bad_records_include_the_original_line(self):
        no_task = {key: value for key, value in sample("b").items() if key != "task"}
        duplicate_unit = json.dumps(sample("b")).encode()[:-1] + b',"usage":{"unit":"A","unit":"B","value":1}}'
        for broken, detail in (
            (b"", "Expecting value"), (b"{", "Expecting"), (b"\xff", "invalid start byte"),
            ([], "object"), (no_task, "task"), (sample("b", kind=" \t"), "kind"),
            (sample("b", first_review=[]), "first_review"), (duplicate_unit, "duplicate object key"),
        ):
            with self.subTest(broken=broken):
                child = self.call([sample("a"), broken], bom=True, returncode=2)
                self.assertIn("任务度量.jsonl: line 2:", child.stderr)
                self.assertIn(detail, child.stderr)

    def test_invalid_numbers_counts_and_units(self):
        for field, value in (
            ("elapsed_s", True), ("waiting_s", -1), ("first_usable_s", "0"), ("recovery_s", []),
            ("assignments", 1.5), ("checks_reused", 1.0), ("reworks", -1), ("missed_issues", False),
            ("environment_reruns", False), ("driver_fixes", -1), ("recoveries", 1.0),
            ("usage", 0), ("usage", {"value": 2}), ("usage", {"value": -1, "unit": "tokens"}),
            ("cost", {"value": True, "unit": "USD"}), ("cost", {"value": 1, "unit": " "}),
            ("cost", {"value": 1, "unit": 2}), ("cost", {"value": -1, "unit": "USD"}),
        ):
            with self.subTest(field=field, value=value):
                child = self.call([sample("a", **{field: value})], returncode=2)
                self.assertIn(f"line 1: {field}", child.stderr)

    def test_reject_nonfinite_literals_and_overflow(self):
        params = json.dumps(sample("b")).encode()[:-1]
        for raw in (b"NaN", b"Infinity", b"-Infinity", b"1e309", b"-1e309", b"1" + b"0" * 400):
            with self.subTest(raw=raw):
                broken = params + b',"usage":{"value":' + raw + b',"unit":"tokens"}}'
                self.assertIn("line 2:", self.call([sample("a"), broken], returncode=2).stderr)

    def test_finite_inputs_have_finite_median_even_when_sum_overflows(self):
        rows = [sample("a", elapsed_s=1.6e308, assignments=1), sample("b", elapsed_s=1.7e308, assignments=2)]
        group, = json.loads(self.call(rows).stdout)["groups"]
        self.assertAlmostEqual(group["metrics"]["elapsed_s"]["median"] / 1e308, 1.65)
        self.assertEqual(group["metrics"]["assignments"]["median"], 1.5)

    def test_new_counts_keep_zero_unknown_and_product_rework_distinct(self):
        rows = [
            sample("a", reworks=0, recovery_s=3, environment_reruns=2, driver_fixes=0, recoveries=1),
            sample("b", reworks=4, recovery_s=1, environment_reruns=None, driver_fixes=2, recoveries=4),
        ]
        group, = json.loads(self.call(rows).stdout)["groups"]
        metrics = group["metrics"]
        self.assertEqual(metrics["reworks"], {"known": 2, "missing": 0, "median": 2})
        self.assertEqual(metrics["recovery_s"], {"known": 2, "missing": 0, "median": 2})
        self.assertEqual(metrics["environment_reruns"], {"known": 1, "missing": 1, "median": 2})
        self.assertEqual(metrics["driver_fixes"], {"known": 2, "missing": 0, "median": 1})
        self.assertEqual(metrics["recoveries"], {"known": 2, "missing": 0, "median": 2.5})

    def test_intervals_merge_per_field_without_combining_time_metrics(self):
        row = sample("任务", elapsed_s=12, first_usable_s=12, waiting_s=None, intervals={
            "waiting_s": [[8, 10], [2, 6], [0, 1.5], [5, 8], [2, 6], [4, 4], [12, 12], [11, 12]],
            "recovery_s": [[0, 12], [4, 8]],
        })
        group, = json.loads(self.call([row], bom=True).stdout)["groups"]
        self.assertEqual(group["kind"], "功能")
        self.assertEqual(group["metrics"]["elapsed_s"]["median"], 12)
        self.assertEqual(group["metrics"]["first_usable_s"]["median"], 12)
        self.assertEqual(group["metrics"]["waiting_s"], {"known": 1, "missing": 0, "median": 10.5})
        self.assertEqual(group["metrics"]["recovery_s"], {"known": 1, "missing": 0, "median": 12})

    def test_empty_intervals_and_unknown_elapsed(self):
        rows = [
            sample("a", elapsed_s=None, waiting_s=1, intervals={"recovery_s": []}),
            sample("b", intervals={"waiting_s": [[30, 34]], "recovery_s": [[100, 106]]}),
            sample("c", intervals={}),
            sample("d", waiting_s=None, recovery_s=None),
        ]
        group, = json.loads(self.call(rows).stdout)["groups"]
        metrics = group["metrics"]
        self.assertEqual(metrics["elapsed_s"], {"known": 0, "missing": 4, "median": None})
        self.assertEqual(metrics["waiting_s"], {"known": 2, "missing": 2, "median": 2.5})
        self.assertEqual(metrics["recovery_s"], {"known": 2, "missing": 2, "median": 3})

    def test_scalar_times_cannot_exceed_known_elapsed(self):
        for field in ("first_usable_s", "waiting_s", "recovery_s"):
            with self.subTest(field=field):
                row = sample("b", elapsed_s=0, **{field: 0.5})
                child = self.call([sample("a"), row], returncode=2)
                self.assertIn(f"line 2: {field} must not exceed elapsed_s", child.stderr)

    def test_invalid_intervals_include_line_and_interval_location(self):
        for properties, detail in (
            ({"intervals": None}, "intervals must be an object"),
            ({"intervals": []}, "intervals must be an object"),
            ({"intervals": {"first_usable_s": []}}, "unsupported field 'first_usable_s'"),
            ({"intervals": {"waiting_s": None}}, "intervals.waiting_s must be an array"),
            ({"intervals": {"waiting_s": [0, 1]}}, "intervals.waiting_s[0] must be a [start, end] pair"),
            ({"intervals": {"recovery_s": [[1, 2], [3, 4, 5]]}}, "intervals.recovery_s[1] must be a [start, end] pair"),
            ({"intervals": {"waiting_s": [[False, 1]]}}, "intervals.waiting_s[0] endpoints"),
            ({"intervals": {"waiting_s": [[0, "1"]]}}, "intervals.waiting_s[0] endpoints"),
            ({"intervals": {"recovery_s": [[-1, 1]]}}, "intervals.recovery_s[0] endpoints"),
            ({"intervals": {"waiting_s": [[2, 1]]}}, "intervals.waiting_s[0] start must not exceed end"),
            ({"intervals": {"recovery_s": [[4, 7]]}, "elapsed_s": 6}, "intervals.recovery_s[0] end must not exceed elapsed_s"),
            ({"intervals": {"waiting_s": []}, "waiting_s": 0}, "waiting_s cannot supply both"),
            ({"intervals": {"recovery_s": [[1, 2]]}, "recovery_s": 1}, "recovery_s cannot supply both"),
        ):
            with self.subTest(properties=properties):
                child = self.call([sample("a"), sample("b", **properties)], bom=True, returncode=2)
                self.assertIn("任务度量.jsonl: line 2:", child.stderr)
                self.assertIn(detail, child.stderr)

    def test_intervals_reject_nonfinite_or_overflowing_endpoints(self):
        params = json.dumps(sample("b")).encode()[:-1]
        for raw, detail in (
            (b"Infinity", "invalid JSON number"), (b"1e309", "non-finite number"),
            (b"1" + b"0" * 400, "intervals.recovery_s[0] endpoints"),
        ):
            with self.subTest(raw=raw):
                row = params + b',"intervals":{"recovery_s":[[0,' + raw + b']]}}'
                child = self.call([sample("a"), row], returncode=2)
                self.assertIn("line 2:", child.stderr)
                self.assertIn(detail, child.stderr)

    def test_interval_durations_round_finitely_within_known_elapsed(self):
        maximum = sys.float_info.max
        integer_limit = 2 ** 54 + 3
        rows = [
            sample("a", elapsed_s=maximum, intervals={
                "waiting_s": [[0, maximum / 2], [maximum / 4, maximum]],
            }),
            sample("b", elapsed_s=integer_limit, mode="标准", intervals={
                "waiting_s": [[0.25, integer_limit]],
            }),
        ]
        groups = json.loads(self.call(rows).stdout)["groups"]
        for group in groups:
            with self.subTest(mode=group["mode"]):
                expected = maximum if group["mode"] == "快速" else integer_limit
                self.assertEqual(group["metrics"]["waiting_s"]["median"], expected)
