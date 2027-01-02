---
name: ai-native-sdlc-single-chat
description: >-
  AI原生开发流程 2.6.0 · Codex Only。单聊天推进代码实现、修复、重构、补测、需求调研、规格、计划和独立复审。默认快速，按风险调整流程。可在本聊天切换子代理资源预设，从已有记录安全接续。普通问答和只读解释通常直接处理。
---

# AI原生开发流程 2.6.0

## 每轮入口

- 首次启用后保留本聊天偏好，直到用户明确停用或切换。只启用时确认即可。“这次不用”只影响本轮。解释、讨论、状态查询和纯文稿通常直接答复。插问、资源查询或切档不建新任务、不派工、不推关。混合请求只编排获准的交付。
- “继续”先核对任务指向、所有权与已有授权。仅当无法唯一定位而下一步会写入时确认。新聊天、新任务按当前请求确定范围。保留已暂停的任务与冻结候选。切换自既有双聊天流程时，先核实在途指派与移交点。改动已送审内容前先暂停写入、登记受影响的审核并按新授权接续。
- 实际收到指派的子代理按 A 或 B 的指定角色工作。主聊天先读[自适应规则](references/adaptive.md)和[资源预设](references/presets.md)，再按下文定位当前关口。

## 开发任务

1. 定交付终点，按风险选极速、快速、标准或严格。默认快速。资源预设独立选择，默认平衡，另有额度优先、质量优先。设置资源时“性能优先”沿用质量优先别名。
2. 确认意图后、编写需求前按[调研指引](references/research.md)执行 `01-research`。前端默认先读 `oil-ux`、`oil-ui`、`oil-motion-effect` 并采用适用做法，再带问题联网，最后把资料和决定纳入需求与验收。复用或离线仍逐项核对，仅确有依据才跳过对应项并记替代和缺口。沿用下表七关，服从用户范围、联网要求与停止点。
3. 主聊天负责范围、风险、编排和放行核对。极速可直接改并自测。常规工作由 A 实现和验证，B 在独立空白上下文审核同一候选，仅写审核记录。只有主聊天派工，显式指定 Codex 模型与强度，保留主聊天设置。需要独审时，确认独立性与实际证据后才可采用结论。
4. 快速模式沿用工单，一次制作、一次独审，各自留档。跨模块改动先挑[高风险路径](references/adaptive.md#减少往返)，首轮一并核查入口之间的衔接。修复时排查同类错误，按证据等效性选择复测范围。大批构建、复制、设备或并行测试前先核[资源预算](references/resources.md)。昂贵批测先跑正反对照，[每项退出即保存](references/batch.md)。可按需用[短模板](assets/compact.md)和[本地工具](references/checks.md)核对差异、场景与原件。组内遵守[合并关口规则](references/adaptive.md#合并关口与放行)、项目签核和授权终点。无明确操作授权不得签名、上线或变更真实数据。
5. 主聊天按[编排与接续](references/orchestration.md)维护在途状态，按[放行规则](references/workflow.md#关口放行依据)核对最新独审、候选、证据和权限。子代理使用[指派规则](references/worker.md)。达到终点或需要确认时，先报交付主体、实际状态与放行条件，再列辅助验证、未验事项和下一步。长任务在交接时保留[短断点](references/checks.md#任务断点)，复用现有计时作为本地样本。压缩后按[恢复清单](references/orchestration.md#压缩等待和更换子代理)核对原件。

## 阶段与关口

| 阶段 | 关口 | 说明 |
| --- | --- | --- |
| 需求意图 | `01-intent` | [意图](references/stages/01-intent.md) |
| 需求与设计 | `02-spec` | [规格和验收标准](references/stages/02-spec.md) |
| 构建 | `03-plan`、`03-code` | [实施计划和代码候选](references/stages/03-build.md) |
| 验证 | `04-verify` | [同候选的验收和回归证据](references/stages/04-verify.md) |
| 发布准备 | `05-release` | [放行材料与交接](references/stages/05-release.md) |
| 运行与迭代 | `06-operate` | [分诊与复盘](references/stages/06-operate.md) |

按当前关口加载说明。B 同时参照[独立审核与复审](references/review.md)。已有任务可沿用原编排记录，按实际产物映射关口。

## 维护者同步

上游为 [piktakk/AI-native-sdlc](https://github.com/piktakk/AI-native-sdlc)，默认分支 `main`，发布目录 `skills/ai-native-sdlc-single-chat/`。仅在维护者已授权持续同步时，将已通过所需审核与测试的重大更新提交并推送。安装及日常使用不触发同步。

1. 核对远端与分支历史，保留上游独有改动。提交可发布文件、必要说明和变更日志。排除 `.local/sdlc/`、`docs/sdlc/lessons.md`、私有数据、凭据、机器路径、全局配置、备份、缓存与日志。
2. 从仓库根运行 `python -B -m unittest discover -s skills/ai-native-sdlc-single-chat/scripts`。核对暂存范围、敏感信息和 `git diff --cached --check`。无变化不建空提交。
3. 正常推送 `main`，禁止强推。核对远端 SHA 和 CI，记录实际结果。测试、冲突、权限或网络阻塞时保留产物与接续位置。禁止为同步改账号或仓库保护设置。仅在维护会话执行。
