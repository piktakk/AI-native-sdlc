import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import metrics
from review_metrics import summarize


COMPLETE = "development_to_acceptance"


def sample(task="T1", **properties):
    return {
        "task": task,
        "slice": "-",
        "kind": "功能",
        "risk": "中",
        "environment": "本地",
        "workflow": "单聊天",
        "mode": "标准",
        "preset": "平衡",
        **properties,
    }


def issue(issue_id, origin, source="R01"):
    return {"id": issue_id, "origin": origin, "source": source}


def assignment(assignment_id, kind, source="R01"):
    return {"id": assignment_id, "kind": kind, "source": source}


class ReviewMetrics(unittest.TestCase):
    def test_complete_window_uses_deduplicated_counts_and_original_elapsed_time(self):
        original = issue("F1", "first")
        rework = assignment("A2", "substantive")
        row = metrics.validate(sample(
            elapsed_s=120, waiting_s=30, reworks=3,
            review={
                "window": COMPLETE,
                "issues": [original, issue("F2", "first"), issue("F3", "introduced", "R02"),
                           issue("F4", "missed", "R02"), issue("F5", "mixed", "R03"), dict(original)],
                "assignments": [rework, assignment("A3", "evidence"),
                                assignment("A4", "substantive", "R02"), dict(rework)],
            },
        ))
        before = copy.deepcopy(row)
        with patch.object(Path, "open", side_effect=AssertionError("source must remain an opaque label")):
            actual, = summarize([row])
        self.assertEqual(row, before)
        self.assertEqual(actual, {
            "task": "T1", "slice": "-", "window": COMPLETE,
            "first_share": {"numerator": 2, "denominator": 5, "ratio": 2 / 5},
            "introduced_share": {"numerator": 1, "denominator": 3, "ratio": 1 / 3},
            "origins": {"first": 2, "missed": 1, "introduced": 1, "extension": 0,
                        "new_evidence": 0, "spec": 0, "mixed": 1, "unknown": 0},
            "kinds": {"substantive": 2, "evidence": 1, "driver": 0, "environment": 0,
                      "recovery": 0, "mixed": 0, "unknown": 0},
            "substantive_reworks": 2, "development_s": 120,
        })

    def test_raw_jsonl_preserves_order_bom_clock_and_legacy_groups(self):
        rows = [
            sample("任务甲", slice="切片一", clock={"start": "2026-06-01T08:00:00Z", "end": "2026-06-01T09:02:00+01:00"},
                   intervals={"waiting_s": [[0, 60], [30, 90]]}, review={"window": COMPLETE, "assignments": []}),
            sample("任务甲", slice="切片二", elapsed_s=20,
                   review={"window": "partial", "issues": [issue("F1", "first")]}),
            sample("任务乙", elapsed_s=0, review={"window": COMPLETE, "assignments": []}),
        ]
        lines = [json.dumps(row, ensure_ascii=False).encode("utf-8") for row in rows]
        raw = b"\xef\xbb\xbf" + b"\r\n".join(lines)
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "度量.jsonl"
            path.write_bytes(raw)
            loaded = list(metrics.read_samples(path))
            summaries = summarize(loaded)
            self.assertEqual(path.read_bytes(), raw)
        self.assertEqual([(entry["task"], entry["slice"]) for entry in summaries],
                         [("任务甲", "切片一"), ("任务甲", "切片二"), ("任务乙", "-")])
        self.assertEqual(loaded[0]["waiting_s"], 90)
        self.assertEqual([entry["development_s"] for entry in summaries], [120.0, None, 0])
        self.assertEqual([entry["substantive_reworks"] for entry in summaries], [0, None, 0])
        self.assertEqual(set(metrics.summarize(loaded)), {"samples", "groups"})

    def test_missing_or_null_detail_stays_unknown_even_with_legacy_fields(self):
        variants = ({}, {"review": None}, {"review": {}},
                    {"review": {"window": None, "issues": None, "assignments": None}})
        rows = [metrics.validate(sample(str(i), first_review="changes", missed_issues=4,
                                        reworks=2, elapsed_s=120, **update)) for i, update in enumerate(variants)]
        for entry in summarize(rows):
            self.assertIsNone(entry["window"])
            self.assertEqual(entry["first_share"], {"numerator": None, "denominator": None, "ratio": None})
            self.assertEqual(entry["introduced_share"], entry["first_share"])
            for field in ("origins", "kinds", "substantive_reworks", "development_s"):
                self.assertIsNone(entry[field])

    def test_empty_lists_mean_confirmed_zero_and_no_ratio(self):
        row = metrics.validate(sample(reworks=0, review={"window": COMPLETE, "issues": [], "assignments": []}))
        report, = summarize([row])
        self.assertEqual(report["first_share"], {"numerator": 0, "denominator": 0, "ratio": None})
        self.assertEqual(report["introduced_share"], report["first_share"])
        self.assertEqual(set(report["origins"].values()), {0})
        self.assertEqual(set(report["kinds"].values()), {0})
        self.assertEqual(report["substantive_reworks"], 0)
        self.assertIsNone(report["development_s"])

    def test_partial_missing_window_or_missing_assignments_are_distinguishable(self):
        review = {"issues": [issue("F1", "first")], "assignments": [assignment("A1", "substantive")]}
        rows = [metrics.validate(sample(str(i), elapsed_s=70, review={**review, "window": window}))
                for i, window in enumerate(("partial", None))]
        rows.append(metrics.validate(sample("T3", review={"window": COMPLETE})))
        summaries = summarize(rows)
        for result in summaries[:2]:
            self.assertEqual(result["first_share"], {"numerator": 1, "denominator": 1, "ratio": 1.0})
            self.assertEqual(result["introduced_share"], {"numerator": 0, "denominator": 0, "ratio": None})
            self.assertEqual(result["kinds"]["substantive"], 1)
        self.assertEqual([result["window"] for result in summaries], ["partial", None, COMPLETE])
        self.assertEqual([result["substantive_reworks"] for result in summaries], [None, None, None])
        self.assertEqual([result["development_s"] for result in summaries], [None, None, None])

    def test_mixed_and_unknown_classes_remain_visible(self):
        for kind in ("mixed", "unknown"):
            with self.subTest(kind=kind):
                row = metrics.validate(sample(elapsed_s=20, reworks=2, review={
                    "window": COMPLETE,
                    "issues": [issue("F1", "unknown"), issue("F2", "mixed"), issue("F3", "introduced")],
                    "assignments": [assignment("A1", "substantive"), assignment("A2", kind)],
                }))
                report, = summarize([row])
                self.assertEqual(report["first_share"], {"numerator": 0, "denominator": 3, "ratio": 0.0})
                self.assertEqual(report["introduced_share"], {"numerator": 1, "denominator": 3, "ratio": 1 / 3})
                self.assertEqual(report["origins"]["unknown"], 1)
                self.assertEqual(report["origins"]["mixed"], 1)
                self.assertEqual(report["kinds"][kind], 1)
                self.assertEqual(report["kinds"]["substantive"], 1)
                self.assertIsNone(report["substantive_reworks"])
                self.assertEqual(report["development_s"], 20)

    def test_other_rework_kinds_and_issue_origins_are_counted_individually(self):
        row = metrics.validate(sample(review={
            "window": COMPLETE,
            "issues": [issue("f1", "extension"), issue("F1", "new_evidence"), issue("F2", "spec")],
            "assignments": [assignment("a1", "driver"), assignment("A1", "environment"), assignment("A2", "recovery")],
        }))
        report, = summarize([row])
        self.assertEqual([report["origins"][key] for key in ("extension", "new_evidence", "spec")], [1, 1, 1])
        self.assertEqual([report["kinds"][key] for key in ("driver", "environment", "recovery")], [1, 1, 1])
        self.assertEqual(report["introduced_share"], {"numerator": 0, "denominator": 3, "ratio": 0.0})
        self.assertEqual(report["substantive_reworks"], 0)

    def test_conflicting_duplicate_classes_or_sources_are_not_silently_counted(self):
        good = metrics.validate(sample("known", review={"issues": []}))
        for field, category, original, other in (
            ("issues", "origin", issue("F1", "first"), "introduced"),
            ("assignments", "kind", assignment("A1", "driver"), "substantive"),
        ):
            for update in ({category: other}, {"source": "R02"}):
                with self.subTest(field=field, update=update):
                    bad = metrics.validate(sample(review={field: [original, {**original, **update}]}))
                    with self.assertRaisesRegex(ValueError, rf"line 2: review\.{field}\[1\] conflicts"):
                        summarize([good, bad])

    def test_old_reworks_must_equal_distinct_ids_even_in_partial_window(self):
        entry = assignment("A1", "substantive")
        for old, assignments_list in ((2, [entry, dict(entry)]), (1, []), (0, [entry])):
            with self.subTest(old=old, items=assignments_list):
                row = metrics.validate(sample(reworks=old, review={"window": "partial", "assignments": assignments_list}))
                with self.assertRaisesRegex(ValueError, r"line 1: review\.assignments.*differs from reworks"):
                    summarize([row])

    def test_invalid_review_shape_and_labels_point_to_input_line(self):
        good = metrics.validate(sample("correct"))
        cases = (
            ([{}], "review must be an object"),
            ({"unknown": {}}, "review unknown fields.*unknown"),
            ({"window": "complete"}, r"review\.window"),
            ({"window": []}, r"review\.window"),
            ({"issues": False}, r"review\.issues must be an array"),
            ({"assignments": {}}, r"review\.assignments must be an array"),
            ({"issues": [{"id": "F1", "origin": "first"}]}, r"review\.issues\[0\].*source"),
            ({"issues": [issue("wrong/id", "first")]}, r"review\.issues\[0\]\.id"),
            ({"assignments": [assignment("A1", "driver", " /path")]}, r"review\.assignments\[0\]\.source"),
            ({"issues": [issue("F1", "FIRST")]}, r"review\.issues\[0\]\.origin"),
            ({"assignments": [assignment("A1", {})]}, r"review\.assignments\[0\]\.kind"),
            ({"assignments": [{**assignment("A1", "driver"), "other": 0}]}, r"review\.assignments\[0\].*exactly"),
        )
        for review, error in cases:
            with self.subTest(error=error):
                row = metrics.validate(sample(review=review))
                with self.assertRaisesRegex(ValueError, "line 2: " + error):
                    summarize([good, row])
                self.assertNotIn("review", metrics.summarize([good, row]))

    def test_legacy_reader_rejects_duplicate_rows_and_duplicate_json_keys(self):
        first = json.dumps(sample(elapsed_s=10)).encode("utf-8") + b"\n"
        duplicate_keys = first.replace(b'"elapsed_s": 10', b'"review": {"issues": [], "issues": []}')
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "samples.jsonl"
            for data, error in ((first + first, "line 2: duplicate task/slice"),
                                (duplicate_keys, "line 1: .*duplicate object key")):
                with self.subTest(error=error):
                    path.write_bytes(data)
                    with self.assertRaisesRegex(ValueError, error):
                        summarize(list(metrics.read_samples(path)))


if __name__ == "__main__":
    unittest.main()
