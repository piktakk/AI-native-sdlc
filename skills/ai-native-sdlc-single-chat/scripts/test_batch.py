"""Exercise the documented plan, receipts and real CLI in an isolated directory."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


TOOL = Path(__file__).resolve().with_name("sdlc.py")
GUIDE = (TOOL.parent.parent / "references" / "batch.md").read_text(encoding="utf-8")
CANDIDATE = hashlib.sha256(b"example manifest").hexdigest()

# Independent fixture. The driver has no access to the expected exit or error.
DRIVER = """
import json, sys
from pathlib import Path
header = Path('export.csv').read_text(encoding='utf-8')
error = { 'id,name': None, 'name,id': 'column-order' }.get(header, 'columns')
print(json.dumps(dict(entry='export', assertion='header', error=error,
                      detail='expected id,name / got ' + header)))
sys.exit(int(error is not None))
"""


class BatchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "原件").mkdir()
        self.plan, self.original, self.receipt = (
            json.loads(s) for s in re.findall(r'```json\n(.*?)\n```', GUIDE, re.S)
        )
        self.plan["candidate"] = CANDIDATE
        self.pin()
        self.args = ("batch", "--plan", "计划.json", "--evidence-root", "原件")

    def save(self, path, value):
        data = (json.dumps(value, ensure_ascii=False) + "\r\n").encode("utf-8-sig", errors="backslashreplace")
        (self.root / path).write_bytes(data)
        return hashlib.sha256(data).hexdigest()

    def pin(self):
        self.sha = self.save("计划.json", self.plan)

    def call(self, code, *files, args=None):
        def contents():
            return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

        before = contents()
        result = subprocess.run(
            [sys.executable, "-B", str(TOOL), *(args or self.args), *files],
            cwd=self.root, capture_output=True, encoding="utf-8", timeout=20,
            env={**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252:strict"},
        )
        self.assertEqual(contents(), before)
        self.assertEqual(result.returncode, code, (result.stdout, result.stderr))
        if code == 2:
            self.assertEqual(result.stdout, "")
            self.assertTrue(result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            return result.stderr
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def record(self, name, suffix="", **updates):
        stem = name + suffix
        identity = dict(id=name, candidate=CANDIDATE, plan_sha256=self.sha)
        original = dict(self.original, **identity)
        original.update(updates)
        digest = self.save("原件/" + stem + ".json", original)
        receipt = dict(self.receipt, **identity)
        receipt.update(status=original["status"], reference=stem + ".json", reference_sha256=digest)
        self.save(stem + ".receipt", receipt)
        return stem + ".receipt"

    def execute(self, name, header, suffix=""):
        (self.root / "export.csv").write_text(header, encoding="utf-8")
        proc = subprocess.run([sys.executable, "-B", "-c", DRIVER], cwd=self.root,
                              capture_output=True, encoding="utf-8", timeout=20)
        self.assertEqual(proc.stderr, "")
        return self.record(name, suffix, status="PASS" if proc.returncode == 0 else "FAIL",
                           exit_code=proc.returncode, **json.loads(proc.stdout))

    def acceptance(self):
        self.plan.update(batch="C1-full", purpose="acceptance")
        self.plan["checks"][1] = dict(self.plan["checks"][0], id="next")
        self.pin()

    def test_calibration(self):
        good = self.execute("good", "id,name")
        self.assertEqual(self.call(1, good)["gaps"], ["swapped"])
        bad = self.execute("swapped", "name,id")
        report = self.call(0, bad, good)
        self.assertEqual(report["plan_sha256"], self.sha)
        self.assertEqual(report["gaps"], [])
        self.assertEqual([(r["id"], r["status"], r["outcome"]) for r in report["checks"]],
                         [("good", "PASS", "CONTROL"), ("swapped", "FAIL", "COUNTEREXAMPLE")])
        for header, error in (("id,name", None), ("id", "columns")):
            wrong = self.execute("swapped", header, "-" + str(error))
            result = self.call(1, good, wrong)
            self.assertEqual(result["gaps"], ["swapped"])
            self.assertEqual(result["checks"][1]["error"], error)
        blocked = self.record("swapped", "-blocked", status="BLOCKED", error=None,
                              exit_code=None, detail="定位超时")
        wrong_code = self.record("swapped", "-other", exit_code=3)
        for receipt in (blocked, wrong_code):
            self.assertEqual(self.call(1, good, receipt)["gaps"], ["swapped"])

    def test_resume_missing_or_interrupted(self):
        old = self.execute("good", "id,name", "-old")
        self.acceptance()
        self.assertIn("plan_sha256", self.call(2, old))
        good = self.execute("good", "id,name")
        self.assertEqual(self.call(1, good)["checks"][1]["status"], "MISSING")
        for status in ("INTERRUPTED", "BLOCKED", "NOT_RUN"):
            pending = self.record("next", "-" + status, status=status, error=None,
                                  exit_code=None, detail="设备不可用")
            self.assertEqual(self.call(1, good, pending)["checks"][1]["status"], status)
        failed = self.execute("next", "name,id", "-failed")
        self.assertEqual(self.call(1, good, failed)["checks"][1]["outcome"], "GAP")
        done = self.execute("next", "id,name", "-retry")
        report = self.call(0, good, done)
        self.assertEqual([r["outcome"] for r in report["checks"]], ["PASS", "PASS"])
        self.assertEqual(self.call(0, done, good), report)
        self.assertIn("duplicate", self.call(2, good, failed, done))
        self.assertIn("duplicate", self.call(2, good, good))
        self.assertTrue((self.root / "next-INTERRUPTED.receipt").is_file())

    def test_binding_and_consistency(self):
        item = self.record("swapped")
        path = self.root / item
        receipt = json.loads(path.read_text(encoding="utf-8-sig"))
        for field, value in (("candidate", "0" * 64), ("plan_sha256", "1" * 64),
                             ("status", "PASS"), ("id", "good"), ("id", "extra"),
                             ("reference", "../计划.json"), ("reference_sha256", "a" * 64)):
            with self.subTest(field=field):
                self.save(path, dict(receipt, **{field: value}))
                self.call(2, item)
        self.save(path, receipt)
        for field, value in (("entry", "preview"), ("assertion", "title"), ("detail", " "),
                             ("error", None), ("exit_code", 0), ("exit_code", True),
                             ("status", "PASS"), ("status", "MISSING"), ("extra", False)):
            with self.subTest(field=field):
                self.call(2, self.record("swapped", **{field: value}))
        for field, value in (("candidate", "0" * 64), ("plan_sha256", "1" * 64), ("id", "good")):
            raw = dict(self.original, candidate=CANDIDATE, plan_sha256=self.sha)
            raw[field] = value
            receipt["reference_sha256"] = self.save("原件/swapped.json", raw)
            self.save(path, receipt)
            self.assertIn(field, self.call(2, item))
        self.record("swapped")
        original = self.root / "原件" / "swapped.json"
        original.write_bytes(original.read_bytes()[3:])
        self.assertIn("reference_sha256", self.call(2, item))
        self.record("swapped")
        plan = self.root / "计划.json"
        plan.write_bytes(plan.read_bytes()[3:])
        self.assertIn("plan_sha256", self.call(2, item))

    def test_runnable_example(self):
        example = TOOL.with_name("example_batch.py")
        result = subprocess.run(
            [sys.executable, "-B", str(example), "试跑"], cwd=self.root,
            capture_output=True, encoding="utf-8", timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"COUNTEREXAMPLE"', result.stdout)
        self.assertEqual(result.stdout.count('"MISSING"'), 2)
        root = self.root / "试跑" / "full"
        command = ("batch", "--plan", root / "plan.json", "--evidence-root", root)
        self.assertEqual(self.call(1, root / "good.receipt", args=command)["gaps"], ["next"])
        report = self.call(0, root / "good.receipt", root / "next.receipt", args=command)
        self.assertEqual([item["outcome"] for item in report["checks"]], ["PASS", "PASS"])

    def test_documented_stage_timing(self):
        guide = (TOOL.parent.parent / "references" / "checks.md").read_text(encoding="utf-8")
        sample = json.loads(re.search(r"```jsonl\n(.*?)\n```", guide.split("### 触发与依据")[1], re.S)[1])
        self.save("stage.jsonl", sample)
        report = self.call(0, args=("metrics", "--input", "stage.jsonl", "--review"))
        metrics = report["groups"][0]["metrics"]
        self.assertEqual(metrics["waiting_s"]["median"], 15)
        self.assertEqual(metrics["elapsed_s"]["median"], 20)
        self.assertIsNone(report["review"][0]["development_s"])

    def test_strict_inputs(self):
        good, bad = self.plan["checks"]
        for changes in (dict(checks=[]), dict(checks=[good]), dict(checks=[bad]),
                        dict(checks=[good, good, bad]), dict(purpose="acceptance"),
                        dict(checks=[good, dict(bad, exit_code=False)]),
                        dict(checks=[good, dict(bad, error=None)]),
                        dict(checks=[good, dict(bad, id=[])]), dict(checks=True),
                        dict(batch=" "), dict(candidate="short"), dict(more=True)):
            self.save("计划.json", dict(self.plan, **changes))
            self.call(2)
        self.pin()
        self.call(2, "--plan=计划.json")
        self.call(2, "--evidence-root", "原件")
        self.call(2, args=("batch", "--pl", "计划.json", "--evidence-root", "原件"))
        self.call(2, args=("batch", "--plan", "计划.json", "--evidence-root", ""))
        self.call(2, "missing")
        (self.root / "invalid").write_bytes(b"\xff")
        self.call(2, "invalid")
        self.call(2, self.record("swapped", status=[]))
        self.call(2, self.record("swapped", detail="\ud800"))
        self.call(2, self.record("swapped", exit_code=1.0))
        self.call(2, "原件")
        item = self.record("swapped")
        for name in (item, "计划.json"):
            path = self.root / name
            data = path.read_bytes()
            path.write_bytes(data.replace(b"{", b'{"id":"a","id":"b",', 1))
            self.assertIn("duplicate", self.call(2, item))
            path.write_bytes(data)
