"""Command-line tests for candidate-bound receipt summaries."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CANDIDATE = "abcdef0123456789" * 4
SCRIPTS = Path(__file__).resolve().parent


class BriefTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def call(self, returncode, *args, script="sdlc.py"):
        child = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS / script), *map(str, args)],
            cwd=self.root,
            capture_output=True,
            encoding="utf-8",
            timeout=10,
            check=False,
        )
        self.assertEqual(child.returncode, returncode, (child.stdout, child.stderr))
        return child

    def brief(self, returncode, *paths, checks=("UNIT", "DEVICE"), candidate=CANDIDATE):
        args = ["brief", "--candidate", candidate]
        for check in checks:
            args.extend(("--expect-check", check))
        return self.call(returncode, *args, *paths)

    def receipt(self, name, check, status="PASS", *, candidate=CANDIDATE, bom=False, **extra):
        path = self.root / name
        data = {"candidate": candidate, "check": check, "status": status, **extra}
        document = json.dumps(data, ensure_ascii=False, indent=2).replace("\n", "\r\n")
        path.write_bytes((document + "\r\n").encode("utf-8-sig" if bom else "utf-8"))
        return path

    def test_pass_in_expected_order_with_original_byte_hashes(self):
        unit = self.receipt("unit.json", "UNIT", candidate=CANDIDATE.upper())
        device = self.receipt(
            "设备.json", "DEVICE_2.v-1", bom=True, metadata={"note": "private-fixture-资料"}
        )
        original = [path.read_bytes() for path in (unit, device)]

        result = self.brief(0, device, unit, checks=("UNIT", "DEVICE_2.v-1"), candidate=CANDIDATE.upper())

        self.assertEqual(json.loads(result.stdout), {
            "candidate": CANDIDATE,
            "checks": [
                {"check": "UNIT", "status": "PASS", "sha256": hashlib.sha256(original[0]).hexdigest()},
                {"check": "DEVICE_2.v-1", "status": "PASS", "sha256": hashlib.sha256(original[1]).hexdigest()},
            ],
        })
        self.assertNotIn("private-fixture", result.stdout + result.stderr)
        self.assertEqual([path.read_bytes() for path in (unit, device)], original)

    def test_missing_rows_with_some_or_no_receipts(self):
        unit = self.receipt("unit.json", "UNIT")
        missing_unit = {"check": "UNIT", "status": "MISSING", "sha256": None}
        missing_device = {"check": "DEVICE", "status": "MISSING", "sha256": None}
        passing_unit = {
            "check": "UNIT", "status": "PASS", "sha256": hashlib.sha256(unit.read_bytes()).hexdigest(),
        }
        for paths, expected in (((), [missing_unit, missing_device]), ((unit,), [passing_unit, missing_device])):
            with self.subTest(paths=paths):
                result = self.brief(1, *paths)
                self.assertEqual(json.loads(result.stdout), {"candidate": CANDIDATE, "checks": expected})

    def test_nonpassing_statuses_are_retained_with_mapped_hashes(self):
        checks = ("UNIT", "DEVICE", "IMPORT")
        statuses = ("FAIL", "BLOCKED", "NOT_RUN")
        paths = [self.receipt(check + ".json", check, status) for check, status in zip(checks, statuses)]

        result = self.brief(1, *paths, checks=checks)

        self.assertEqual(json.loads(result.stdout), {
            "candidate": CANDIDATE,
            "checks": [
                {"check": check, "status": status, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                for check, status, path in zip(checks, statuses, paths)
            ],
        })

    def test_wrong_candidate_duplicate_and_extra_abort_the_summary(self):
        unit = self.receipt("unit.json", "UNIT")
        bad_paths = (
            self.receipt("wrong-candidate.json", "DEVICE", candidate="0" * 64),
            self.receipt("duplicate-check.json", "UNIT"),
            self.receipt("unexpected-check.json", "EXTRA"),
            self.root / "unreadable-because-absent.json",
        )
        for path in bad_paths:
            with self.subTest(path=path.name):
                self.assertEqual(self.brief(2, unit, path).stdout, "")

    def test_invalid_receipt_format_and_unknown_status(self):
        path = self.root / "invalid.json"
        valid = {"candidate": CANDIDATE, "check": "UNIT", "status": "PASS"}
        cases = {
            "nonobject": b"[]",
            "malformed": b"{bad json",
            "invalid UTF-8": b"\xff",
            "missing status": json.dumps({"candidate": CANDIDATE, "check": "UNIT"}).encode("utf-8"),
            "nonstring check": json.dumps({**valid, "check": 42}).encode("utf-8"),
            "unknown status": json.dumps({**valid, "status": "MISSING"}).encode("utf-8"),
        }
        for name, data in cases.items():
            with self.subTest(case=name):
                path.write_bytes(data)
                self.assertEqual(self.brief(2, path, checks=("UNIT",)).stdout, "")

    def test_review_requires_the_returned_bytes(self):
        unit = self.receipt("unit.json", "UNIT")
        report = self.root / "review.md"
        report.write_bytes(b"final review")
        expected = hashlib.sha256(report.read_bytes()).hexdigest()
        args = ("brief", "--candidate", CANDIDATE, "--expect-check", "UNIT",
                "--returned", expected.upper(), report, unit)
        self.assertEqual(json.loads(self.call(0, *args).stdout)["review_sha256"], expected)
        report.write_bytes(b"draft")
        self.assertEqual(self.call(1, *args).stdout, "")

    def test_opt_in_original_bytes_and_legacy_summary(self):
        folder = self.root / "proof"
        folder.mkdir()
        original = folder / "结果.txt"
        original.write_bytes(b"original\r\n")
        digest = hashlib.sha256(original.read_bytes()).hexdigest()
        report = self.receipt("run.json", "UNIT", reference=original.name,
                              reference_sha256=digest.upper())
        args = ("brief", "--candidate", CANDIDATE, "--expect-check", "UNIT",
                "--evidence-root", folder)
        row, = json.loads(self.call(0, *args, report).stdout)["checks"]
        self.assertEqual(row["reference_sha256"], digest)
        self.assertNotIn(original.name, str(row))
        original.write_bytes(b"original\n")
        self.assertEqual(self.call(2, *args, report).stdout, "")
        original.unlink()
        missing = self.call(2, *args, report)
        self.assertEqual(missing.stdout, "")
        self.assertIn("check UNIT", missing.stderr)
        legacy = json.loads(self.brief(0, report, checks=("UNIT",)).stdout)
        self.assertNotIn("reference_sha256", legacy["checks"][0])

    def test_original_check_applies_to_every_supplied_receipt(self):
        args = ("brief", "--candidate", CANDIDATE, "--expect-check", "UNIT",
                "--expect-check", "DEVICE", "--evidence-root", self.root)
        raw = self.root / "run.log"
        raw.write_bytes(b"data")
        good = self.receipt("u.json", "UNIT", reference=raw.name,
                            reference_sha256=hashlib.sha256(raw.read_bytes()).hexdigest())
        missing = self.receipt("d.json", "DEVICE", "NOT_RUN")
        self.assertEqual(self.call(2, *args, good, missing).stdout, "")
        self.assertEqual(self.call(2, *args, "--evidence-root", self.root, good).stdout, "")
        rows = json.loads(self.call(1, *args, good).stdout)["checks"]
        self.assertEqual(rows[1]["status"], "MISSING")

    def test_repeated_keys_do_not_mask_failure(self):
        path = self.receipt("test.json", "UNIT")
        path.write_bytes(path.read_bytes().replace(b'"status": "PASS"', b'"status":"FAIL","status":"PASS"'))
        self.assertEqual(self.brief(2, path).stdout, "")

    def test_required_and_invalid_cli_arguments(self):
        required_flags = ("--candidate", CANDIDATE, "--expect-check", "UNIT")
        invalid = (
            required_flags[:2],
            required_flags[2:],
            ("--candidate", "g" * 64, *required_flags[2:]),
            (*required_flags, "--expect-check", "UNIT"),
            (*required_flags, "--expect-check", "_DEVICE"),
            (*required_flags, "--expect-check", "设备"),
        )
        for flags in invalid:
            with self.subTest(flags=flags):
                self.assertEqual(self.call(2, "brief", *flags).stdout, "")

    def test_legacy_verify_still_accepts_text_candidate_and_check(self):
        path = self.receipt("legacy.json", " 单测 ", candidate=" C2 ")
        result = self.call(
            0, "verify", path.name, "--candidate", " C2 ", "--expect-check", "单测", script="flow2.py"
        )
        self.assertEqual(json.loads(result.stdout), [path.name, "PASS"])


if __name__ == "__main__":
    unittest.main()
