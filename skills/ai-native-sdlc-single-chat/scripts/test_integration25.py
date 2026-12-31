"""Run the documented local examples through the public command line."""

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
GUIDE = (TOOL.parent.parent / "references" / "checks.md").read_text(encoding="utf-8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def save(self, name, value):
        data = (json.dumps(value, ensure_ascii=False) + "\r\n").encode("utf-8-sig")
        (self.root / name).write_bytes(data)
        return digest(data)

    def call(self, code, *args):
        def files():
            return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

        before = files()
        run = subprocess.run(
            [sys.executable, "-B", str(TOOL), *args], cwd=self.root, capture_output=True,
            encoding="utf-8", timeout=15,
            env={**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252:strict"},
        )
        self.assertEqual(files(), before)
        self.assertEqual(run.returncode, code, (run.stdout, run.stderr))
        if code == 2:
            self.assertEqual(run.stdout, "")
            self.assertTrue(run.stderr)
            self.assertNotIn("Traceback", run.stderr)
        return run

    def test_plan_and_receipt_against_original(self):
        part = GUIDE.split("### 组合场景\n")[1].split("### 任务断点\n")[0]
        plan, actual, receipt = (json.loads(s) for s in re.findall(r"```json\n(.*?)\n```", part, re.S))
        candidate = digest(b"manifest")
        plan["candidate"] = actual["candidate"] = receipt["candidate"] = candidate
        actual["plan_sha256"] = self.save("计划.json", plan)
        log = self.root / "proof" / receipt["reference"]
        log.parent.mkdir(parents=True)
        log.write_bytes(b"A,B,C,D\n")
        row = actual["results"][0]
        row["evidence_sha256"] = receipt["reference_sha256"] = digest(log.read_bytes())
        self.save("actual.json", actual)
        self.save("p1.json", receipt)
        args = ("scenarios", "--plan", "计划.json")
        self.assertEqual(json.loads(self.call(1, *args).stdout)["checks"][0]["status"], "MISSING")
        command = (*args, "--actual", "actual.json")
        result = json.loads(self.call(0, *command).stdout)
        original = ("brief", "--candidate", candidate, "--expect-check", "P1",
                    "--evidence-root", "proof", "p1.json")
        report = json.loads(self.call(0, *original).stdout)
        self.assertEqual(report["candidate"], result["candidate"])
        item, = report["checks"]
        self.assertEqual(result["checks"], [{"id": item["check"], "status": item["status"],
                                            "evidence_sha256": item["reference_sha256"]}])
        log.write_bytes(b"A,B,B,D\n")
        self.call(2, *original)
        self.call(0, *command)  # The declarations have not changed.
        row["status"] = "FAIL"
        self.save("actual.json", actual)
        self.assertEqual(json.loads(self.call(1, *command).stdout)["checks"][0]["status"], "FAIL")
        row["action"] = "refresh"
        self.save("actual.json", actual)
        for bad in (command, (*args, "--actual", "missing"), (*args, "--plan", "计划.json"),
                    (*command, "--actual", "actual.json"), ("scenarios", "--pl", "计划.json")):
            with self.subTest(args=bad):
                self.call(2, *bad)

    def test_sample_and_legacy_extension(self):
        part = GUIDE.split("### 首审与返工\n")[1]
        sample = json.loads(re.search(r"```jsonl\n(.*?)\n```", part, re.S)[1])
        sample["task"] = "导出"
        self.save("样本.jsonl", sample)
        args = ("metrics", "--input", "样本.jsonl")
        plain = json.loads(self.call(0, *args).stdout)
        extended = json.loads(self.call(0, *args, "--review").stdout)
        item, = extended.pop("review")
        self.assertEqual(extended, plain)
        self.assertEqual(item["task"], "导出")
        self.assertEqual(item["window"], "development_to_acceptance")
        self.assertEqual(item["first_share"], {"numerator": 1, "denominator": 2, "ratio": 0.5})
        self.assertEqual(item["introduced_share"], {"numerator": 1, "denominator": 1, "ratio": 1})
        self.assertEqual((item["development_s"], item["substantive_reworks"]), (120, 1))
        self.save("样本.jsonl", dict(sample, review="private"))
        self.assertEqual(json.loads(self.call(0, *args).stdout), plain)
        self.assertIn("line 1", self.call(2, *args, "--review").stderr)
        self.call(2, "metrics", "--review", "--input", "missing.jsonl")
        self.call(2, "metrics", "--review", "--input", ".")
        self.save("样本.jsonl", {k: v for k, v in sample.items() if k != "review"})
        legacy, = json.loads(self.call(0, *args, "--review").stdout)["review"]
        self.assertIsNone(legacy["development_s"])
        self.assertIsNone(legacy["substantive_reworks"])

    def test_review_rejects_repeated_input(self):
        self.save("样本.jsonl", {"task": "导出", "slice": "-", "kind": "fix", "risk": "normal",
                                "environment": "local", "workflow": "2.5", "mode": "standard",
                                "preset": "balanced"})
        (self.root / "损坏.jsonl").write_bytes(b"{\n")
        valid = ("--input", "样本.jsonl")
        invalid = ("--input", "损坏.jsonl")
        self.call(0, "metrics", "--review", "--input=样本.jsonl")
        self.assertIn("line 1", self.call(2, "metrics", "--review", *invalid).stderr)
        for args in ((*invalid, *valid, "--review"),
                     ("--review", "--input=损坏.jsonl", *valid),
                     (*valid, "--review", "--input=损坏.jsonl"),
                     ("--input=样本.jsonl", "--input=样本.jsonl", "--review")):
            with self.subTest(args=args):
                result = self.call(2, "metrics", *args)
                self.assertIn("exactly one --input with --review", result.stderr)
        self.assertEqual(self.call(0, "metrics", *valid).stdout,
                         self.call(0, "metrics", *invalid, "--input=样本.jsonl").stdout)

    def test_ledger_scope_remains_explicit(self):
        spec = "## 验收标准\n- [AC-01] 表头\n- [AC-02] 跨页\n".encode()
        (self.root / "spec.md").write_bytes(spec)
        self.save("ledger.json", {"revision": "C1", "spec_sha256": digest(spec), "results": [
            {"id": "AC-01", "status": "passed", "method": "manual", "evidence": "header"},
        ]})
        args = ("check-evidence", "--spec", "spec.md", "--evidence", "ledger.json", "--revision", "C1")
        self.call(0, *args, "--acceptance-id", "AC-01")
        self.assertIn("AC-02", self.call(1, *args).stderr)
        self.call(2, *args, "--acceptance-id", "AC-99")
