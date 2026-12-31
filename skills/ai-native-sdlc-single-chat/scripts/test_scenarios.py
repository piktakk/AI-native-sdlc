import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

from scenarios import check


CANDIDATE = "A4" * 32
INSTALLED = "B8" * 32
EVIDENCE = "C2" * 32


def path_row(path_id="P1", **changes):
    return {
        "id": path_id,
        "entry": "list",
        "state": "page1",
        "event": "sort-change",
        "action": "next",
        "expect": "unique-set",
        "device": "D1",
        "installed": INSTALLED,
        "setup": "editor",
        "login": "reader",
        "subject": "owner",
        **changes,
    }


def encoded(value):
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


class Scenarios(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = Path(scratch.name)
        self.plan = root / "场景计划.json"
        self.actual = root / "执行结果.json"
        self.first = path_row()
        self.second = path_row("P2", event="request-failed", action="retry", expect="result-replaced")
        self.write_plan(self.first, self.second)

    def write_plan(self, *rows, raw=None, **overrides):
        data = encoded({"candidate": CANDIDATE, "paths": rows, **overrides}) if raw is None else raw
        self.plan.write_bytes(data)
        return data

    def write_actual(self, *rows, **overrides):
        plan_sha = hashlib.sha256(self.plan.read_bytes()).hexdigest()
        data = encoded({"candidate": CANDIDATE, "plan_sha256": plan_sha, "results": rows, **overrides})
        self.actual.write_bytes(data)
        return data

    def passing(self, row, **overrides):
        return {**row, "status": "PASS", "evidence_sha256": EVIDENCE, **overrides}

    def test_matching_rows_normalize_digests_in_plan_order_and_read_only_explicit_files(self):
        body = json.dumps({"candidate": CANDIDATE, "paths": [self.first, self.second]}, indent=2)
        data = self.write_plan(raw=b"\xef\xbb\xbf" + body.replace("\n", "\r\n").encode("utf-8") + b"\r\n")
        plan_sha = hashlib.sha256(data).hexdigest()
        results = self.write_actual(self.passing(self.second),
                                    self.passing(self.first, installed=INSTALLED.lower()),
                                    candidate=CANDIDATE.lower(), plan_sha256=plan_sha.upper())
        results = b"\xef\xbb\xbf" + results
        self.actual.write_bytes(results)
        with patch.object(Path, "read_bytes", autospec=True, side_effect=Path.read_bytes) as reads:
            report, status = check(self.plan, self.actual)
        self.assertEqual(reads.call_args_list, [call(self.plan), call(self.actual)])
        self.assertEqual(status, 0)
        self.assertEqual(report, {
            "candidate": CANDIDATE.lower(),
            "plan_sha256": plan_sha,
            "checks": [{"id": path_id, "status": "PASS", "evidence_sha256": EVIDENCE.lower()}
                       for path_id in ("P1", "P2")],
        })
        self.assertEqual(self.plan.read_bytes(), data)
        self.assertEqual(self.actual.read_bytes(), results)

    def test_missing_actual_missing_rows_and_nonpassing_statuses(self):
        no_actual, status = check(self.plan)
        self.assertEqual(status, 1)
        self.assertEqual(no_actual["checks"], [
            {"id": "P1", "status": "MISSING", "evidence_sha256": None},
            {"id": "P2", "status": "MISSING", "evidence_sha256": None},
        ])
        self.write_actual()
        self.assertEqual(check(self.plan, self.actual), (no_actual, 1))

        self.write_actual(self.passing(self.second))
        report, status = check(self.plan, self.actual)
        self.assertEqual(status, 1)
        self.assertEqual([row["status"] for row in report["checks"]], ["MISSING", "PASS"])

        for state in ("FAIL", "BLOCKED", "NOT_RUN"):
            with self.subTest(state=state):
                row = {**self.first, "status": state}
                if state in ("FAIL", "BLOCKED"):
                    row["evidence_sha256"] = EVIDENCE
                self.write_actual(self.passing(self.second), row)
                report, status = check(self.plan, self.actual)
                self.assertEqual(status, 1)
                self.assertEqual(report["checks"][0], {
                    "id": "P1", "status": state, "evidence_sha256": row.get("evidence_sha256", "").lower() or None,
                })

    def test_original_bytes_and_candidate_both_bind_results(self):
        self.write_actual(self.passing(self.first), candidate="0" * 64)
        with self.assertRaisesRegex(ValueError, r"--actual candidate differs"):
            check(self.plan, self.actual)

        self.write_actual(self.passing(self.first), self.passing(self.second))
        self.plan.write_bytes(self.plan.read_bytes() + b"\r\n")
        with self.assertRaisesRegex(ValueError, r"--actual plan_sha256 differs"):
            check(self.plan, self.actual)

    def test_every_valid_label_must_match_its_own_planned_path(self):
        changes = {
            "entry": "List", "state": "page2", "event": "request-failed", "action": "retry",
            "expect": "result-replaced", "device": "d1", "installed": "0" * 64,
            "setup": self.first["login"], "login": self.first["setup"], "subject": self.first["login"],
        }
        for field, value in changes.items():
            with self.subTest(field=field):
                self.write_actual(self.passing(self.second), self.passing(self.first, **{field: value}))
                with self.assertRaisesRegex(ValueError, rf"--actual results\[1\]\.{field} differs"):
                    check(self.plan, self.actual)

    def test_optional_groups_require_all_fields_and_match_presence(self):
        bare = {key: self.first[key] for key in ("id", "entry", "state", "event", "action", "expect")}
        self.write_plan(bare)
        self.write_actual(self.passing(bare))
        self.assertEqual(check(self.plan, self.actual)[1], 0)

        for group in ({"device": "D1", "installed": INSTALLED},
                      {"setup": "editor", "login": "reader", "subject": "owner"}):
            first_field = next(iter(group))
            with self.subTest(group=first_field):
                self.write_plan({**bare, first_field: group[first_field]})
                with self.assertRaisesRegex(ValueError, r"--plan paths\[0\] needs all or none"):
                    check(self.plan)
                self.write_plan(bare)
                self.write_actual(self.passing(bare, **{first_field: group[first_field]}))
                with self.assertRaisesRegex(ValueError, r"--actual results\[0\] needs all or none"):
                    check(self.plan, self.actual)
                self.write_actual(self.passing(bare, **group))
                with self.assertRaisesRegex(ValueError, rf"results\[0\]\.{first_field} differs"):
                    check(self.plan, self.actual)
                self.write_plan({**bare, **group})
                self.write_actual(self.passing(bare))
                with self.assertRaisesRegex(ValueError, rf"results\[0\]\.{first_field} differs"):
                    check(self.plan, self.actual)

    def test_duplicate_ids_duplicate_combinations_and_unplanned_results_are_invalid(self):
        self.write_plan(self.first, path_row("P1", device="D2"))
        with self.assertRaisesRegex(ValueError, r"--plan paths\[1\]\.id duplicate ID"):
            check(self.plan)
        self.write_plan(self.first, path_row("P2", installed=INSTALLED.lower()))
        with self.assertRaisesRegex(ValueError, r"--plan paths\[1\] duplicates the combination"):
            check(self.plan)
        self.write_plan(self.first, path_row("P2", device="D2"))
        self.write_actual(self.passing(self.first), self.passing(self.first))
        with self.assertRaisesRegex(ValueError, r"--actual results\[1\]\.id duplicate ID"):
            check(self.plan, self.actual)
        self.write_actual(self.passing(self.first), self.passing(self.second, id="p2"))
        with self.assertRaisesRegex(ValueError, r"--actual results\[1\]\.id .* is not in --plan"):
            check(self.plan, self.actual)

    def test_malformed_plan_fields_are_rejected(self):
        cases = (
            ((), {}, "nonempty array"),
            ((None,), {}, "must be an object"),
            ((self.first,), {"paths": {}}, "nonempty array"),
            ((self.first,), {"candidate": "G" * 64}, "candidate must be 64"),
            ((self.first,), {"extra": True}, "unknown fields.*extra"),
            (({**self.first, "status": "PASS"},), {}, "unknown fields.*status"),
            (({**self.first, "evidence_sha256": EVIDENCE},), {}, "unknown fields.*evidence_sha256"),
            (({**self.first, "action": ""},), {}, r"\.action must be an ID"),
            (({**self.first, "expect": "说明"},), {}, r"\.expect must be an ID"),
            (({**self.first, "id": "../P1"},), {}, r"\.id must be an ID"),
            (({**self.first, "entry": "list\n"},), {}, r"\.entry must be an ID"),
            (({**self.first, "device": False},), {}, r"\.device must be an ID"),
            (({**self.first, "installed": INSTALLED[:-1]},), {}, r"\.installed must be 64"),
            (({key: value for key, value in self.first.items() if key != "action"},), {}, "missing fields.*action"),
        )
        for rows, overrides, error in cases:
            with self.subTest(error=error):
                self.write_plan(*rows, **overrides)
                with self.assertRaisesRegex(ValueError, "--plan.*" + error):
                    check(self.plan)

    def test_invalid_results_cannot_supplement_or_override_an_earlier_pass(self):
        cases = (
            (None, {}, "must be an object"),
            (self.passing(self.second), {"candidate": []}, "candidate must be 64"),
            (self.passing(self.second), {"plan_sha256": "X" * 64}, "plan_sha256 must be 64"),
            (self.passing(self.second), {"results": None}, "results must be an array"),
            (self.passing(self.second), {"reference": "path.json"}, "unknown fields.*reference"),
            (self.passing(self.second, extra="extra"), {}, "unknown fields.*extra"),
            (self.passing(self.second, status={}), {}, r"\.status must be one of"),
            (self.passing(self.second, status="MISSING"), {}, r"\.status must be one of"),
            ({**self.second, "status": "PASS"}, {}, r"\.evidence_sha256 must be 64"),
            ({**self.second, "status": "FAIL"}, {}, r"\.evidence_sha256 must be 64"),
            (self.passing(self.second, status="NOT_RUN", evidence_sha256=None), {}, r"\.evidence_sha256 must be 64"),
            (self.passing(self.second, evidence_sha256="../../out.json"), {}, r"\.evidence_sha256 must be 64"),
        )
        for row, overrides, error in cases:
            with self.subTest(error=error):
                self.write_actual(self.passing(self.first), row, **overrides)
                with self.assertRaisesRegex(ValueError, "--actual.*" + error):
                    check(self.plan, self.actual)

    def test_json_bytes_are_validated_including_nested_duplicate_keys(self):
        data = self.plan.read_bytes()
        cases = (
            (b"\xff", "utf-8"),
            (b"{", "line 1"),
            (b"null", "must be an object"),
            (data.replace(b'"paths":', b'"paths": [], "paths":', 1), "duplicate object key"),
            (data.replace(b'"state": "page1"', b'"state": "old", "state": "page1"', 1), "duplicate object key"),
            (data.replace(b'"page1"', b"NaN", 1), "invalid JSON number"),
            (data.replace(b'"page1"', b"Infinity", 1), "invalid JSON number"),
            (data.replace(b'"page1"', b"1e9999", 1), r"\.state must be an ID"),
        )
        for raw, error in cases:
            with self.subTest(error=error):
                self.plan.write_bytes(raw)
                with self.assertRaisesRegex(ValueError, "--plan.*" + error):
                    check(self.plan)
        self.plan.write_bytes(data)
        actual = self.write_actual(self.passing(self.first), self.passing(self.second))
        actual = actual.replace(b'"status": "PASS"', b'"status": "FAIL", "status": "PASS"', 1)
        self.actual.write_bytes(actual)
        with self.assertRaisesRegex(ValueError, r"--actual.*duplicate object key"):
            check(self.plan, self.actual)

    def test_explicit_missing_input_and_nonregular_files_are_errors(self):
        with self.assertRaisesRegex(OSError, "--actual"):
            check(self.plan, self.actual)
        with self.assertRaisesRegex(OSError, "--plan"):
            check(self.actual)
        with self.assertRaisesRegex(ValueError, "--plan.*regular file"):
            check(self.plan.parent)
        with self.assertRaisesRegex(ValueError, "--actual.*regular file"):
            check(self.plan, self.actual.parent)

    def test_symbolic_link_input_is_not_a_regular_file(self):
        try:
            self.actual.symlink_to(self.plan)
        except (NotImplementedError, OSError) as exc:
            self.skipTest(f"symbolic links unavailable: {exc}")
        with self.assertRaisesRegex(ValueError, "--actual.*regular file"):
            check(self.plan, self.actual)


if __name__ == "__main__":
    unittest.main()
