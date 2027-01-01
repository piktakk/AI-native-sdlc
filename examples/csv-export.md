# 示例 · 空数据 CSV 导出

假设已有一个 CSV 导出接口，空数据时返回空文件。目标是输出原有列名，数据行保持为空。可在主聊天发出以下请求。

```text
$ai-native-sdlc-single-chat 修复空数据导出时丢失 CSV 表头的问题。
保留现有接口和列顺序。给空输入和正常输入补回归测试。
资源用平衡，推进到本地验证通过后停止。
```

1. 主聊天确定现有行为、变更边界与授权终点，定位可复用的规格和上游证据。
2. A 按适用关口交付候选，记录空输入和正常输入的实测结果及重跑命令。
3. B 核对候选与测试。例如，仅断言“返回字符串”不足以证明列名和顺序正确。若有必改项，B 写下编号、位置和关闭条件。
4. 主聊天将必改项交 A 修复，固定新候选，再交 B 复审。验证关通过后报告所测场景、尚未核实项，并在本地验证终点停止。

This example uses a header-only CSV response for empty input. Specify the API and column-order constraints, empty and non-empty regression cases, and local verification as the stopping point. The reviewer checks the actual assertions and records any required changes for the next candidate.

## 试跑表头校准和补齐

从技能目录外的私有工作区运行 `python -B EXAMPLE demo-batch`，将 EXAMPLE 换成已安装的 [scripts/example_batch.py](../skills/ai-native-sdlc-single-chat/scripts/example_batch.py) 路径，选择未占用的新目录名。脚本写入合成样本和逐项回执。先核列顺序错误命中指定反例，再看验收批从缺第二项到全部通过。两次汇总的首项原件摘要应相同。只测了示例驱动，实际产品需单独验证。[字段和恢复规则](../skills/ai-native-sdlc-single-chat/references/batch.md)

Run `python -B EXAMPLE demo-batch` in a private workspace outside the installation. Replace EXAMPLE with the path to the installed scripts/example_batch.py. The script creates a new folder with synthetic files and receipts. Look for COUNTEREXAMPLE on a reversed header, then MISSING and finally two PASS outcomes in the separate acceptance batch. The first receipt stays unchanged through resumption.

## 如果导出还需要分页

只有涉及分页时才补这条路径。先约定导出按开始时的快照取数。首批两行 A、B 已读，另一端将 C 排到 A 前，随后取第二批。只验两批各有两行会漏掉重复 B、缺少 C。应核文件恰含 A、B、C、D 各一次，顺序与原快照一致。另试读取失败后改筛选，确认可重试且不能下载残缺文件。

首轮独审沿列表与导出共用的读取规则检查。若修复后另一入口重现，回查快照设计和只数行的断言。原件完整且只改汇总时可核实后复算，读取规则或断言变化须复测受影响路径。可选用[组合场景](../skills/ai-native-sdlc-single-chat/references/checks.md#组合场景)的合成文件和命令。

## When an export spans pages

Suppose the export must use the snapshot taken at the start. After reading A and B, another user moves C ahead of A. Fetch the next page. Two rows on each page can hide a duplicate B and a missing C. Check that A, B, C and D each occur once in the original order. Also change a filter after a read failure. Retry should remain available and a partial file must be unavailable.

Review the shared list and export logic together. If a related defect recurs, revisit the snapshot design and row-count assertion. Recalculate a corrected summary only from complete, equivalent evidence. Rerun affected paths when the read logic or assertion changes.

For higher-risk paths, use the [sample files](../skills/ai-native-sdlc-single-chat/references/checks.md#组合场景). Replace the digest placeholders with SHA-256 values for the candidate manifest, final plan bytes and original run log. Use the installed scripts/sdlc.py as TOOL. Run `python -B TOOL scenarios --plan plan.json` to see missing paths, then append `--actual actual.json` to compare recorded results. A zero exit code covers matching declarations only. Verify the original logs separately.

For a retrospective, run `python -B TOOL metrics --input samples.jsonl --review` with the [sample record](../skills/ai-native-sdlc-single-chat/references/checks.md#首审与返工). The first share counts required findings in the first review over all required findings. The second counts confirmed rework-induced issues over new findings after that review. A zero denominator gives a null ratio. Only a complete development-to-acceptance window reports end-to-end time and substantive reworks. Missing measurements stay unknown. Mixed or unknown assignments leave the substantive count unknown.

继续了解[风险分级和编排](../skills/ai-native-sdlc-single-chat/references/orchestration.md)。
