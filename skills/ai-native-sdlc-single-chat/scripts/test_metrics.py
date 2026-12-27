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
            ("elapsed_s", True), ("waiting_s", -1), ("first_usable_s", "0"),
            ("assignments", 1.5), ("checks_reused", 1.0), ("reworks", -1), ("missed_issues", False),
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
