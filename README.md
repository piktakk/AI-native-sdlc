# AI-native SDLC for Codex

**2.1** 仅使用 Codex，支持生成任务断点和交付前自检。 默认快速模式，按风险选择极速、快速、标准或严格流程。支持复用已确认原型、并行实现与增量复审。[查看规则](skills/ai-native-sdlc-single-chat/references/adaptive.md)

**用一个聊天推进开发，让执行和审核各自独立。**

你给出目标、约束和停止点。主聊天安排执行代理实现和自检，交给独立审核代理核对同一候选版本。每轮结论都留档，便于查看改了什么、测了什么、还有哪些问题。

[English](README_EN.md) · [快速上手](#快速上手) · [安装指南](docs/installation.md) · [完整示例](examples/csv-export.md)

## 快速上手

### 1. 安装

把下面四行作为一条消息发给 **Codex**。示例使用最新发布的主分支 `main`。

```text
$skill-installer
从 piktakk/AI-native-sdlc 安装
分支 main
skills/ai-native-sdlc-single-chat
```

安装后在项目聊天输入 `$`，选择 `ai-native-sdlc-single-chat`。手动安装、更新已有副本或排查找不到 Skill 的情况，请看[安装指南](docs/installation.md)。

### 2. 交付一个具体任务

在需要修改的项目里打开 Codex。用下面的例子起步，再替换成你的目标、约束和停止点。

```text
$ai-native-sdlc-single-chat
CSV 空数据导出时保留表头。
保持接口和列顺序。
非空数据的输出保持原样。
补充空输入和非空输入的回归测试。
本地验证通过后停止。
附上测试结果和审核记录。
```

### 3. 在同一聊天继续

- **接续任务** · 「继续当前任务。」
- **只看一轮审核** · 「审核当前候选，留档后停止，本轮不返工。」
- **临时切换资源** · 「编码关口用额度优先，完成后恢复平衡。」

同一聊天里无需重复点名 Skill。解释代码和查询进度通常直接回答。

## 一轮开发如何推进

<p align="center">
  <img src="docs/images/workflow-zh.png" width="520" alt="主聊天确认范围并派工。A 实现和自检，B 独立审核并留档。主聊天核对放行依据后，安排返工、推进下一关或报告结果。">
</p>

从有证据支持的关口开始，按授权走到你指定的终点。常规放行需要独立审核通过、适用必改项经核验关闭，并保留审核和验证记录。每关或每个独立放行的切片默认最多自动返工三次。达到终点、补救无效或需要你决策时，主聊天会说明结果、未验证项和接续条件。 [阶段与入口](skills/ai-native-sdlc-single-chat/SKILL.md) · [放行与复审规则](skills/ai-native-sdlc-single-chat/references/orchestration.md)

## 资源预设

| 预设 | 什么时候用 |
| --- | --- |
| **平衡**（默认） | 日常开发，按复杂度和风险安排子代理 |
| **额度优先** | 精简交接，优先复用有效证据 |
| **质量优先** | 关键变更，给分析、反例和独立复核增加投入 |

三档共享角色隔离和放行条件。任务风险决定必要检查。 [资源预设规则](skills/ai-native-sdlc-single-chat/references/presets.md)

## 环境与校验

完整流程需要支持独立子代理的 Codex 环境。候选快照、任务状态和证据台账可用可选的只读工具核对，工具使用 Python 3.10+ 和标准库。 [校验命令与示例](skills/ai-native-sdlc-single-chat/references/checks.md)

<details>
<summary>从仓库根目录运行回归测试</summary>

```sh
cd skills/ai-native-sdlc-single-chat
python -B -m unittest discover -s scripts
```

</details>

[版本记录](CHANGELOG.md) · [MIT 许可证](LICENSE)
