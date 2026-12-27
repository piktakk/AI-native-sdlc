import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
SCRIPT = SKILL / "scripts" / "check_evidence.py"
REV = "fixture:claim-status-v1"
SPEC = """# 理赔进度自助查询（模拟）

## 验收标准

- [AC-01] 未登录看不到理赔数据
- [AC-02] 非本人不能读取理赔数据
- [AC-03] 四种进度能渲染，日期为空显示待定
- [AC-04] 结案不展示下一步
- [AC-05] 响应不含个人敏感字段
- [AC-06] 页面加载达到规定性能

## 范围外

- 不支持第三方角色
"""


class EvidenceContract(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.spec = Path(self.scratch.name, "spec.md")
        self.spec.write_bytes(SPEC.encode())
        self.evidence = Path(self.scratch.name, "evidence.json")
        self.ledger = {
            "revision": REV,
            "spec_sha256": hashlib.sha256(self.spec.read_bytes()).hexdigest(),
            "results": [
                {"id": f"AC-{n:02}", "status": "passed", "method": "automated" if n < 6 else "manual",
                 "evidence": f"Synthetic fixture outcome {n}; not production evidence"}
                for n in range(1, 7)
            ],
        }

    def verify(self, exit_code, detail=None, *, raw=None, scope=()):
        if isinstance(raw, bytes):
            self.evidence.write_bytes(raw)
        else:
            self.evidence.write_text(raw if raw is not None else json.dumps(self.ledger, ensure_ascii=False), encoding="utf-8")
        before = self.spec.read_bytes(), self.evidence.read_bytes()
        command = [sys.executable, "-B", str(SCRIPT), "--spec", str(self.spec), "--evidence", str(self.evidence),
                   "--revision", REV]
        for item in scope:
            command.extend(("--acceptance-id", item))
        child = subprocess.run(command, timeout=10, capture_output=True, text=True, encoding="utf-8",
                               env={**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252:strict"})
        self.assertEqual(exit_code, child.returncode, child.stdout + child.stderr)
        self.assertEqual(before, (self.spec.read_bytes(), self.evidence.read_bytes()), "the check must be read-only")
        self.assertEqual(child.stderr if exit_code == 0 else child.stdout, "")
        if detail:
            self.assertIn(detail, child.stdout if exit_code == 0 else child.stderr)

    def test_green_manual_and_automated(self):
        self.verify(0, "6 recorded pass(es)")

    def test_utf8_bom_crlf_and_chinese_diagnostic(self):
        self.spec = self.spec.with_name("验收规格.md")
        self.evidence = self.evidence.with_name("验收台账.json")
        spec = SPEC.replace("\n", "\r\n").encode("utf-8-sig")
        self.spec.write_bytes(spec)
        self.ledger["spec_sha256"] = hashlib.sha256(spec).hexdigest()
        self.ledger["results"][0]["evidence"] = "本地合成记录"
        ledger = json.dumps(self.ledger, ensure_ascii=False, indent=2).replace("\n", "\r\n").encode("utf-8-sig")
        self.verify(0, "6 recorded pass(es)", raw=ledger)
        self.verify(2, "unknown --acceptance-id values: 未知编号", scope=("未知编号",), raw=ledger)

    def test_chapter_style_partial_proof_does_not_pass(self):
        self.ledger["results"] = [self.ledger["results"][2]]
        self.verify(1, "Missing results: AC-01, AC-02, AC-04, AC-05, AC-06")

    def test_scoped_ledger_with_matching_results(self):
        self.ledger["results"] = [self.ledger["results"][0], self.ledger["results"][2]]
        self.verify(0, "2 recorded pass(es) in the selected scope", scope=("AC-01", "AC-03"))
        self.verify(1, "Missing results: AC-02, AC-04, AC-05, AC-06")

    def test_scoped_ledger_still_requires_all_selected_ids(self):
        self.ledger["results"].pop(2)
        self.verify(1, "Missing results: AC-03", scope=("AC-01", "AC-03"))

    def test_scoped_ledger_ignores_only_known_out_of_scope_results(self):
        self.ledger["results"][1]["status"] = "not_run"
        self.verify(0, scope=("AC-01",))
        self.ledger["results"][-1]["id"] = "AC-99"
        self.verify(1, "Unknown acceptance IDs: AC-99", scope=("AC-01",))

    def test_scope_ids_must_exist_and_be_unique(self):
        self.verify(2, "unknown --acceptance-id values: AC-99", scope=("AC-99",))
        self.verify(2, "duplicate --acceptance-id value", scope=("AC-01", "AC-01"))

    def test_scoped_check_uses_full_spec_digest(self):
        self.spec.write_bytes(SPEC.replace("结案不展示下一步", "结案显示联系客服方式").encode())
        self.verify(1, "Evidence spec SHA-256 does not match", scope=("AC-01",))

    def test_indented_acceptance_description(self):
        spec = SPEC.replace("未登录看不到理赔数据", "未登录看不到理赔数据\n  核对访问结果及页面提示。")
        self.spec.write_bytes(spec.encode())
        self.ledger["spec_sha256"] = hashlib.sha256(self.spec.read_bytes()).hexdigest()
        self.verify(0, "6 recorded pass(es)")

    def test_indented_acceptance_id_is_reported(self):
        self.spec.write_bytes(SPEC.replace("- [AC-02]", "  - [AC-02]").encode())
        self.verify(2, "expected '- [AC-01] criterion'")

    def test_fenced_example_before_acceptance_section(self):
        example = (
            "````markdown\n```\n## 验收标准\n- [AC-99] 示例内容\n"
            "```\n## 示例备注\n````\n\n"
        )
        self.spec.write_bytes((example + SPEC).encode())
        self.ledger["spec_sha256"] = hashlib.sha256(self.spec.read_bytes()).hexdigest()
        self.verify(0, "6 recorded pass(es)")

    def test_fenced_example_cannot_replace_acceptance_section(self):
        self.spec.write_bytes(("~~~markdown\n" + SPEC + "~~~\n").encode())
        self.ledger["spec_sha256"] = hashlib.sha256(self.spec.read_bytes()).hexdigest()
        self.verify(2, "spec must have exactly one level-2 acceptance section")

    def test_fenced_example_cannot_terminate_acceptance_section(self):
        example = "```markdown\n## 示例标题\n- [AC-99] 示例内容\n```\n"
        self.spec.write_bytes(SPEC.replace("- [AC-02]", example + "- [AC-02]").encode())
        self.ledger["spec_sha256"] = hashlib.sha256(self.spec.read_bytes()).hexdigest()
        self.verify(0, "6 recorded pass(es)")
        self.ledger["results"].pop(1)
        self.verify(1, "Missing results: AC-02")

    def test_fenced_example_in_acceptance_description(self):
        for label, example in (
            ("closed", "    ```markdown\n    - [AC-99] 示例内容\n    ```\n"),
            ("dedented", "  ~~~markdown\n  - [AC-99] 示例内容\n"),
        ):
            with self.subTest(label=label):
                self.spec.write_bytes(SPEC.replace("- [AC-02]", example + "- [AC-02]").encode())
                self.ledger["spec_sha256"] = hashlib.sha256(self.spec.read_bytes()).hexdigest()
                self.verify(0, "6 recorded pass(es)")

    def test_commented_acceptance_section_cannot_pass(self):
        self.spec.write_bytes(("<!--\n" + SPEC + "-->\n").encode())
        self.ledger["spec_sha256"] = hashlib.sha256(self.spec.read_bytes()).hexdigest()
        self.verify(2, "spec must have exactly one level-2 acceptance section")

    def test_commented_heading_and_criteria_are_ignored(self):
        old_section = "<!--\n## 验收标准\n- [AC-99] 已删除的验收要求\n-->\n\n"
        hidden_item = "<!--\n## 草案备注\n- [AC-98] 未采用的要求\n-->\n"
        spec = old_section + SPEC.replace("- [AC-02]", hidden_item + "- [AC-02]")
        self.spec.write_bytes(spec.encode())
        self.ledger["spec_sha256"] = hashlib.sha256(self.spec.read_bytes()).hexdigest()
        self.verify(0, "6 recorded pass(es)")
        self.verify(2, "unknown --acceptance-id values: AC-99", scope=("AC-99",))

    def test_comment_and_fence_markers_are_isolated(self):
        examples = (
            ("fence in comment", "<!--\n```markdown\n## 验收标准\n-->\n\n"),
            ("comment in fence", "~~~markdown <!--\n<!--\n## 验收标准\n~~~\n\n"),
        )
        for label, example in examples:
            with self.subTest(label=label):
                self.spec.write_bytes((example + SPEC).encode())
                self.ledger["spec_sha256"] = hashlib.sha256(self.spec.read_bytes()).hexdigest()
                self.verify(0, "6 recorded pass(es)")

    def test_html_block_cannot_supply_the_acceptance_section(self):
        example = "<pre>\n## 验收标准\n\n- [AC-01] 仅为格式示例\n\n## 范围外\n</pre>\n"
        self.spec.write_bytes(example.encode())
        self.ledger["spec_sha256"] = hashlib.sha256(self.spec.read_bytes()).hexdigest()
        self.ledger["results"] = self.ledger["results"][:1]
        self.verify(2, "spec line 1: raw HTML blocks are unsupported")

    def test_html_example_in_markdown_fence_is_ignored(self):
        example = "```html\n<pre>\n## 验收标准\n- [AC-01] 仅为格式示例\n</pre>\n```\n\n"
        self.spec.write_bytes((example + SPEC).encode())
        self.ledger["spec_sha256"] = hashlib.sha256(self.spec.read_bytes()).hexdigest()
        self.verify(0, "6 recorded pass(es)")

    def test_nested_noncriterion_fence_cannot_expose_a_root_example(self):
        spec = ("- 普通列表\n  ~~~\n  示例\n~~~\n"
                "## 验收标准\n- [AC-01] 格式示例\n## 范围外\n~~~\n")
        self.spec.write_bytes(spec.encode())
        self.ledger["spec_sha256"] = hashlib.sha256(self.spec.read_bytes()).hexdigest()
        self.ledger["results"] = self.ledger["results"][:1]
        self.verify(2, "spec line 2: start document-level fences and HTML comments at column 1")

    def test_inline_comment_and_literal_comment_marker(self):
        spec = SPEC.replace("## 验收标准", "## 验收标准 <!-- 本节供验证使用 -->")
        spec = spec.replace("规定性能", "规定性能并显示 `<!--` 和 \\<!-- 字样 <!-- 内部注释 -->")
        self.spec.write_bytes(spec.encode())
        self.ledger["spec_sha256"] = hashlib.sha256(self.spec.read_bytes()).hexdigest()
        self.verify(0, "6 recorded pass(es)")

    def test_multiline_code_span_cannot_hide_a_real_criterion(self):
        spec = "## 验收标准\n\n- [AC-01] 预览保留示例 `标签\n  注释 <!--` 的字面文本\n- [AC-02] 空导出保留表头\n"
        self.ledger["results"] = self.ledger["results"][:1]
        self.spec.write_bytes(spec.encode())
        self.ledger["spec_sha256"] = hashlib.sha256(self.spec.read_bytes()).hexdigest()
        self.verify(2, "spec line 4: inline HTML comment must close on the same line")

        self.spec.write_bytes(spec.replace("标签\n  注释", "标签 注释").encode())
        self.ledger["spec_sha256"] = hashlib.sha256(self.spec.read_bytes()).hexdigest()
        self.verify(1, "Missing results: AC-02")

    def test_list_comment_cannot_swallow_a_dedented_criterion(self):
        self.ledger["results"].pop(1)
        spec = SPEC.replace("- [AC-02]", "  <!-- 验收说明中的注释\n- [AC-02]").replace("- [AC-03]", "-->\n- [AC-03]")
        self.spec.write_bytes(spec.encode())
        self.ledger["spec_sha256"] = hashlib.sha256(self.spec.read_bytes()).hexdigest()
        self.verify(2, "spec line 6: HTML comment must close inside its list item")

    def test_closed_list_comment_is_ignored(self):
        spec = SPEC.replace("- [AC-02]", "  <!-- 验收说明中的注释\n  - [AC-99] 仅为示例\n  -->\n- [AC-02]")
        self.spec.write_bytes(spec.encode())
        self.ledger["spec_sha256"] = hashlib.sha256(self.spec.read_bytes()).hexdigest()
        self.verify(0, "6 recorded pass(es)")

    def test_unclosed_comment_block_cannot_hide_a_tail_criterion(self):
        spec = "## 验收标准\n- [AC-01] 显示预览\n<!-- 遗漏了闭合标记\n- [AC-02] 空导出保留表头\n"
        self.ledger["results"] = self.ledger["results"][:1]
        self.spec.write_bytes(spec.encode())
        self.ledger["spec_sha256"] = hashlib.sha256(self.spec.read_bytes()).hexdigest()
        self.verify(2, "spec line 3: HTML comment block must close with '-->'")

    def test_criterion_text_cannot_be_only_a_comment(self):
        spec = "## 验收标准\n<!--\n注释中的说明\n-->\n- [AC-01] <!-- 尚未填写 -->\n"
        self.spec.write_bytes(spec.encode())
        self.verify(2, "spec line 5: expected '- [AC-01] criterion'")

    def test_comment_edit_changes_full_spec_digest(self):
        self.spec.write_bytes((SPEC + "\n<!-- 补充注释 -->\n").encode())
        self.verify(1, "Evidence spec SHA-256 does not match")

    def test_empty_results_list_does_not_pass(self):
        self.ledger["results"] = []
        self.verify(1, "Missing results:")

    def test_failed_blocked_and_unrun(self):
        for index, status in enumerate(("failed", "blocked", "not_run")):
            with self.subTest(status=status):
                self.ledger["results"][index]["status"] = status
                self.verify(1, f"AC-{index + 1:02}: {status}")

    def test_untested_current_revision(self):
        self.ledger["revision"] = "fixture:claim-status-old"
        self.verify(1, "Evidence revision does not match")

    def test_spec_changed_but_acceptance_ids_unchanged(self):
        self.spec.write_bytes(SPEC.replace("规定性能", "降低后的允许加载时间").encode())
        self.verify(1, "Evidence spec SHA-256 does not match")

    def test_unknown_acceptance_id(self):
        self.ledger["results"].append(dict(self.ledger["results"][0], id="AC-99"))
        self.verify(1, "Unknown acceptance IDs: AC-99")

    def test_duplicate_result(self):
        self.ledger["results"].append(dict(self.ledger["results"][0], status="failed"))
        self.verify(2, "duplicate acceptance ID in evidence: AC-01")

    def test_duplicate_spec_id(self):
        self.spec.write_bytes(SPEC.replace("[AC-02]", "[AC-01]").encode())
        self.verify(2, "duplicate acceptance ID in spec: AC-01")

    def test_malformed_criterion_cannot_be_silently_ignored(self):
        self.spec.write_bytes(SPEC.replace("[AC-02]", "AC-02").encode())
        self.verify(2, "expected '- [AC-01] criterion'")

    def test_pass_without_evidence_is_invalid(self):
        self.ledger["results"][0]["evidence"] = "  "
        self.verify(2, "evidence or reason must be nonempty")

    def test_unedited_template_is_invalid(self):
        self.spec.write_bytes((SKILL / "assets" / "spec.md").read_bytes())
        self.verify(2, "replace the acceptance template placeholder")

    def test_conflicting_json_keys(self):
        self.verify(2, "duplicate object key", raw='{"revision": "old", "revision": "new"}')

    def test_invalid_json(self):
        self.verify(2, "Input error:", raw='{bad json')


if __name__ == "__main__":
    unittest.main(verbosity=2)
