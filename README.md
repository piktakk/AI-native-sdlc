# AI-native SDLC for Codex

在一个 Codex 聊天里推进开发。执行代理实现和自检，独立审核代理核对候选并逐轮留档。你指定任务范围和停止点，主聊天负责派工、返工和放行。

[English](README_EN.md) · [安装指南](docs/installation.md) · [完整示例](examples/csv-export.md) · [版本记录](CHANGELOG.md)

## 快速上手

### 1. 安装 Skill

在 **Codex 聊天**里粘贴以下四行，作为一条消息发送。安装固定到 `v1.0.0`。

```text
$skill-installer
13558619177/AI-native-sdlc
版本 v1.0.0
skills/ai-native-sdlc-single-chat
```

安装后，在项目聊天输入 `$`，找到 `ai-native-sdlc-single-chat`。找不到时可重启 Codex，或按[手动安装指南](docs/installation.md)操作。完整流程需要支持独立子代理的 Codex 环境。

### 2. 交给它一个边界清楚的任务

在要修改的项目中打开 Codex 聊天，发一条带**目标、约束和停止点**的请求。以已有的 CSV 导出功能为例。

```text
$ai-native-sdlc-single-chat
修复空数据导出时缺少 CSV 表头的问题。
保留接口和列顺序。
补充空输入和非空输入的回归测试。
本地验证通过后停止，汇报测试和审核记录。
```

默认使用「平衡」。主聊天会安排实现和独立审核，在本地验证通过后汇报。遇到授权、证据或人工决策缺项时，会说明接续条件。

### 3. 在同一聊天继续

| 你想做什么 | 可以怎么说 |
| --- | --- |
| 从上次暂停处接续 | 「继续当前任务」 |
| 只看当前版本的审核结果 | 「只审核这一轮，不返工」 |
| 为一个关口切换资源档 | 「编码用额度优先，结束后恢复平衡」 |

解释代码和查询进度通常直接回答。再次安排开发时，同一聊天沿用已启用的 Skill 偏好。

## 一轮开发与审核

<img src="docs/images/workflow-zh.png" width="552" alt="主聊天派工，A 实现和自检，B 独立审核并留档。主聊天核对结论后安排返工、进入下一关或报告结果。">

常规放行要求审核通过、适用必改项经复审核验关闭、审核记录落盘，并满足项目要求。每个关口或独立放行的切片默认允许首审后最多三次自动返工。达到授权终点、返工上限或需要人工决策时，主聊天报告结果和接续点。 [编排与接续](skills/ai-native-sdlc-single-chat/references/orchestration.md)

完整流程涵盖需求意图、规格设计、构建（计划与实现）、验证、发布准备及运行回顾。可从有证据支持的关口开始。构建自检、正式验收和实际部署分别记录。 [阶段入口](skills/ai-native-sdlc-single-chat/SKILL.md)

## 资源预设

| 预设 | 适用情况 |
| --- | --- |
| 额度优先 | 精简交接，优先复用有效证据 |
| 平衡（默认） | 日常开发，按任务复杂度与风险安排子代理 |
| 质量优先 | 关键变更，给分析、反例和独立复核投入更多资源 |

预设调整子代理资源投入。轻量、标准、严格三种风险等级决定需要做的检查。三档均保留角色隔离、必要测试、审核留档和授权边界。「性能优先」也可用作「质量优先」的资源档位别名。 [资源预设规则](skills/ai-native-sdlc-single-chat/references/presets.md)

## 校验工具

候选快照、任务状态、验收索引与证据台账可用可选的只读工具核对。工具使用 Python 3.10+ 和标准库。 [命令与示例](skills/ai-native-sdlc-single-chat/references/checks.md)

维护者可以从仓库根目录运行回归测试。

```sh
cd skills/ai-native-sdlc-single-chat
python -B -m unittest discover -s scripts
```

[MIT 许可证](LICENSE)
