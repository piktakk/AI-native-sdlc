# 示例 · 空数据 CSV 导出

假设已有一个 CSV 导出接口，空数据时返回空文件。目标是输出原有列名，数据行保持为空。可在主聊天发出以下请求。

```text
$ai-native-sdlc-single-chat 修复空数据导出时丢失 CSV 表头的问题。
保留现有接口和列顺序。给空输入和正常输入补回归测试。
使用平衡模式，推进到本地验证通过后停止。
```

1. 主聊天确定现有行为、变更边界与授权终点，定位可复用的规格和上游证据。
2. A 按适用关口交付候选，记录空输入和正常输入的实测结果及重跑命令。
3. B 核对候选与测试。例如，仅断言“返回字符串”不足以证明列名和顺序正确。若有必改项，B 写下编号、位置和关闭条件。
4. 主聊天将必改项交 A 修复，固定新候选，再交 B 复审。验证关通过后报告所测场景、尚未核实项，并在本地验证终点停止。

This example uses a header-only CSV response for empty input. Specify the API and column-order constraints, empty and non-empty regression cases, and local verification as the stopping point. The reviewer checks the actual assertions and records any required changes for the next candidate.

继续了解[风险分级和编排](../skills/ai-native-sdlc-single-chat/references/orchestration.md)。
