# Changelog

## v2.6.0

- 意图与规格之间增加[调研步骤](skills/ai-native-sdlc-single-chat/references/research.md)，支持 R0 复用、R1 专项和 R2 完整调研。沿用七关、原有工具与授权边界。
- 前端默认先读并使用 `oil-ux`、`oil-ui`、`oil-motion-effect`，再按范围带问题联网。逐项确认不可用、不适用或用户限制才跳过，保留依据、替代和缺口。
- 完整资料随需求作附件或并入工单。正文汇总来源、取舍和验收编号，独审回查原件与同候选证据。

Version 2.6.0 adds evidence reuse, targeted research and full research between intent and specification. Frontend work applies the three Oil skills before web research, with documented exceptions per skill. Requirements link decisions to the full record and testable acceptance criteria. Existing gates, tools and permissions still apply.

## v2.5.1

- `resources` 按卷合算并行增量并报告内存观测。大批作业先核预算和共享依赖，按归属回收临时产物。
- `batch` 核对计划、原件与逐项回执。先校准正反对照，验收另判。附可运行的中断补齐示例。
- 明确开发复测与全量条件、跨入口首轮检查、触发原因和纯等待计时。汇报先讲交付状态。保留原命令、默认模式、审核与授权要求。

Version 2.5.1 adds optional per-volume budgets and batch receipt checks. A CSV example demonstrates calibration and resumption. The workflow clarifies regression scope, first-round checks, rework causes, timing and progress reports. Existing commands and approval rules remain in effect.

## v2.5.0

- 首轮检查跨模块组合、操作中途的变化与失败后的交互。分审在同一候选上汇总，追查同类遗漏及根因，按证据等效性复测。
- 可选命令 `scenarios` 比对计划与实测，报告漏跑、角色和安装错配。`metrics --review` 逐样本列出首轮发现和返工引入的分子分母、归因、实质返工次数及开发至验收耗时。
- 增加安装全目录核对和原件比对示例。保留既有命令、旧记录、独审与授权要求。

Version 2.5 brings cross-module checks into the first review. Optional local tools compare planned paths with recorded runs and report review findings, rework causes and time to acceptance. Existing data formats and approval requirements remain in effect.

## v2.4.0

- Codex 显示名统一为「AI原生开发流程」，保留 `$ai-native-sdlc-single-chat`、原安装目录、独立审核与授权边界。
- 为长任务提供短断点，`status` 和 `resume` 增加 `--compact`。提前检查新增交互、运行环境和断言，按影响复测。
- `delta` 比较两份已保存摘要的清单，提示范围变化和未修改的目标文件。`brief --evidence-root` 可选核对回执引用的原件。
- `metrics` 支持由带时区的时间戳推算时长，按类别合并重叠区间，分列环境复跑、驱动修订和接续次数。已知总时长时，单项超出总时长的样本将报错。旧记录中的缺失值保持未知。

## v2.3.0

- 同类改动沿用已审核的规则，首稿补相关反例，按依赖选择回归并集中准备人工操作。
- 在独立环节并行准备环境与测试。正式核收前区分草稿和代理交回的原件。
- 可选的 `sdlc.py brief` 按预定清单核回执，输出状态、遗漏和摘要，支持核对正式交回的审核文件。保持原有命令、审核和授权条件。

## v2.2.0

- 为旧自由文本记录提供带行号的首尾定位和冲突提示。旧记录的恢复命令需要人工核对并返回非零。
- 本地校验工具支持 UTF-8 管道。回执校验可绑定候选和预期检查集合，发现重复、无效和缺失回执。
- 精简快速模式的交接，明确三档资源选模、压缩恢复与断点留存。保留严格审核要求。
- 增加可选的同类任务度量，并更新双语安装与回退说明。

## v2.1.0

Single-chat workflow uses Codex only. Added path-free checkpoint records, pre-review regression checks, grouped UI delivery and project lessons. Existing review gates remain in force.

## v2.0.0

- 新增四种流程模式、风险分级、合并交付模板及增量复审。
- 支持按额度选模、断点接续和独立任务并行。
- 新增 flow2.py 与测试，补充维护者重大更新同步规则。

## v1.0.0

首个公开版本，提供 `ai-native-sdlc-single-chat`。

- 主聊天编排，执行与审核代理使用独立上下文，逐关记录审核和返工。
- 提供额度优先、平衡和质量优先预设，支持任务和关口内的临时覆盖及恢复。
- 提供候选清单、状态接续、返工计数、验收索引和证据台账的只读工具。
- 补充安装、示例、MIT 许可证和自动测试工作流。
