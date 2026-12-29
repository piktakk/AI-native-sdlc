"""Integration checks for state, snapshots and indexed acceptance ledgers."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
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
        return "".join(self.cli_channels(expected, *args))

    def cli_channels(self, expected, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = sdlc.main(list(map(str, args)))
        self.assertEqual(expected, status, (out.getvalue(), err.getvalue()))
        return out.getvalue(), err.getvalue()

    def run_cli(self, script, expected, *args):
        process = subprocess.run(
            [sys.executable, "-B", Path(sdlc.__file__).with_name(script), *map(str, args)],
            capture_output=True, env={**os.environ, "PYTHONIOENCODING": "gbk"}, check=False,
        )
        self.assertEqual(expected, process.returncode, (process.stdout, process.stderr))
        return process.stdout.decode("utf-8"), process.stderr.decode("utf-8")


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

    def test_compact_resume_preserves_blockers_and_validates_hidden_evidence(self):
        note = dict(last_result="完成 A", recheck="python -B inspect.py", remaining="补 B")
        self.state.update(recovery=note, status="执行中", pending=["R02"], inflight=[{"id": "A1"}])
        self.check(0, "status")
        args = ("resume", "--compact", "--root", self.root, "--run", self.run)
        out, err = self.cli_channels(1, *args)
        view = json.loads(out)
        self.assertTrue(view["recorded_only"])
        self.assertEqual(view["run_sha256"], sha(self.run))
        self.assertEqual(view["recovery"], note)
        self.assertEqual(view["pending"], ["R02"])
        self.assertEqual(view["inflight"], [{"id": "A1"}])
        self.assertIn("pending", err)
        self.assertNotIn("evidence", view)
        self.assertEqual(view["evidence_count"], 1)
        self.state.update(inflight=[], pending=[])
        self.check(0, "status")
        self.cli(0, *args)
        self.write("handoff.md", "drift")
        self.assertIn("stale", self.cli(1, *args))
        self.assertFalse((self.root / "inspect.py").exists())

    def test_compact_legacy_marker_never_authorizes_resume(self):
        lines = ["x"] * 60
        lines[22] = "SDLC-NEXT old"
        lines[27] = "SDLC-NEXT 从原始交接核对 A1"
        self.run.write_bytes(("\r\n".join(lines)).encode("utf-8-sig"))
        out, err = self.cli_channels(2, "resume", "--compact", "--root", self.root, "--run", self.run)
        self.assertIn(sha(self.run), out)
        self.assertIn("line 28: 从原始交接核对 A1", out)
        self.assertNotIn("old", out)
        self.assertIn("manual", err)

    def test_delta_uses_manifest_bytes_and_actual_file_changes(self):
        self.code.write_bytes(b"changed")
        self.write("src/new.py", "extra")
        other = self.write("other.json", self.cli(0, *self.freeze))
        args = ("delta", "--before", sha(self.manifest).upper(), self.manifest,
                "--after", sha(other), other)
        report = json.loads(self.cli(0, *args, "--expect-modified", "src/a.py"))
        self.assertEqual(report["modified"], ["src/a.py"])
        self.assertEqual(report["added"], ["src/new.py"])
        self.assertEqual(report["unchanged_count"], 1)
        self.code.unlink()
        self.assertEqual(json.loads(self.cli(0, *args)), report)
        gap = json.loads(self.cli(1, *args, "--expect-modified", "replay.json"))
        self.assertEqual(gap["missing_modifications"], ["replay.json"])
        other.write_bytes(b"stale")
        self.assertIn("differs", self.cli(1, *args))

    def test_delta_reports_scope_drift_and_rejects_bad_or_repeat_inputs(self):
        other = self.write("smaller.json", self.cli(0, "freeze", "--root", self.root,
                           "--revision", "C3", "--scope", "src"))
        args = ("delta", "--before", sha(self.manifest), self.manifest, "--after")
        report = json.loads(self.cli(1, *args, sha(other), other))
        self.assertEqual(report["removed"], ["replay.json"])
        self.assertEqual(report["coverage_changes"], ["scope", "absent", "replay"])
        self.cli(2, *args, sha(other), other, "--after", sha(other), other)
        for raw in ("{}", '{"files":1,"files":1}'):
            self.write("smaller.json", raw)
            self.cli(2, *args, sha(other), other)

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

    def test_malformed_structured_state_does_not_fall_back_to_legacy(self):
        opener = sdlc.MARK + "sdlc-state\n"
        body = json.dumps(self.state)
        valid = opener + body + "\n" + sdlc.MARK + "\n"
        for bad in (
            valid + valid,
            valid + sdlc.MARK + " sdlc-state\n{}\n",
            opener + body,
            opener + "{invalid}\n" + sdlc.MARK,
            opener + "{}\n" + sdlc.MARK,
            opener + body[:-1] + ',"task":"other"}\n' + sdlc.MARK,
            sdlc.MARK + " sdlc-state\n{}\n" + sdlc.MARK,
            "~~~sdlc-state\n{}\n~~~",
        ):
            self.write("run.md", bad)
            for action in ("status", "resume", "check-gate"):
                with self.subTest(content=bad[:50], action=action):
                    root_args = () if action == "status" else ("--root", self.root)
                    out, err = self.cli_channels(2, action, "--run", self.run, *root_args)
                    self.assertFalse(out)
                    self.assertIn("Input error:", err)

    def test_non_finite_numbers_are_rejected_before_state_output(self):
        opener = sdlc.MARK + "sdlc-state\n"
        body = json.dumps(self.state)[:-1]
        for token in ("NaN", "Infinity", "-Infinity", "1e400", "-1e400"):
            self.write("run.md", opener + body + f', "cost": {token}' + "}\n" + sdlc.MARK)
            before = sha(self.run)
            for action in ("status", "resume", "check-gate"):
                with self.subTest(token=token, action=action):
                    root_args = () if action == "status" else ("--root", self.root)
                    out, err = self.cli_channels(2, action, "--run", self.run, *root_args)
                    self.assertFalse(out)
                    self.assertIn("Input error:", err)
                    self.assertIn(token, err)
                    self.assertEqual(sha(self.run), before)

    def test_bom_and_crlf_state_cli_streams(self):
        self.state["task"] = "𠮷课"
        self.state["review"]["task"] = self.state["task"]
        self.state["cost"] = 1.25
        state_json = json.dumps(self.state, ensure_ascii=False, indent=2)
        payload = "\n".join((sdlc.MARK + "sdlc-state", state_json, sdlc.MARK, "")).replace("\n", "\r\n")
        path = self.root / "𠮷课的记录.md"
        for encoding in ("utf-8", "utf-8-sig"):
            with self.subTest(encoding=encoding):
                path.write_bytes(payload.encode(encoding))
                before = sha(path)
                out, err = self.run_cli("sdlc.py", 0, "resume", "--run", path, "--root", self.root)
                state = json.loads(out)
                self.assertEqual(state["task"], self.state["task"])
                self.assertEqual(state["candidate"], self.state["candidate"])
                self.assertEqual(state["cost"], self.state["cost"])
                self.assertIn("Recorded references consistent.", err)
                self.assertEqual(sha(path), before)
        out, err = self.run_cli("sdlc.py", 2, "status", "--run", self.root / "未找到𠮷.md")
        self.assertFalse(out)
        self.assertIn("未找到𠮷.md", err)


class LegacyTests(Fixture):
    def test_pending_head_and_body_pause(self):
        prefix = ["# 任务", "## 当前状态", "- 严格级。01-intent v1 待执行，无返工。"]
        middle = ["日常记录"] * 30
        tail = ["- 03-code 需修改，首轮返工 1/3。", "- 2020-01-02 开发暂停。T1 尚未核收。"]
        path = self.write("记录.md", "\n".join(prefix + middle + tail) + "\n")
        before = sha(path)
        stdout, stderr = self.cli_channels(0, "status", "--run", path)
        self.assertIn("3: " + prefix[-1], stdout)
        self.assertIn("35: " + tail[-1], stdout)
        self.assertIn("possible conflict", stderr)
        self.assertIn("gate at lines 3 and 34", stderr)
        self.assertIn("status at lines 3 and 35", stderr)
        self.assertIn("the head may be newer", stderr)
        for script in ("sdlc.py", "flow2.py"):
            with self.subTest(script=script):
                out, err = self.run_cli(script, 2, "resume", "--run", path, "--root", self.root)
                self.assertEqual(stdout.splitlines(), out.splitlines())
                self.assertEqual(stderr.splitlines(), err.splitlines())
        self.cli(2, "check-gate", "--run", path, "--root", self.root)
        self.assertEqual(sha(path), before)

    def test_newer_head_and_archived_tail(self):
        path = self.write("run.md", "# 最近记录\n- 2020-01-02 当前状态 **已完成**。\n"
                          "## 历史\n- 状态：待审核\n")
        out, err = self.cli_channels(2, "resume", "--run", path, "--root", self.root)
        self.assertIn("2: - 2020-01-02 当前状态 **已完成**。", out)
        self.assertIn("4: - 状态：待审核", out)
        self.assertIn("status at lines 2 and 4", err)
        self.assertIn("the head may be newer", err)

    def test_adjacent_status_fields_conflict_regardless_of_excerpt_split(self):
        cases = (
            ("当前状态：通过\n当前状态：暂停\n## 说明\n略\n略\n", "lines 1 and 2"),
            ("# 档案\n略\n略\n略\n当前状态：通过\n当前状态：暂停\n", "lines 5 and 6"),
            ("当前状态：通过；状态：暂停\n", "line 1"),
        )
        for content, location in cases:
            with self.subTest(location=location):
                path = self.write("run.md", content)
                _, err = self.cli_channels(2, "resume", "--run", path, "--root", self.root)
                self.assertIn("possible conflict in status at " + location, err)

    def test_manual_confirmation_and_direct_pause_request_are_conflict_clues(self):
        for clue in ("当前状态：待人工确认", "用户要求暂停。"):
            path = self.write("run.md", "当前状态：待执行\n" + clue + "\n")
            before = sha(path)
            for action, expected in (("status", 0), ("resume", 2), ("check-gate", 2)):
                with self.subTest(clue=clue, action=action):
                    root_args = () if action == "status" else ("--root", self.root)
                    out, err = self.cli_channels(expected, action, "--run", path, *root_args)
                    if action == "check-gate":
                        self.assertFalse(out)
                        self.assertIn("Input error:", err)
                    else:
                        self.assertIn("2: " + clue, out)
                        self.assertIn("possible conflict in status at lines 1 and 2", err)
                    self.assertEqual(sha(path), before)

    def test_only_historical_or_incomplete_fields_remain_unresolved(self):
        for content in (
            "# 任务\n## 历史\n- 01-intent 待执行\n- 03-code 通过\n",
            "# 任务\n- 当前状态：",
            "当前关口：03-code\n## 历史\n关口：03-code\n",
            "当前状态：待执行\n开发未暂停。用户未要求暂停。\n",
            "当前状态：待执行\n并非用户要求暂停。\n",
            "",
        ):
            with self.subTest(content=content):
                path = self.write("run.md", content)
                _, err = self.cli_channels(2, "resume", "--run", path, "--root", self.root)
                self.assertIn("current status cannot be determined", err)
                self.assertNotIn("possible conflict", err)

    def test_excerpt_is_bounded_without_gaps_in_short_records(self):
        short = self.write("short.md", "\n".join("进度" for _ in range(24)))
        out, _ = self.cli_channels(0, "status", "--run", short)
        self.assertEqual([f"{i}: 进度" for i in range(1, 25)], out.splitlines()[2:18] + out.splitlines()[19:])

        long_line = "旧" * 600 + "最近线索"
        path = self.write("long.md", "\n".join([long_line] * 100))
        out, _ = self.cli_channels(0, "status", "--run", path)
        self.assertLess(len(out), 5000)
        self.assertNotIn("50: ", out)
        self.assertIn("100: 旧", out)
        self.assertTrue(out.splitlines()[-1].endswith("最近线索"))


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
