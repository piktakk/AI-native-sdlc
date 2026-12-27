import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().with_name("flow2.py")


class Flow(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def call(self, returncode, *args):
        command = [sys.executable, "-B", str(SCRIPT), *args]
        child = subprocess.run(command, cwd=self.root, capture_output=True, timeout=10,
                               text=True, encoding="utf-8",
                               env={**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252:strict"})
        self.assertEqual(child.returncode, returncode, child.stdout + child.stderr)
        return child

    def receipt(self, name, *, candidate="a", check=None, status="PASS", bom=False):
        report = {"candidate": candidate, "check": name if check is None else check, "status": status}
        payload = json.dumps(report, ensure_ascii=False, indent=2).replace("\n", "\r\n") + "\r\n"
        (self.root / name).write_bytes(payload.encode("utf-8-sig" if bom else "utf-8"))

    def receipt_rows(self, output):
        return [json.loads(row) for row in output.splitlines()]

    def test_note(self):
        path = self.root / "run.md"
        original = "原记录\r\n".encode("utf-8-sig")
        path.write_bytes(original)
        sha = hashlib.sha256(original).hexdigest()
        note = "进" * 500
        self.call(0, "note", path, sha, note)
        after = path.read_bytes()
        self.assertTrue(after.startswith(original))
        self.assertTrue(after.endswith((note + "\r\n").encode("utf-8")))
        self.assertIn("stale record", self.call(2, "note", path, sha, "duplicate").stderr)
        self.assertEqual(path.read_bytes(), after)

    def test_long_note_leaves_bytes_intact(self):
        path = self.root / "run.md"
        original = "原始记录\r\n".encode("utf-8-sig")
        path.write_bytes(original)
        sha = hashlib.sha256(original).hexdigest()
        child = self.call(2, "note", path, sha, "长" * 501)
        self.assertIn("short printable note", child.stderr)
        self.assertEqual(path.read_bytes(), original)

    def test_legacy_receipts_report_each_path(self):
        self.receipt("one")
        for candidate, status, returncode in (("a", "PASS", 0), ("a", "FAIL", 1), ("b", "PASS", 1)):
            with self.subTest(candidate=candidate, status=status):
                self.receipt("two", candidate=candidate, status=status)
                output = self.call(returncode, "verify", "one", "two").stdout
                outcome = "INCOMPLETE" if returncode else "PASS"
                self.assertEqual(self.receipt_rows(output), [["one", "PASS"], ["two", outcome]])
        child = self.call(1, "verify", "one", "缺失.json")
        self.assertEqual(self.receipt_rows(child.stdout), [["one", "PASS"], ["缺失.json", "INCOMPLETE"]])
        self.assertIn("缺失.json", child.stderr)

    def test_candidate_is_exact_and_checks_are_trimmed(self):
        self.receipt("静态.json", candidate=" C2 ", check=" lint ", bom=True)
        self.receipt("单测.json", candidate=" C2 ", check=" 单测\t")
        reports = ("静态.json", "单测.json")
        flags = ("--candidate", " C2 ", "--expect-check", "lint", "--expect-check", "\t单测 ")
        before = [(self.root / name).read_bytes() for name in reports]
        for args in (reports + flags, flags + reports):
            child = self.call(0, "verify", *args)
            self.assertEqual(self.receipt_rows(child.stdout), [[name, "PASS"] for name in reports])
            self.assertEqual(child.stderr, "")
        self.assertEqual([(self.root / name).read_bytes() for name in reports], before)
        wrong = self.call(1, "verify", *reports, "--candidate", "C2", *flags[2:])
        self.assertEqual(self.receipt_rows(wrong.stdout), [[name, "INCOMPLETE"] for name in reports])
        self.assertIn("candidate mismatch", wrong.stderr)

    def test_expected_checks_detect_missing_and_extra(self):
        for name in ("lint", "单测", "额外"):
            self.receipt(name)
        flags = ("--candidate", "a", "--expect-check", "lint", "--expect-check", "单测")
        missing = self.call(1, "verify", "lint", *flags)
        self.assertEqual(self.receipt_rows(missing.stdout), [["lint", "PASS"]])
        self.assertIn("Missing passing checks: '单测'", missing.stderr)
        extra = self.call(1, "verify", "lint", "单测", "额外", *flags)
        self.assertEqual(self.receipt_rows(extra.stdout)[-1], ["额外", "INCOMPLETE"])
        self.assertIn("unexpected check: '额外'", extra.stderr)

    def test_duplicate_report_paths_and_checks(self):
        self.receipt("one", check="\t单测")
        self.receipt("two", check="单测 ")
        child = self.call(1, "verify", "one", "./one")
        self.assertIn("duplicate report path", child.stderr)
        self.assertEqual(self.receipt_rows(child.stdout)[-1], ["./one", "INCOMPLETE"])
        child = self.call(1, "verify", "one", "two")
        self.assertIn("duplicate check: '单测'", child.stderr)
        self.assertEqual(self.receipt_rows(child.stdout)[-1], ["two", "INCOMPLETE"])

    def test_reject_invalid_receipt_objects(self):
        valid = {"candidate": "a", "check": "lint", "status": "PASS"}
        invalid = (
            [], {},
            {**valid, "candidate": "\t"}, {**valid, "candidate": 42},
            {**valid, "check": " "}, {**valid, "check": True}, {**valid, "check": ["lint"]},
            {**valid, "status": "pass"}, {**valid, "status": ["PASS"]},
            {key: value for key, value in valid.items() if key != "check"},
        )
        raw = [json.dumps(obj).encode("utf-8") for obj in invalid]
        raw.extend((
            b'{"candidate":"bad","candidate":"a","check":"lint","status":"PASS"}',
            b'{"candidate":"a","check":"lint","status":"PASS","extra":{"x":0,"x":1}}',
            b'{"candidate":"a","check":"lint","status":"PASS","extra":NaN}',
            b'{bad json', b'\xff',
        ))
        path = self.root / "broken.json"
        for data in raw:
            with self.subTest(data=data):
                path.write_bytes(data)
                child = self.call(1, "verify", path.name)
                self.assertEqual(self.receipt_rows(child.stdout), [[path.name, "INCOMPLETE"]])
                self.assertIn(path.name, child.stderr)

    def test_invalid_arguments_precede_report_processing(self):
        for flags in (
            ("--candidate", " "), ("--candidate", "a", "--candidate", "a"),
            ("--expect-check", "\t"), ("--expect-check", "a", "--expect-check", "a "),
            ("--expect-check",),
        ):
            with self.subTest(flags=flags):
                self.assertEqual(self.call(2, "verify", "missing", *flags).stdout, "")
        self.assertEqual(self.call(2, "verify").stdout, "")

    def test_diff(self):
        for name in ("a", "b"):
            (self.root / "source").write_text(name, encoding="utf-8")
            snapshot = self.call(0, "snapshot", "--root", ".", "--revision", name, "--scope", "source").stdout
            (self.root / name).write_text(snapshot, encoding="utf-8")
        self.assertEqual(json.loads(self.call(0, "diff", "a", "a").stdout), {})
        self.assertEqual(json.loads(self.call(1, "diff", "a", "b").stdout), {"source": "modified"})
        self.call(0, "resume", "--help")
