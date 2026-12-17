"""Integration checks for state, snapshots and indexed acceptance ledgers."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr

import sdlc


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Fixture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        return path

    def cli(self, expected, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = sdlc.main(list(map(str, args)))
        self.assertEqual(expected, status, (out.getvalue(), err.getvalue()))
        return out.getvalue() + err.getvalue()


class CandidateTests(Fixture):
    def setUp(self):
        super().setUp()
        self.code = self.write("src/a.py", "x = 1")
        self.replay = {"revision": "C2", "argv": ["python", "-B", {"file": "src/a.py"}]}
        self.write("replay.json", self.replay)
        self.freeze = ["freeze", "--root", self.root, "--revision", "C2", "--scope", "src",
                       "--scope", "replay.json", "--replay", "replay.json", "--absent", "deleted"]
        self.manifest = self.write("manifest.json", self.cli(0, *self.freeze))
        self.verify = ["verify-snapshot", "--manifest", self.manifest, "--root", self.root,
                       "--sha256", sha(self.manifest), "--revision", "C2"]
        self.run = self.root / "run.md"
        self.review = self.write("review.md", "R02")
        self.plan = self.write("plan.md", "v1")
        self.state = dict(task="T", owner="owner", gate="03-code", endpoint="03-code", slice="C09",
                          candidate="C2", status="已完成", next_action="stop",
                          snapshot=self.ref(self.manifest), upstream=[self.ref(self.plan)],
                          evidence=[self.ref(self.write("handoff.md", "C2"))],
                          inflight=[], writes=[], pending=[],
                          accepted_rework={"03-code/C09": ["a", "a", "b", "c"]}, limit=3,
                          open_issues=[], review=dict(**self.ref(self.review), task="T", gate="03-code",
                              slice="C09", candidate="C2", snapshot_sha256=sha(self.manifest),
                              independent=True, round="R02", result="通过"))

    def ref(self, path):
        return {"path": path.name, "sha256": sha(path)}

    def check(self, code, command="check-gate"):
        mark = chr(96) * 3
        self.write("run.md", mark + "sdlc-state\n" + json.dumps(self.state) + "\n" + mark + "\n")
        args = ["--root", self.root] if command in ("check-gate", "resume") else []
        original = sha(self.run)
        message = self.cli(code, command, "--run", self.run, *args)
        self.assertEqual(sha(self.run), original)
        return message

    def test_old_state_defaults_to_balance(self):
        self.assertEqual(json.loads(self.check(0, "status"))["recorded_preset"],
                         {"name": "平衡", "scope": "chat"})

    def test_stage_override_covers_build_and_expires(self):
        self.state.update(status="执行中", endpoint="04-verify",
                          resource_policy={"default": "额度优先", "task_id": "T",
                                           "overrides": {"03": "性能优先"}})
        for gate in ("03-plan", "03-code", "04-verify"):
            self.state["gate"] = gate
            self.state["accepted_rework"].setdefault(gate + "/C09", [])
            output = json.loads(self.check(0, "report"))
            expected = ("质量优先", "03") if gate.startswith("03") else ("额度优先", "chat")
            self.assertEqual(output["recorded_preset"], dict(zip(("name", "scope"), expected)))

    def test_resource_scope_order_and_recovery(self):
        settings = {"task": "额度优先", "03": "平衡", "03-code": "质量优先"}
        self.state.update(status="待修改", resource_policy={"default": "平衡", "task_id": "T",
                                                          "overrides": settings})
        for scope in ("03-code", "03", "task"):
            view = json.loads(self.check(0, "status"))
            self.assertEqual(view["recorded_preset"], {"scope": scope, "name": settings[scope]})
            self.assertEqual(view["rework"]["remaining"], 0)
            self.assertEqual(view["endpoint"], "03-code")
            del settings[scope]
        self.assertEqual(json.loads(self.check(0, "report"))["recorded_preset"]["scope"], "chat")

    def test_closed_task_and_inflight_switch(self):
        self.state["resource_policy"] = {"default": "额度优先", "task_id": "T",
                                         "overrides": {"task": "质量优先"}}
        self.assertEqual(json.loads(self.check(0, "report"))["recorded_preset"]["name"], "额度优先")
        self.state.update(status="执行中", inflight=[{"id": "a", "preset": "平衡"}])
        view = json.loads(self.check(0, "status"))
        self.assertEqual(view["recorded_preset"]["name"], "质量优先")
        self.assertEqual(view["inflight"], self.state["inflight"])
        self.check(1, "resume")

    def test_preset_cannot_override_review(self):
        self.state["open_issues"] = ["F-01"]
        for name in ("额度优先", "平衡", "质量优先"):
            self.state["resource_policy"] = {"default": name}
            self.check(1)

    def test_invalid_resource_policy(self):
        for policy in ({"default": "other"}, {"task_id": "T", "overrides": {"07": "平衡"}},
                       {"task_id": "other", "overrides": {"task": "质量优先"}}):
            self.state["resource_policy"] = policy
            self.check(2, "status")

    def test_changes_in_review_do_not_change_code(self):
        self.cli(0, *self.verify)
        self.check(0)
        self.write("review.md", "new R03")
        self.cli(0, *self.verify)
        self.check(1)

    def test_changed_files_and_missing_file(self):
        self.write("src/a.py", "x = 2")
        self.cli(1, *self.verify)
        self.check(1, "resume")
        self.code.unlink()
        self.cli(1, *self.verify)

    def test_directory_add_and_undeletion(self):
        self.write("src/b.py", "test")
        self.cli(1, *self.verify)
        self.write("deleted", "returned")
        self.cli(1, *self.freeze)

    def test_replay_old_file_still_exists(self):
        self.write("old/a.py", "x = 1")
        self.replay["argv"][-1] = {"file": "old/a.py"}
        self.write("replay.json", self.replay)
        self.cli(1, *self.freeze)

    def test_replay_unstructured_or_stale(self):
        self.write("replay.json", dict(self.replay, revision="C1"))
        self.cli(1, *self.freeze)
        self.write("replay.json", dict(self.replay, argv=["python", "../C1/run.py"]))
        self.cli(2, *self.freeze)
        self.cli(2, *self.freeze, "--scope", "../other")

    def test_wrong_snapshot_or_revision(self):
        self.cli(1, *self.verify[:-1], "C1")
        self.write("manifest.json", "{}")
        self.cli(1, *self.verify)

    def test_interruption_and_dedup(self):
        counts = json.loads(self.check(0, "rework"))
        self.assertEqual((3, 0), (counts["count"], counts["remaining"]))
        self.state["inflight"] = [{"assignment": "c", "agent": None}]
        self.check(1, "resume")
        self.state["inflight"] = []
        self.state["pending"] = ["R03 not saved"]
        self.check(1)
        self.state["pending"] = []
        self.check(0)  # the final permissible rework can still pass

    def test_rework_id_collision(self):
        self.state["accepted_rework"]["03-code/C10"] = ["a"]
        self.check(2, "rework")

    def test_upstream_and_unresolved(self):
        self.state["open_issues"] = ["F1"]
        self.check(1)
        self.check(0, "resume")
        self.state["open_issues"] = []
        self.write("plan.md", "v2")
        self.check(1, "resume")

    def test_no_unrecorded_or_substituted_evidence(self):
        self.write("handoff.md", "newer")
        self.check(1)
        self.state["evidence"] = []
        self.check(1)
        self.state["evidence"] = [self.ref(self.review)]
        self.check(1)

    def test_endpoint(self):
        self.state["endpoint"] = "03-plan"
        self.check(1, "resume")
        self.state["endpoint"] = "04-verify"
        self.check(1)
        self.state["status"] = "可继续"
        self.check(0)
        self.state["endpoint"] = "03-code"
        self.check(1)

    def test_stale_review_or_unconfirmed(self):
        for change in ({"candidate": "C1"}, {"slice": "C10"}, {"independent": False},
                       {"result": "阻塞"}, {"snapshot_sha256": "0"*64}):
            original = self.state["review"]
            self.state["review"] = dict(original, **change)
            self.check(1)
            self.state["review"] = original

    def test_summary_and_legacy(self):
        self.state.update(development="5/5", acceptance="0/42", release="none")
        self.assertEqual(json.loads(self.check(0, "report"))["acceptance"], "0/42")
        self.assertEqual(json.loads(self.check(0, "status"))["candidate"], "C2")
        self.write("run.md", "# legacy\nold state")
        self.assertIn("legacy", self.cli(0, "status", "--run", self.run))
        self.cli(2, "resume", "--run", self.run, "--root", self.root)


class MatrixTests(Fixture):
    def setUp(self):
        super().setUp()
        self.spec = self.write("spec.md", "## 验收设计\n条件甲\n条件乙\n")
        self.header = "| 编号 | 结果 |\n| --- | --- |\n"
        self.section = "## 验收安排"
        self.text = self.section + "\n" + self.header + "| B01 | 通过 |\n| B01-a | 复验 |\n"
        self.text += "\n### 专项\n" + self.header + "| V01 恢复 | 待查 |\n## 其他\n| X99 | text |"
        self.matrix = self.write("plan.md", self.text)
        self.args = ["index", "--spec", self.spec, "--matrix", self.matrix, "--section", self.section]
        self.index = self.write("index.json", self.cli(0, *self.args))
        self.data = dict(spec_sha256=sha(self.spec), revision="C2",
                         results=[dict(id=k, method="manual", evidence="fixture", status="passed")
                                  for k in ("B01", "B01-a", "V01")])

    def ledger(self, code, *options, manual=False):
        args = [] if manual else ["--matrix", self.matrix]
        return self.cli(code, "check-evidence", "--spec", self.spec, "--index", self.index,
                        "--index-sha256", sha(self.index), "--revision", "C2",
                        "--evidence", self.write("results.json", self.data), *args, *options)

    def test_subcases_not_lost(self):
        self.ledger(0)
        self.data["results"].pop(1)
        self.assertIn("B01-a", self.ledger(1))
        self.ledger(0, "--acceptance-id", "V01")

    def test_matrix_changed_or_incomplete(self):
        index = json.loads(self.index.read_text(encoding="utf-8"))
        index["items"].pop()
        self.write("index.json", index)
        self.ledger(2)
        self.write("index.json", self.cli(0, *self.args))
        self.write("plan.md", self.text + "\nnew")
        self.ledger(2)

    def test_ambiguous_inputs(self):
        for bad in ("| B01 | again |", "| unknown | again |", "| B02 | too | many |", "B02 | broken |"):
            self.write("plan.md", self.text.replace("| B01-a | 复验 |", bad))
            self.cli(2, *self.args)

    def test_manual_anchors(self):
        self.data["results"] = self.data["results"][:1]
        mapping = dict(spec_sha256=sha(self.spec), items=[dict(id="B01", line=2, anchor="条件甲")])
        self.write("index.json", mapping)
        self.ledger(0, manual=True)
        mapping["items"][0]["line"] = 3
        self.write("index.json", mapping)
        self.ledger(2, manual=True)


if __name__ == "__main__":
    unittest.main()
