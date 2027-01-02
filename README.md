# AI-native SDLC for Codex

**2.6.0** 仅使用 Codex。默认快速模式，按改动风险选择极速、快速、标准或严格。 [自适应流程](skills/ai-native-sdlc-single-chat/references/adaptive.md)

**用一个聊天推进开发，让执行和审核各自独立。**

给出目标、约束和停止点。快速模式下，A 一次交付简版设计、实现和测试结果，独立 B 审核同一候选。已有工单即可承载目标、验收和证据引用，执行与审核分别留档。

长任务先合算并行作业的磁盘峰值，用一正一反校准测试和汇总。每项结束即保存，中断后核原件，只补缺项。首轮沿写入追到各读取入口，核完整文字、操作结果和重开状态。小改仍可沿用工单，旧记录无需迁移。

| 你想确认什么 | 可选的本地命令 |
| --- | --- |
| 同卷并行作业是否留足空间 | [resources](skills/ai-native-sdlc-single-chat/references/resources.md) |
| 反例是否命中指定错误，验收还缺哪项 | [batch](skills/ai-native-sdlc-single-chat/references/batch.md) |
| 哪些计划路径漏跑，身份或安装是否错配 | [scenarios](skills/ai-native-sdlc-single-chat/references/checks.md#组合场景) |
| 首轮发现多少，返工引入多少，开发到验收花了多久 | [metrics --review](skills/ai-native-sdlc-single-chat/references/checks.md#首审与返工) |
| 任务停在哪里，谁还在处理 | [status / resume --compact](skills/ai-native-sdlc-single-chat/references/checks.md#任务断点) |
| 两次送审之间哪些文件有变化 | [delta](skills/ai-native-sdlc-single-chat/references/checks.md#比较两次清单) |
| 测试回执与原件是否一致 | [brief --evidence-root](skills/ai-native-sdlc-single-chat/references/checks.md#可选的原件核对) |
| 哪些等待时间重叠，复跑了几次 | [metrics](skills/ai-native-sdlc-single-chat/references/checks.md#时长与返工归因) |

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

安装后在项目聊天输入 `$`，选择「AI原生开发流程」，或直接输入 `$ai-native-sdlc-single-chat`。手动安装、更新已有副本或排查找不到 Skill 的情况，请看[安装指南](docs/installation.md)。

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

## 需求里的决定从哪里来

确认意图后、写规格前做[调研](skills/ai-native-sdlc-single-chat/references/research.md)。小改可引用仍有效的依据（R0），有具体问题做专项查证（R1），新产品或整体改版做完整调研（R2）。按你的联网要求和停止点执行。只要调研就交结论和资料，沿用七个关口。

前端默认先读 `oil-ux`、`oil-ui`、`oil-motion-effect`，把有用的做法用到当前流程、界面和动效，再带问题上网查案例和一手资料。离线或复用也逐项核对。只有查明确实不可用、职责不适用或用户限制时才跳过该项，注明依据、替代与缺口，继续用其余适用项。

例如做筛选弹层，先确定取消后保留什么、按钮如何布局、关闭后焦点回到哪里，再查目标组件是否支持。需求正文汇总来源和取舍，给采用的决定配可测验收项。[完整资料](skills/ai-native-sdlc-single-chat/assets/research.md)随需求作附件，也可直接记在原工单。

## 一轮开发如何推进

<p align="center">
  <img src="docs/images/workflow-zh.png" width="520" alt="主聊天确认范围并派工。A 实现和自检，B 独立审核并留档。主聊天核对放行依据后，安排返工、推进下一关或报告结果。">
</p>

从有证据支持的关口开始，按授权走到你指定的终点。常规放行需要独立审核通过、适用必改项经核验关闭，并保留审核和验证记录。每关或每个独立放行的切片默认最多自动返工三次。严格变更保留适用的逐关审核。达到终点、补救无效或需要你决策时，主聊天会说明结果、未验证项和接续条件。 [阶段与入口](skills/ai-native-sdlc-single-chat/SKILL.md) · [放行与复审规则](skills/ai-native-sdlc-single-chat/references/orchestration.md)

## 资源预设

| 预设 | 什么时候用 |
| --- | --- |
| **平衡**（默认） | 日常开发，按复杂度和风险安排子代理 |
| **额度优先** | 精简交接，优先复用有效证据 |
| **质量优先** | 关键变更，给分析、反例和独立复核增加投入 |

三档共享角色隔离和放行条件。任务风险决定必要检查。 [资源预设规则](skills/ai-native-sdlc-single-chat/references/presets.md)

## 环境与校验

完整流程需要支持独立子代理的 Codex 环境。可选工具使用 Python 3.10+ 和标准库，支持 UTF-8 管道、回执核对及同类任务度量。旧记录可只读定位首尾，恢复依据由主聊天核对原件。 [校验命令与示例](skills/ai-native-sdlc-single-chat/references/checks.md)

<details>
<summary>从仓库根目录运行回归测试</summary>

```sh
python -B -m unittest discover -s skills/ai-native-sdlc-single-chat/scripts
```

</details>

[版本记录](CHANGELOG.md) · [MIT 许可证](LICENSE)
